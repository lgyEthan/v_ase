import Foundation

let fm = FileManager.default
let korean = Locale.preferredLanguages.first?.hasPrefix("ko") == true
func tr(_ en: String, _ ko: String) -> String { korean ? ko : en }

enum Component: Int, CaseIterable {
    case app, cycles, cache, presets, settings, progress, helper

    var title: String {
        switch self {
        case .app: return "v_ase"
        case .cycles: return tr("Cycles renderer", "Cycles 렌더러")
        case .cache: return tr("Caches and temporary files", "캐시 및 임시 파일")
        case .presets: return tr("Saved graph presets", "저장한 그래프 프리셋")
        case .settings: return tr("App preferences and visual defaults", "앱 환경설정 및 기본 표시 설정")
        case .progress: return tr("Tutorial progress", "튜토리얼 진행 기록")
        case .helper: return tr("Removal tool", "제거 프로그램")
        }
    }

    var keys: [String] {
        switch self {
        case .presets: return ["trajectory_energy_presets", "rdf_presets"]
        case .settings: return ["visual_defaults", "trajectory_energy_background", "rdf_background"]
        case .progress: return ["tutorial_progress"]
        default: return []
        }
    }
}

struct RemovalError: LocalizedError {
    let errorDescription: String?
    init(_ message: String) { errorDescription = message }
}

