import SwiftUI
import AppKit

/// The app can be moved after building. Resolve helper paths when the user
/// opens help and show the entire command before they choose what to copy.
enum LocalSetup: String, CaseIterable, Identifiable {
    case codex = "Codex Hooks"
    case claude = "Claude Mod"
    case status = "Claude 状态栏"

    var id: String { rawValue }
    var description: String {
        switch self {
        case .codex: return "仅打印配置。已安装本项目的 Hooks 时无需重复添加。用 /hooks 核对来源和信任状态，再打开新会话。"
        case .claude: return "启动加载私有 Mod 的新会话。启动器会进入已登记的仓库。连接时选择只读联调，Claude Code 只同步状态。"
        case .status: return "旧版 CLI 可临时加载 Hooks 和额度状态栏。这会替换本次会话的状态栏，收到模型回复后才可能看到额度。退出即停用。"
        }
    }

    // Claude Code generates local type declarations in its plugin directory.
    // Keep them out of the signed app and the tracked project sources.
    static var installed: URL? {
        let dir = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/LightRing/Integration-v1/ClaudeMod")
        let files = ["bridge.py", ".claude-plugin/plugin.json", "hooks/hooks.json", "hooks/register.js"]
        return files.allSatisfy { FileManager.default.isReadableFile(atPath: dir.appendingPathComponent($0).path) } ? dir : nil
    }

    func command(_ directory: URL) -> String? {
        let path = directory.path
        guard directory.isFileURL, path.hasPrefix("/"),
              path.rangeOfCharacter(from: .controlCharacters.union(.newlines)) == nil else { return nil }
        func quoted(_ s: String) -> String { "'" + s.replacingOccurrences(of: "'", with: "'\\''") + "'" }
        let helper = "/usr/bin/python3 -I " + quoted(directory.appendingPathComponent("bridge.py").path)
        switch self {
        case .codex: return helper + " config codex"
        case .claude:
            let launcher = directory.deletingLastPathComponent().appendingPathComponent("claude-light-ring")
            if directory == Self.installed, FileManager.default.isExecutableFile(atPath: launcher.path) {
                return quoted(launcher.path)
            }
            return "claude --plugin-dir " + quoted(path)
        case .status: return "claude --settings \"$(\(helper) config claude-status)\""
        }
    }
}

private final class SetupSelection: ObservableObject {
    @Published var choice = LocalSetup.codex
    @Published var copied: String?
}

struct LocalSetupView: View {
    @StateObject private var selection = SetupSelection()

    var body: some View {
        let choice = selection.choice
        VStack(alignment: .leading, spacing: 12) {
            Picker("本机接入", selection: $selection.choice) {
                ForEach(LocalSetup.allCases) { option in Text(option.rawValue).tag(option) }
            }.pickerStyle(.segmented).labelsHidden()
            Text(choice.description).fixedSize(horizontal: false, vertical: true)
            if let directory = LocalSetup.installed, let command = choice.command(directory) {
                Text(command).font(.system(.caption, design: .monospaced))
                    .textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(12).background(.quaternary, in: RoundedRectangle(cornerRadius: 8))
                HStack {
                    Text("请在可信的项目中核对命令后手动执行。").foregroundStyle(.secondary).font(.caption)
                    Spacer()
                    Button(selection.copied == command ? "已复制" : "复制命令") {
                        NSPasteboard.general.clearContents()
                        if NSPasteboard.general.setString(command, forType: .string) { selection.copied = command }
                    }
                }
            } else {
                Text("请按 companion/INSTALL.md 在可信的 Light Ring 仓库根目录预览安装计划。检查后再使用 --install。").foregroundStyle(.secondary)
                Text("/usr/bin/python3 -I companion/Scripts/install-integration.py")
                    .font(.system(.caption, design: .monospaced)).textSelection(.enabled)
            }
        }
    }
}
