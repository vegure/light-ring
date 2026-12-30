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
        case .codex: return "只打印配置。检查后合入受信项目的 .codex/hooks.json，保留原有项，重启目标窗口并检查 /hooks。移动应用后须更新路径。"
        case .claude: return "在目标项目中启动兼容 Mod 的新会话。仅本次加载，允许同步状态、读取主会话已报告的额度和接收你确认过的普通文字。"
        case .status: return "旧版 CLI 可临时加载 Hooks 和额度状态栏。这会替换本次会话的状态栏，收到模型回复后才可能看到额度。退出即停用。"
        }
    }

    static var bundled: URL? {
        guard let dir = Bundle.main.resourceURL?.appendingPathComponent("ClaudeMod") else { return nil }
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
        case .claude: return "claude --plugin-dir " + quoted(path)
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
            if let directory = LocalSetup.bundled, let command = choice.command(directory) {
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
                Text("未找到打包的接入脚本，请按仓库的接入指南操作。").foregroundStyle(.secondary)
            }
        }
    }
}
