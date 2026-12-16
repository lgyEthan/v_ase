import AppKit

// SetupConfig is generated from the sealed package at build time.
func localized(_ english: String, _ korean: String) -> String {
    return (Locale.preferredLanguages.first ?? "").hasPrefix("ko") ? korean : english
}

// Installer emits PHASE, STATUS and percentage records with -verboseR.
// The helper's exit status is the only signal that installation succeeded.
struct InstallProgress {
    var stage = localized("Waiting for administrator approval", "관리자 인증 대기 중")
    var percent: Double?

    mutating func read(_ report: String) {
        for line in report.split(omittingEmptySubsequences: true, whereSeparator: \.isNewline) {
            switch line {
            case "COPY":
                stage = localized("Copying the installation package", "설치 패키지 복사 중")
            case "VERIFY":
                stage = localized("Checking package integrity", "설치 패키지 무결성 확인 중")
            case "INSTALL":
                stage = localized("Preparing the macOS installation", "macOS 설치 준비 중")
            default:
                if line.hasPrefix("installer:%") {
                    let raw = line.dropFirst("installer:%".count).trimmingCharacters(in: .whitespaces)
                    guard let value = Double(raw.replacingOccurrences(of: ",", with: ".")),
                          (0...100).contains(value) else { continue }
                    percent = max(percent ?? 0, min(99, value))
                    if value == 100 {
                        stage = localized("Finishing installation", "설치 마무리 중")
                    }
                } else if line.hasPrefix("installer:PHASE:") || line.hasPrefix("installer:STATUS:") {
                    let text = line.split(separator: ":", maxSplits: 2, omittingEmptySubsequences: false)[2]
                        .trimmingCharacters(in: .whitespaces)
                    if !text.isEmpty { stage = text }
                }
            }
        }
    }
}

