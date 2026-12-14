import AppKit

final class Panel: NSView {
    override var isFlipped: Bool { true }
    override func draw(_ dirtyRect: NSRect) {
        NSColor.windowBackgroundColor.setFill()
        dirtyRect.fill()
    }
}

final class RemovalWindow: NSObject, NSApplicationDelegate, NSWindowDelegate {
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 536, height: 514),
                          styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
    let panel = Panel()
    var inventory = Inventory()
    var boxes = [Component: NSButton]()
    var amounts = [Component: NSTextField]()
    var total = NSTextField()
    var status = NSTextField()
    let spinner = NSProgressIndicator()
    let confirm = NSButton()
    let selectAll = NSButton()
    let cancel = NSButton()
    var busy = false

    @discardableResult
    func label(_ text: String, _ x: CGFloat, _ y: CGFloat, _ width: CGFloat, _ height: CGFloat,
               size: CGFloat = 13, bold: Bool = false, secondary: Bool = false) -> NSTextField {
        let field = NSTextField(wrappingLabelWithString: text)
        field.frame = NSRect(x: x, y: y, width: width, height: height)
        field.font = .systemFont(ofSize: size, weight: bold ? .semibold : .regular)
        field.textColor = secondary ? .secondaryLabelColor : .labelColor
        panel.addSubview(field)
        return field
    }

    func action(_ button: NSButton, _ title: String, _ x: CGFloat, _ width: CGFloat, _ selector: Selector) {
        button.frame = NSRect(x: x, y: 462, width: width, height: 36)
        button.title = title
        button.target = self
        button.action = selector
        button.bezelStyle = .rounded
        button.controlSize = .large
        panel.addSubview(button)
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        window.delegate = self
        window.title = tr("Uninstall v_ase", "v_ase 제거")
        window.contentView = panel
        let icon = NSImageView(frame: NSRect(x: 20, y: 17, width: 56, height: 56))
        icon.image = NSApp.applicationIconImage
        panel.addSubview(icon)
        label(tr("Uninstall v_ase", "v_ase 제거"), 88, 18, 420, 28, size: 21, bold: true)
        label(tr("Choose what to remove. Project files are kept.", "제거할 항목을 선택하세요. 프로젝트 파일은 보존됩니다."),
              88, 49, 422, 24, secondary: true)
        label(tr("On this Mac  ·  All users", "이 Mac의 모든 사용자"), 28, 91, 465, 22, bold: true)
        label(tr("Your account", "현재 사용자"), 28, 204, 465, 22, bold: true)
        for (i, kind) in Component.allCases.filter({ $0 != .helper }).enumerated() {
            let y = CGFloat(i < 2 ? 116 + i * 35 : 229 + (i - 2) * 35)
            let box = NSButton(checkboxWithTitle: kind.title, target: self, action: #selector(update))
            box.frame = NSRect(x: 28, y: y, width: 328, height: 25)
            panel.addSubview(box)
            boxes[kind] = box
            let value = label("", 357, y + 4, 150, 22, secondary: true)
            value.alignment = .right
            amounts[kind] = value
        }
        let line = NSBox(frame: NSRect(x: 28, y: 378, width: 480, height: 1))
        line.boxType = .separator
        panel.addSubview(line)
        label(tr("Estimated space to recover", "예상 확보 공간"), 28, 395, 327, 22, bold: true)
        total = label("", 351, 395, 156, 22, bold: true)
        total.alignment = .right
        spinner.frame = NSRect(x: 28, y: 425, width: 16, height: 16)
        spinner.style = .spinning
        spinner.controlSize = .small
        spinner.isDisplayedWhenStopped = false
        panel.addSubview(spinner)
        status = label("", 51, 424, 458, 34, size: 12, secondary: true)
        action(selectAll, tr("Select All", "모두 선택"), 22, 128, #selector(toggleAll))
        action(cancel, tr("Cancel", "취소"), 280, 106, #selector(close))
        cancel.keyEquivalent = "\u{1b}"
        action(confirm, tr("Uninstall…", "제거…"), 390, 125, #selector(review))
        confirm.hasDestructiveAction = true
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        scan()
    }

    func scan(preserve: Set<Component>? = nil) {
        lock(tr("Checking installed components…", "설치된 구성 요소 확인 중…"))
        DispatchQueue.global(qos: .utility).async {
            var result = Inventory()
            result.scan()
            let snapshot = result
            DispatchQueue.main.async { self.present(snapshot, preserve: preserve) }
        }
    }

    func present(_ snapshot: Inventory, preserve: Set<Component>? = nil) {
        inventory = snapshot
        busy = false
        spinner.stopAnimation(nil)
        cancel.isEnabled = true
        selectAll.isEnabled = true
        for (kind, box) in boxes {
            let bytes = inventory.sizes[kind]
            box.isEnabled = bytes != nil
            box.state = bytes != nil && (preserve ?? [.app, .cycles, .cache]).contains(kind) ? .on : .off
            amounts[kind]?.stringValue = bytes.map(format) ?? tr("Not found", "없음")
            box.title = kind.title
            if kind == .app { box.toolTip = Inventory.main.path }
            if kind == .cycles { box.toolTip = inventory.hasSystemCycles ? Inventory.cycles.path : inventory.user.renderer.path }
            if !kind.keys.isEmpty { box.toolTip = inventory.user.preferences.path }
            if kind == .cycles && !inventory.hasSystemCycles && bytes != nil {
                box.title += tr(" (your account)", " (현재 사용자)")
            }
        }
        update()
        if !snapshot.warnings.isEmpty {
            alert(tr("Some files could not be checked", "일부 파일을 확인할 수 없습니다"), snapshot.warnings.joined(separator: "\n"))
        }
    }

    func format(_ value: Int64) -> String {
        ByteCountFormatter.string(fromByteCount: value, countStyle: .file)
    }

    var selected: Set<Component> {
        inventory.includingHelper(Set(boxes.compactMap { $1.isEnabled && $1.state == .on ? $0 : nil }))
    }

    @objc func update() {
        let items = selected
        confirm.isEnabled = !items.isEmpty
        total.stringValue = format(items.reduce(0) { $0 + (inventory.sizes[$1] ?? 0) })
        selectAll.title = boxes.values.contains { $0.isEnabled && $0.state == .off }
            ? tr("Select All", "모두 선택") : tr("Deselect All", "선택 해제")
        status.stringValue = items.contains(.helper)
            ? tr("The removal tool will also be removed.", "제거 프로그램도 함께 삭제됩니다.")
            : tr("The removal tool will remain in Applications.", "제거 프로그램은 응용 프로그램 폴더에 남습니다.")
    }

    @objc func toggleAll() {
        let enable = boxes.values.contains { $0.isEnabled && $0.state == .off }
        for box in boxes.values where box.isEnabled { box.state = enable ? .on : .off }
        update()
    }

    func lock(_ message: String) {
        busy = true
        for item in [selectAll, cancel, confirm] + Array(boxes.values) { item.isEnabled = false }
        spinner.startAnimation(nil)
        status.stringValue = message
    }

    func alert(_ title: String, _ detail: String) {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = detail
        alert.runModal()
    }

    var running: [NSRunningApplication] {
        NSRunningApplication.runningApplications(withBundleIdentifier: "org.v-ase.desktop")
    }

    @objc func review() {
        let items = selected
        guard !busy, !items.isEmpty else { return }
        if !running.isEmpty {
            let prompt = NSAlert()
            prompt.messageText = tr("Quit v_ase first?", "먼저 v_ase를 종료할까요?")
            prompt.informativeText = tr("Finish rendering and save any open documents. Review your selection again after quitting.",
                                        "렌더링을 마치고 열린 문서를 저장하세요. 종료 후 제거 항목을 다시 확인합니다.")
            prompt.addButton(withTitle: tr("Quit v_ase", "v_ase 종료"))
            prompt.addButton(withTitle: tr("Cancel", "취소"))
            if prompt.runModal() == .alertFirstButtonReturn {
                for app in running { app.terminate() }
                awaitQuit(120, items)
            }
            return
        }
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = tr("Remove the selected items?", "선택한 항목을 제거할까요?")
        let names = Component.allCases.filter { items.contains($0) }.map { "• " + $0.title }.joined(separator: "\n")
        alert.informativeText = names + "\n\n" + total.stringValue + " · " +
            tr("This cannot be undone. Exported presets and projects are kept.", "제거 후에는 되돌릴 수 없습니다. 내보낸 프리셋과 프로젝트는 보존됩니다.")
        if items.contains(.app) { alert.informativeText += "\n\n" + Inventory.main.path }
        if items.contains(.cycles) && inventory.hasSystemCycles { alert.informativeText += "\n" + Inventory.cycles.path }
        if !items.isDisjoint(with: [.presets, .progress, .settings, .cache]) {
            alert.informativeText += "\n" + inventory.user.profile.path
        }
        let remove = alert.addButton(withTitle: tr("Uninstall", "제거"))
        remove.hasDestructiveAction = true
        remove.keyEquivalent = ""
        alert.addButton(withTitle: tr("Cancel", "취소")).keyEquivalent = "\r"
        guard alert.runModal() == .alertFirstButtonReturn, running.isEmpty else { return }
        lock(tr("Verifying files and removing selected items…", "파일 확인 및 선택한 항목 제거 중…"))
        let plan = inventory
        DispatchQueue.global(qos: .userInitiated).async {
            do {
                try plan.uninstall(items)
                DispatchQueue.main.async {
                    self.alert(tr("Removal complete", "제거 완료"), items.contains(.helper)
                        ? tr("The selected items and removal tool were removed.", "선택한 항목과 제거 프로그램을 삭제했습니다.")
                        : tr("The remaining components are still available.", "선택하지 않은 구성 요소는 그대로 사용할 수 있습니다."))
                    self.busy = false
                    self.close()
                }
            } catch {
                DispatchQueue.main.async {
                    if !error.localizedDescription.contains("(-128)") {
                        self.alert(tr("Removal incomplete", "제거를 완료하지 못했습니다"), error.localizedDescription)
                    }
                    self.scan(preserve: items)
                }
            }
        }
    }

    func awaitQuit(_ ticks: Int, _ selection: Set<Component>) {
        if running.isEmpty {
            NSApp.activate(ignoringOtherApps: true)
            scan(preserve: selection)
            return
        }
        guard ticks > 0 else { present(inventory, preserve: selection); return }
        status.stringValue = tr("Waiting for v_ase to quit…", "v_ase 종료 대기 중…")
        for box in boxes.values { box.isEnabled = false }
        selectAll.isEnabled = false
        confirm.isEnabled = false
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { self.awaitQuit(ticks - 1, selection) }
    }

    @objc func close() { NSApp.terminate(nil) }
    func windowShouldClose(_ sender: NSWindow) -> Bool { !busy }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply { busy ? .terminateCancel : .terminateNow }
}

let delegate = RemovalWindow()
NSApplication.shared.setActivationPolicy(.regular)
NSApplication.shared.delegate = delegate
NSApplication.shared.run()