func run(_ command: String, _ arguments: [String]) throws -> String {
    let process = Process()
    let pipe = Pipe()
    process.executableURL = URL(fileURLWithPath: command)
    process.arguments = arguments
    process.standardOutput = pipe
    process.standardError = pipe
    try process.run()
    pipe.fileHandleForWriting.closeFile()
    let text = String(decoding: pipe.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
    process.waitUntilExit()
    if process.terminationStatus != 0 { throw RemovalError(String(text.prefix(800))) }
    return text
}

func exists(_ url: URL) -> Bool { fm.fileExists(atPath: url.path) }

struct UserStore {
    let library: URL
    var profile: URL { library.appendingPathComponent("Application Support/v_ase") }
    var preferences: URL { profile.appendingPathComponent("preferences.json") }
    // The main windows use session.fromPartition("persist:v_ase-desktop").
    // Older builds stored Chromium data directly in the profile.
    var partition: URL { profile.appendingPathComponent("Partitions/v_ase-desktop") }
    var renderer: URL { profile.appendingPathComponent("renderers/cycles") }

    // Check each ancestor, including the user's Library. A linked profile is
    // never a reason to follow the link and delete its destination.
    func checked(_ url: URL) throws {
        var item = url
        while true {
            guard item.path == library.path || item.path.hasPrefix(library.path + "/"),
                  (try? fm.destinationOfSymbolicLink(atPath: item.path)) == nil else {
                throw RemovalError(tr("Unsafe path. Kept ", "경로를 확인할 수 없어 보존했습니다. ") + url.path)
            }
            if item.path == library.path { break }
            item = item.deletingLastPathComponent()
        }
    }

    func read() throws -> [String: Any] {
        try checked(preferences)
        if !exists(preferences) { return [:] }
        guard let size = try preferences.resourceValues(forKeys: [.fileSizeKey]).fileSize, size <= 8 * 1024 * 1024,
              let values = try JSONSerialization.jsonObject(with: Data(contentsOf: preferences)) as? [String: Any],
              values["schema"] as? String == "v_ase.user_preferences.v1" else {
            throw RemovalError(tr("Unrecognized preferences. Kept ", "알 수 없는 설정 형식으로 보존했습니다. ") + preferences.path)
        }
        return values
    }

    func files(_ kind: Component) throws -> [URL] {
        var paths: [URL] = []
        switch kind {
        case .cache:
            let caches = ["Cache", "Code Cache", "GPUCache", "DawnGraphiteCache", "DawnWebGPUCache",
                          "ShaderCache", "GraphiteDawnCache", "Crashpad", "blob_storage", "Shared Dictionary",
                          "declarative_performance_observer.db", "declarative_performance_observer.db-journal"]
            paths = [profile, partition].flatMap { base in caches.map { base.appendingPathComponent($0) } }
            paths.append(profile.appendingPathComponent("backend.log"))
            paths.append(library.appendingPathComponent("Caches/org.v-ase.desktop"))
        case .settings:
            let settings = ["Local Storage", "Session Storage", "Preferences", "Cookies", "Cookies-journal",
                            "Network Persistent State", "Local State", "TransportSecurity", "SharedStorage",
                            "Trust Tokens", "Trust Tokens-journal", "DIPS", "DIPS-journal"]
            paths = [profile, partition].flatMap { base in settings.map { base.appendingPathComponent($0) } }
            paths.append(renderer.appendingPathComponent("executable.json"))
            paths.append(renderer.appendingPathComponent("bundled-enabled"))
            paths.append(library.appendingPathComponent("Preferences/org.v-ase.desktop.plist"))
        case .cycles:
            // Older downloaded engines have an active digest. External renderer
            // paths in executable.json are never used as removal targets.
            let marker = renderer.appendingPathComponent("active")
            try checked(marker)
            if exists(marker), let spec = Bundle.main.url(forResource: "cycles", withExtension: "mtree") {
                let name = try String(contentsOf: marker, encoding: .ascii).trimmingCharacters(in: .whitespacesAndNewlines)
                guard name.range(of: "^[a-f0-9]{64}$", options: .regularExpression) != nil else { break }
                let engine = renderer.appendingPathComponent(name)
                try checked(engine)
                if (try? run("/usr/sbin/mtree", ["-f", spec.path, "-p", engine.path])) == "" {
                    paths = [marker, engine]
                }
            }
        default: break
        }
        return try paths.filter { item in
            try checked(item)
            guard exists(item) else { return false }
            // Avoid deleting a misplaced project inside a cache or browser store.
            if kind != .cycles, let walk = fm.enumerator(atPath: item.path) {
                for case let entry as String in walk {
                    let file = (entry as NSString).lastPathComponent.lowercased()
                    if ["chgcar", "locpot", "poscar", "contcar", "elfcar", "parchg"].contains(file)
                        || ["vase", "traj", "extxyz", "xyz", "html", "cif", "cube", "xsf", "vasp", "pdb"]
                            .contains((file as NSString).pathExtension) {
                        throw RemovalError(tr("A document was found. Kept ", "문서가 발견되어 보존했습니다. ") + item.path)
                    }
                }
            }
            return true
        }
    }

    func remove(_ kinds: Set<Component>) throws {
        let paths = try kinds.flatMap { try files($0).reversed() }
        let keys = Set(kinds.flatMap { $0.keys })
        if !keys.isEmpty {
            var values = try read()
            if !keys.isDisjoint(with: values.keys) {
                for key in keys { values.removeValue(forKey: key) }
                if values.keys.allSatisfy({ $0 == "schema" }) {
                    try fm.removeItem(at: preferences)
                } else {
                    let data = try JSONSerialization.data(withJSONObject: values, options: [.prettyPrinted, .sortedKeys])
                    try data.write(to: preferences, options: .atomic)
                    try fm.setAttributes([.posixPermissions: 0o600], ofItemAtPath: preferences.path)
                }
            }
        }
        for item in paths {
            try checked(item)
            try fm.removeItem(at: item)
        }
        // Never recursively delete the profile, even when every box was ticked.
        for item in [renderer, renderer.deletingLastPathComponent(), partition, partition.deletingLastPathComponent(), profile] {
            if (try? checked(item)) != nil { _ = rmdir(item.path) }
        }
    }
}

struct Inventory {
    static let folder = URL(fileURLWithPath: "/Applications/v_ase", isDirectory: true)
    static let main = URL(fileURLWithPath: "/Applications/v_ase.app")
    static let helper = folder.appendingPathComponent("Uninstall v_ase.app")
    static let cycles = URL(fileURLWithPath: "/Library/Application Support/org.v-ase.desktop/Cycles")
    let user = UserStore(library: fm.homeDirectoryForCurrentUser.appendingPathComponent("Library"))
    var sizes = [Component: Int64]()
    var warnings = [String]()
    var hasSystemCycles = false

    mutating func scan() {
        let prefs: [String: Any]
        do { prefs = try user.read() }
        catch { prefs = [:]; warnings.append(error.localizedDescription) }
        hasSystemCycles = exists(Self.cycles)
        for kind in Component.allCases {
            do {
                var files = try user.files(kind)
                if kind == .app && exists(Self.main) { files.append(Self.main) }
                if kind == .cycles && hasSystemCycles { files.append(Self.cycles) }
                if kind == .helper && exists(Self.helper) { files.append(Self.helper) }
                let fields = prefs.filter { kind.keys.contains($0.key) }
                if !files.isEmpty || !fields.isEmpty {
                    var size = fields.isEmpty ? 0 : Int64(try JSONSerialization.data(withJSONObject: fields).count)
                    for path in files {
                        let output = try run("/usr/bin/du", ["-sk", path.path])
                        size += (Int64(output.prefix(while: { $0.isNumber })) ?? 0) * 1024
                    }
                    sizes[kind] = size
                }
            } catch { warnings.append(error.localizedDescription) }
        }
    }

    func includingHelper(_ kinds: Set<Component>) -> Set<Component> {
        let keepApp = exists(Self.main) && !kinds.contains(.app)
        let keepCycles = sizes[.cycles] != nil && !kinds.contains(.cycles)
        return !keepApp && !keepCycles && sizes[.helper] != nil ? kinds.union([.helper]) : kinds
    }

    // Privilege boundary. Embed the reviewed guard at compile time. Never
    // substitute profile data, file paths, or a user-provided command here.
    func uninstall(_ chosen: Set<Component>) throws {
        if !chosen.isDisjoint(with: [.settings, .presets, .progress]) { _ = try user.read() }
        for kind in chosen { _ = try user.files(kind) }
        var parts: [String] = []
        if chosen.contains(.cycles) && hasSystemCycles { parts.append("cycles") }
        if chosen.contains(.app) {
            parts.append(!chosen.contains(.helper) && !hasSystemCycles ? "app-keep-helper" : "app")
        }
        if parts.isEmpty && chosen.contains(.helper) { parts.append("uninstaller") }
        if !parts.isEmpty {
            let script = "set -eu\nPATH=/usr/bin:/bin:/usr/sbin:/sbin\nexport PATH\n" + ownershipChecks
                + "\nremove_selection / " + parts.joined(separator: " ") + "\n"
            let escaped = script.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\"")
            let source = "do shell script (\"/bin/sh -c \" & quoted form of \"" + escaped + "\") with administrator privileges"
            _ = try run("/usr/bin/osascript", ["-e", source])
        }
        try user.remove(chosen)
    }
}