final class Setup: NSObject, NSApplicationDelegate, NSWindowDelegate {
    enum Phase { case ready, installing, complete, failed }
    private(set) var phase = Phase.ready
    private let panel = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 546, height: 266),
                                 styleMask: [.titled, .closable, .miniaturizable],
                                 backing: .buffered, defer: false)
    private let title = NSTextField(labelWithString: "")
    private let detail = NSTextField(wrappingLabelWithString: "")
    private let symbol = NSImageView()
    private let progress = NSProgressIndicator()
    private let elapsed = NSTextField(labelWithString: "")
    private let percentage = NSTextField(labelWithString: "")
    private var timer: Timer?
    private var current = InstallProgress()
    private let cycles = NSButton(checkboxWithTitle: localized("Install Cycles renderer", "Cycles 렌더러 설치"), target: nil, action: nil)
    private let launch = NSButton(checkboxWithTitle: localized("Launch v_ase", "v_ase 실행"), target: nil, action: nil)
    private let action = NSButton(title: "", target: nil, action: nil)
    private let dismiss = NSButton(title: localized("Cancel", "취소"), target: nil, action: nil)

    func applicationDidFinishLaunching(_ notification: Notification) {
        panel.delegate = self
        panel.isReleasedWhenClosed = false
        panel.title = localized("Install v_ase", "v_ase 설치")
        panel.center()
        let page = panel.contentView!
        func add(_ v: NSView, _ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat) {
            v.frame = NSRect(x: x, y: y, width: w, height: h)
            page.addSubview(v)
        }
        #if SETUP_TEST
        page.wantsLayer = true
        page.layer?.backgroundColor = NSColor.windowBackgroundColor.cgColor
        NSApp.applicationIconImage = NSImage(contentsOfFile: "desktop/assets/icon.icns")
        #endif
        let icon = NSImageView()
        icon.image = NSApp.applicationIconImage
        icon.imageScaling = .scaleProportionallyUpOrDown
        add(icon, 22, 126, 94, 94)
        symbol.image = NSImage(systemSymbolName: "checkmark.circle.fill", accessibilityDescription: nil)
        symbol.contentTintColor = .systemGreen
        symbol.imageScaling = .scaleProportionallyUpOrDown
        add(symbol, 88, 122, 31, 31)
        title.font = .boldSystemFont(ofSize: 20)
        add(title, 137, 194, 388, 30)
        detail.textColor = .secondaryLabelColor
        detail.font = .systemFont(ofSize: 13)
        detail.maximumNumberOfLines = 4
        add(detail, 137, 118, 380, 65)
        add(cycles, 136, 85, 380, 24)
        elapsed.font = .monospacedDigitSystemFont(ofSize: 12, weight: .regular)
        elapsed.textColor = .secondaryLabelColor
        add(elapsed, 137, 110, 260, 20)
        percentage.alignment = .right
        percentage.font = .monospacedDigitSystemFont(ofSize: 14, weight: .semibold)
        percentage.textColor = .controlAccentColor
        add(percentage, 424, 109, 89, 22)
        progress.isIndeterminate = false
        progress.minValue = 0
        progress.maxValue = 100
        progress.style = .bar
        add(progress, 137, 85, 376, 20)
        let line = NSBox()
        line.boxType = .separator
        add(line, 0, 66, page.bounds.width, 1)
        for button in [action, dismiss] {
            button.bezelStyle = .rounded
            button.target = self
        }
        dismiss.action = #selector(cancel)
        dismiss.keyEquivalent = "\u{1b}"
        action.action = #selector(advance)
        action.keyEquivalent = "\r"
        add(dismiss, 317, 15, 102, 35)
        add(action, 420, 15, 104, 35)
        let launchWidth = ceil(launch.fittingSize.width) + 6
        add(launch, 405 - launchWidth, 21, launchWidth, 24)
        launch.state = .on
        render(.ready)
        #if SETUP_TEST
        panel.makeKeyAndOrderFront(nil)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { self.checkScreens() }
        #else
        panel.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        #endif
    }

    private func render(_ state: Phase, error: String = "") {
        phase = state
        let busy = state == .installing
        let done = state == .complete
        launch.isHidden = !done
        symbol.isHidden = !done
        cycles.isHidden = busy || done || !SetupConfig.cycles
        timer?.invalidate()
        timer = nil
        detail.toolTip = nil
        detail.maximumNumberOfLines = busy ? 2 : 4
        progress.isHidden = !done
        percentage.isHidden = !done
        elapsed.isHidden = !busy
        if done {
            progress.doubleValue = 100
            percentage.stringValue = "100%"
        }
        dismiss.isHidden = done || busy
        action.isEnabled = !busy
        panel.standardWindowButton(.closeButton)?.isEnabled = !busy
        action.title = done ? localized("Close", "닫기") : localized("Install", "설치")
        switch state {
        case .ready:
            title.stringValue = localized("Install v_ase ", "v_ase ") + SetupConfig.version + localized("", " 설치")
            detail.stringValue = localized("Leave this installer in the disk image. Quit v_ase, then click Install to add v_ase to Applications. macOS will ask for authorization.",
                                           "설치 파일은 옮길 필요가 없습니다. v_ase를 종료하고 설치를 누르면 응용 프로그램 폴더에 설치됩니다. macOS에서 관리자 인증을 요청합니다.")
        case .installing:
            title.stringValue = localized("Installing v_ase…", "v_ase 설치 중…")
            current = InstallProgress()
            updateProgress(seconds: 0)
        case .complete:
            title.stringValue = localized("Installation complete", "설치가 완료되었습니다")
            detail.stringValue = localized("v_ase \(SetupConfig.version) is ready to use. You can open it from Applications at any time.",
                                           "v_ase \(SetupConfig.version) 설치를 마쳤습니다. 응용 프로그램 폴더에서 언제든지 열 수 있습니다.")
        case .failed:
            title.stringValue = localized("Installation did not finish", "설치를 마치지 못했습니다")
            detail.stringValue = error
            detail.toolTip = error
            action.title = localized("Retry", "다시 시도")
        }
    }

    private func updateProgress(seconds: Int) {
        detail.stringValue = current.stage
        detail.toolTip = current.stage
        elapsed.stringValue = localized("Elapsed ", "경과 시간 ") + String(format: "%02d:%02d", seconds / 60, seconds % 60)
        // macOS reports no percentage during authorization and verification.
        guard let value = current.percent else { return }
        percentage.isHidden = false
        progress.isHidden = false
        percentage.stringValue = "\(Int(value))%"
        progress.doubleValue = value
    }

    private func watchProgress(_ report: URL) {
        let start = ProcessInfo.processInfo.systemUptime
        var previous = Data()
        timer = Timer.scheduledTimer(withTimeInterval: 0.15, repeats: true) { [weak self] _ in
            guard let self else { return }
            // Only consume complete records. Cleanup can remove the file before
            // osascript exits, so retain the last observed state until then.
            if let data = try? Data(contentsOf: report), data != previous,
               let end = data.lastIndex(of: 10) {
                previous = data
                self.current.read(String(decoding: data[...end], as: UTF8.self))
            }
            self.updateProgress(seconds: Int(ProcessInfo.processInfo.systemUptime - start))
        }
    }

    private var shouldLaunch: Bool { phase == .complete && launch.state == .on }
    @objc private func cancel() { if phase != .installing { panel.performClose(nil) } }
    @objc private func advance() {
        if phase == .complete { panel.performClose(nil); return }
        guard phase != .installing else { return }
        let running = NSWorkspace.shared.runningApplications
        if running.contains(where: { ["org.v-ase.desktop", "org.v-ase.desktop.uninstall"].contains($0.bundleIdentifier ?? "") }) {
            render(.failed, error: localized("Quit v_ase and its uninstaller before you retry.", "v_ase와 제거 프로그램을 종료한 뒤 다시 시도하세요."))
            return
        }
        guard let pkg = Bundle.main.url(forResource: "Install v_ase", withExtension: "pkg") else {
            render(.failed, error: localized("The installer package is missing. Reopen the disk image.", "설치 패키지가 없습니다. 디스크 이미지를 다시 여세요."))
            return
        }
        let token = UUID().uuidString
        let template = cycles.state == .on ? SetupConfig.withCycles : SetupConfig.standard
        let script = template.replacingOccurrences(of: "__RUN_UUID__", with: token)
        render(.installing)
        watchProgress(URL(fileURLWithPath: "/private/tmp/org.v-ase.setup.\(token)/progress"))
        DispatchQueue.global(qos: .userInitiated).async {
            let error = Self.install(pkg, script)
            DispatchQueue.main.async {
                if let message = error {
                    if message.contains("(-128)") { self.render(.ready) }
                    else { self.render(.failed, error: message) }
                } else { self.render(.complete) }
            }
        }
    }

    // Only the pinned PKG is installed with privileges. The front end stays
    // in the logged-in user's session and never runs app code as root.
    private static func install(_ pkg: URL, _ script: String) -> String? {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
        process.arguments = ["-e", script, pkg.path]
        process.standardOutput = FileHandle.nullDevice
        let errors = Pipe()
        process.standardError = errors
        do { try process.run() } catch { return error.localizedDescription }
        let message = String(decoding: errors.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
        process.waitUntilExit()
        if process.terminationStatus != 0 {
            return message.isEmpty ? localized("See /var/log/install.log for details.", "/var/log/install.log에서 설치 기록을 확인하세요.") : message
        }
        return nil
    }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        return phase == .installing ? .terminateCancel : .terminateNow
    }
    func windowWillClose(_ notification: Notification) {
        guard shouldLaunch else { NSApp.terminate(nil); return }
        NSWorkspace.shared.openApplication(at: URL(fileURLWithPath: "/Applications/v_ase.app"),
                                           configuration: NSWorkspace.OpenConfiguration()) { _, error in
            DispatchQueue.main.async {
                if let e = error { NSAlert(error: e).runModal() }
                NSApp.terminate(nil)
            }
        }
    }
    #if SETUP_TEST
    private func checkScreens() {
        let page = panel.contentView!
        for state in [Phase.ready, .installing, .failed, .complete] {
            render(state, error: "Cancelled")
            precondition(launch.isHidden == (state != .complete))
            precondition(shouldLaunch == (state == .complete))
            precondition(action.isEnabled == (state != .installing))
            if state == .installing {
                precondition(!progress.isIndeterminate && progress.isHidden && !elapsed.isHidden)
                current.read("COPY\nVERIFY\nINSTALL\ninstaller:%12.000\n")
                updateProgress(seconds: 3)
                precondition(progress.doubleValue == 12 && !progress.isHidden)
                current.read("installer:PHASE:" + localized("Writing files…", "파일 기록 중…") +
                             "\r\ninstaller:%67,35\ninstaller:%32.0\ninstaller:%bad\n")
                updateProgress(seconds: 21)
                precondition(percentage.stringValue == "67%" && progress.doubleValue == 67.35)
            }
            if state != .failed {
                page.layoutSubtreeIfNeeded()
                panel.displayIfNeeded()
                RunLoop.main.run(until: Date(timeIntervalSinceNow: 0.35))
                let image = page.bitmapImageRepForCachingDisplay(in: page.bounds)!
                page.cacheDisplay(in: page.bounds, to: image)
                let dest = URL(fileURLWithPath: CommandLine.arguments[1] + "-\(state).png")
                try! image.representation(using: .png, properties: [:])!.write(to: dest)
            }
        }
        precondition(progress.doubleValue == 100 && percentage.stringValue == "100%")
        precondition(!action.isHidden && cycles.isHidden && dismiss.isHidden)
        launch.performClick(nil)
        precondition(!shouldLaunch)
        NSApp.terminate(nil)
    }
    #endif
}

@main struct SetupMain {
    static func main() {
        let app = NSApplication.shared
        let setup = Setup()
        app.delegate = setup
        app.setActivationPolicy(.regular)
        withExtendedLifetime(setup) { app.run() }
    }
}
