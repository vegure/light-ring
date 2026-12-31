import AppKit
import CryptoKit
import Darwin
import Foundation
import SwiftUI

/// Display a command only for the Codex helper installed by this app version.
/// A migrated installation can keep its previously trusted command path.
enum LocalSetup {
    static var installedCommand: String? {
        guard let resources = Bundle.main.resourceURL else { return nil }
        let base = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/LightRing/Integration-v1")
        return command(base: base, resources: resources)
    }

    private static func installedFile(_ url: URL) -> Data? {
        guard url.resolvingSymlinksInPath().path == url.path else { return nil }
        let fd = open(url.path, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC)
        guard fd >= 0 else { return nil }
        defer { Darwin.close(fd) }
        var info = stat()
        guard fstat(fd, &info) == 0, info.st_mode & S_IFMT == S_IFREG,
              info.st_uid == getuid(), info.st_nlink == 1, info.st_mode & 0o022 == 0,
              info.st_size > 0, info.st_size <= 2_097_152 else { return nil }
        var contents = [UInt8](repeating: 0, count: Int(info.st_size))
        guard Darwin.read(fd, &contents, contents.count) == info.st_size else { return nil }
        return Data(contents)
    }

    static func command(base: URL, resources: URL) -> String? {
        guard base.isFileURL, resources.isFileURL, base.path.hasPrefix("/"),
              base.path.rangeOfCharacter(from: .controlCharacters.union(.newlines)) == nil,
              let data = installedFile(base.appendingPathComponent("install.json")),
              let receipt = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
              receipt["schema"] as? Int == 2,
              let targets = receipt["targets"] as? [String: [String: Any]],
              targets.count == 1, targets["codex"] != nil,
              let bridge = receipt["bridge"] as? String,
              ["Codex/bridge.py", "ClaudeMod/bridge.py"].contains(bridge),
              let files = receipt["files"] as? [String: String], files.count == 1,
              let installed = installedFile(base.appendingPathComponent(bridge)),
              let reference = try? Data(contentsOf: resources.appendingPathComponent("Codex/bridge.py")),
              installed == reference,
              files[bridge] == SHA256.hash(data: reference).map({ String(format: "%02x", $0) }).joined()
        else { return nil }
        let path = base.appendingPathComponent(bridge).path.replacingOccurrences(of: "'", with: "'\\''")
        return "/usr/bin/python3 -I '\(path)' config codex"
    }
}

private final class SetupState: ObservableObject {
    @Published var command: String?
    @Published var copied = false
}

struct LocalSetupView: View {
    @StateObject private var setup = SetupState()

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Codex Hooks").font(.headline)
            if let command = setup.command {
                Text("此命令只打印配置。若已安装 Hooks，请在 Codex 的 /hooks 中核对来源和信任状态，再打开新会话。")
                Text(command).font(.system(.caption, design: .monospaced)).textSelection(.enabled)
                    .padding(12).background(.quaternary, in: RoundedRectangle(cornerRadius: 8))
                HStack {
                    Text("请在可信的项目中核对命令后手动执行。").foregroundStyle(.secondary).font(.caption)
                    Spacer()
                    Button(setup.copied ? "已复制" : "复制命令") {
                        guard LocalSetup.installedCommand == command else {
                            setup.command = nil
                            return
                        }
                        NSPasteboard.general.clearContents()
                        setup.copied = NSPasteboard.general.setString(command, forType: .string)
                    }
                }
            } else {
                Text("请按 companion/INSTALL.md 在可信的 Light Ring 仓库根目录预览安装或升级计划。检查后再使用 --install。").foregroundStyle(.secondary)
                Text("/usr/bin/python3 -I companion/Scripts/install-integration.py")
                    .font(.system(.caption, design: .monospaced)).textSelection(.enabled)
            }
        }
        .onAppear {
            setup.command = LocalSetup.installedCommand
            setup.copied = false
        }
    }
}
