import SwiftUI
import AppKit
import Combine
import AgentProviders
import RingCore

struct DeviceSheet: View {
    @ObservedObject var model: Console
    @ObservedObject var radio: RingBluetooth
    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            Label("连接实体光环", systemImage: "antenna.radiowaves.left.and.right").font(.title2.bold())
            Text("未绑定的设备正面朝上按住 2 秒，打开 60 秒配对窗口。在下方选择眼前的设备。请在可信环境完成首次配对。")
            Text(radio.status).foregroundStyle(Ink.mint)
            if !radio.connected, !radio.devices.isEmpty {
                ScrollView {
                    VStack(alignment: .leading, spacing: 8) {
                        ForEach(radio.devices) { d in
                            Button(d.label) { radio.select(d.id) }
                        }
                    }.frame(maxWidth: .infinity, alignment: .leading)
                }.frame(height: CGFloat(min(radio.devices.count, 5)) * 32)
            }
            if radio.connected {
                Toggle("允许此光环按键启动 Mac 麦克风", isOn: $model.physicalMic).disabled(!model.ready)
                Text("需先在主窗口启用听写。每次重连后重新允许。未允许时仍可切换会话和查询额度。")
                    .foregroundStyle(.secondary)
            }
            HStack {
                if !radio.connected { Button("扫描光环") { radio.scan() } }
                if radio.active { Button("断开并停止扫描") { radio.disconnect() } }
                Spacer()
                Button("完成") { model.showDevices = false }.keyboardShortcut(.defaultAction)
            }
        }.frame(width: 418).padding(27).preferredColorScheme(.dark)
    }
}

struct Instructions: View {
    @ObservedObject var model: Console
    var body: some View {
        VStack(alignment: .leading, spacing: 15) {
            Text("使用 Light Ring").font(.title2.bold())
            Text("01    虚拟光环").font(.headline).foregroundStyle(Ink.mint)
            Text("选择离线示例，可以播放测试、重试或切换九种状态。虚拟环显示与固件相同的 LED 帧，屏幕辉光仅供预览。设置的电流上限只影响预览。")
            Text("02    连接本机").font(.headline).foregroundStyle(Ink.mint)
            Text("先选「本机 Codex」和「只读联调」，再开目标会话。只读时可切换会话并查询额度。Codex 独立服务通过 Hooks 获取其他窗口的状态。")
            LocalSetupView()
            Text("03    语音与实体按键").font(.headline).foregroundStyle(Ink.mint)
            Text("选择输入语言并启用本机听写。按住虚拟中心键，或在设备页授权后用实体按键，看到青色再说话，松开识别。试试 Status、Quota、Next session。普通文字需在电脑确认，授权留在原窗口。")
            Text("实体按键单击切换会话，双击查看额度，按住半秒说话。翻面或连续按住 8 秒会取消。外圈显示短窗，中圈显示周窗口。内圈琥珀点表示未知，红点表示已耗尽。")
            HStack {
                Link("查看接入指南", destination: URL(string: "https://github.com/vegure/light-ring/blob/dev/companion/PROVIDERS.md")!)
                Spacer()
                Button("知道了") { model.showHelp = false }.keyboardShortcut(.defaultAction)
            }
        }.frame(width: 522).padding(24).preferredColorScheme(.dark)
    }
}

struct ReviewSheet: View {
    let review: Draft
    @ObservedObject var model: Console
    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            Text("确认发送普通文本").font(.title2.bold())
            Text("\(review.key.provider.title)   /   \(review.label)   /   \(review.key.suffix)").font(.headline)
            Text(review.key.id).foregroundStyle(.secondary).textSelection(.enabled)
            ScrollView { Text(review.text).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading) }
                .frame(height: 130).padding().background(.quaternary, in: RoundedRectangle(cornerRadius: 10))
            Text("Codex 将按此会话已有的权限执行任务。请核对目标及全文。文字会出现在本机短时命令参数中，请勿发送密钥。授权请在原窗口处理。").foregroundStyle(.secondary)
            HStack {
                Button("取消") { model.draft = nil }.keyboardShortcut(.cancelAction)
                Button("返回编辑") { model.text = review.text; model.draft = nil }
                Spacer()
                Button("发送至所选会话") { model.confirm(review) }
            }
        }.frame(width: 455).padding(25).preferredColorScheme(.dark)
    }
}

struct TaskSheet: View {
    @ObservedObject var model: Console
    var body: some View {
        VStack(alignment: .leading, spacing: 15) {
            Text("关联本地 12 项自检").font(.title2.bold())
            Text("在本仓库根目录、已配置依赖的 Python 环境运行这条命令。光环会读取匿名计数。程序不会替你执行命令、发送 Codex 消息或改变原会话的权限。")
            if let link = model.taskLink {
                Text(link.command).font(.system(.callout, design: .monospaced)).textSelection(.enabled)
                    .padding().background(.quaternary, in: RoundedRectangle(cornerRadius: 9))
                Text("只用于本机，5 分钟内有效。切换会话会解除关联，已启动的测试仍会继续。").foregroundStyle(.secondary)
                HStack {
                    Button("解除关联") { model.stopTask() }
                    Spacer()
                    Button("复制命令") {
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(link.command, forType: .string)
                        model.showTask = false
                    }.keyboardShortcut(.defaultAction)
                }
            }
        }.frame(width: 452).padding(25).preferredColorScheme(.dark)
    }
}

@MainActor
private func openConsole(_ openWindow: OpenWindowAction, power: DisplayPower) {
    openWindow(id: "console")
    NSApplication.shared.activate(ignoringOtherApps: true)
    // Reordering a recently closed window may produce no AppKit notification.
    power.requestWindowCheck()
}

struct RootView: View {
    let model: Console
    @Environment(\.openWindow) var openWindow
    @ObservedObject private var power: DisplayPower

    init(model: Console) {
        self.model = model
        power = model.displayPower
    }

    var body: some View {
        ZStack {
            if power.closed {
                Ink.ground.frame(minWidth: 955, minHeight: 662).preferredColorScheme(.dark)
            } else {
                DashboardContent(model: model)
            }
        }
        .background { RingVisibility(model: model).allowsHitTesting(false) }
        .onAppear {
            model.openWindow = { [openWindow, weak power = power] in
                if let power { openConsole(openWindow, power: power) }
            }
        }
    }
}

private struct DashboardContent: View {
    @ObservedObject var model: Console

    var body: some View {
        Dashboard(model: model)
            .sheet(isPresented: $model.showDevices) { DeviceSheet(model: model, radio: model.bluetooth) }
            .sheet(isPresented: $model.showHelp) { Instructions(model: model) }
            .sheet(isPresented: $model.showTask) { TaskSheet(model: model) }
            .sheet(item: $model.draft) { review in ReviewSheet(review: review, model: model) }
            .confirmationDialog("连接本机 Codex？", isPresented: $model.askConnect) {
                Button("只读联调 · 禁止投递") { model.connect(monitor: true) }
                if model.pinnedSocket == nil {
                    Button("连接并允许电脑确认后投递") { model.connect() }
                }
                Button("取消", role: .cancel) {}
            } message: {
                Text(model.pinnedSocket == nil
                    ? "只读联调可查看 Codex 会话状态并按需查询账户额度。启用投递后，普通文字仍需逐条预览和确认。"
                    : "此窗口已绑定本机指定的 Codex 共享服务。仅允许查看状态和 Codex 额度。")
            }
            .onDisappear { if model.listening == .screen { model.cancelSpeech() } }
    }
}

private struct MenuPanel: View {
    @ObservedObject var model: Console
    @Environment(\.openWindow) var openWindow
    var body: some View {
        Text(model.live ? (model.monitorOnly ? "本机 Codex · 只读" : "本机 Codex") : "离线示例")
        DisplayModeLabel(power: model.displayPower)
        if let s = model.selected {
            Text("\(s.provider.title) · \(s.phase.title)")
            if let quota = s.quota?.valid(at: Date()) {
                let a = quota.short?.percent ?? "未知"
                let b = quota.weekly?.percent ?? "未知"
                Text("外圈 \(a) · 中圈 \(b)")
            }
        }
        Divider()
        ForEach(model.shelf.sessions, id: \.key) { s in
            Button("\(model.shelf.selection == s.key ? "✓ " : "")\(s.provider.title) · \(s.label) · \(s.key.suffix)") { model.select(s.key) }
        }
        Divider()
        Button("查询额度") { model.query(announce: true) }
            .disabled(model.selected == nil || model.requesting)
        Button("打开 Light Ring") { openConsole(openWindow, power: model.displayPower) }
        Button("退出 Light Ring") { model.stop(); NSApp.terminate(nil) }.keyboardShortcut("q")
    }
}

/// Keep the shared console alive without forwarding all of its changes to
/// both scenes. The menu and dashboard observe the console independently.
@MainActor
final class AppOwner: ObservableObject {
    let model: Console
    @Published private(set) var listening = false

    init(model: Console) {
        self.model = model
        model.$listening.map { $0 != nil }.removeDuplicates().assign(to: &$listening)
    }
}

@main
struct LightRingApp: App {
    @StateObject private var owner: AppOwner
    init() {
        let args = CommandLine.arguments
        if args.dropFirst().first == "--verify-speech" {
            guard args.count == 2 else { exit(64) }
            let _ = NSApplication.shared
            NSApp.setActivationPolicy(.prohibited)
            Task { @MainActor in exit(await SpeechCheck.run()) }
            RunLoop.main.run()
            exit(2)
        }
        let pinned: URL?
        if args.dropFirst().first == "--observe-codex" {
            guard args.count == 3, args[2].hasPrefix("/") else { exit(64) }
            pinned = URL(fileURLWithPath: args[2])
        } else { pinned = nil }
        _owner = StateObject(wrappedValue: AppOwner(model: Console(pinnedSocket: pinned)))
        if args.dropFirst().first == "--verify-live" {
            guard let request = LiveCheck.Request(Array(args.dropFirst(2))) else { exit(64) }
            let _ = NSApplication.shared
            NSApp.setActivationPolicy(.prohibited)
            Task { @MainActor in
                let code = await LiveCheck.run(request)
                exit(code)
            }
            RunLoop.main.run()
            exit(2)
        }
        if args.dropFirst().first?.hasPrefix("--snapshot") == true {
            guard args.count == 3 && ["--snapshot", "--snapshot-quota", "--snapshot-approval"].contains(args[1])
            else { exit(64) }
            // Reproducible rendering from offline fixtures only. Never capture the desktop.
            let _ = NSApplication.shared
            NSApp.setActivationPolicy(.prohibited)
            let session = Console(automate: false)
            if args[1] == "--snapshot-quota" { session.query() }
            if args[1] == "--snapshot-approval" { session.setExample(.approval) }
            let panel = Dashboard(model: session, pausedAt: args[1] == "--snapshot-approval" ? 110 : 570)
                .environment(\.colorScheme, .dark)
                .frame(width: 1030, height: 710)
            let view = NSHostingView(rootView: panel)
            view.frame = CGRect(x: 0, y: 0, width: 1030, height: 710)
            view.appearance = NSAppearance(named: .darkAqua)
            view.layoutSubtreeIfNeeded()
            guard let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { exit(2) }
            view.cacheDisplay(in: view.bounds, to: rep)
            guard let png = rep.representation(using: .png, properties: [:]) else { exit(3) }
            do { try png.write(to: URL(fileURLWithPath: args[2]), options: .withoutOverwriting) }
            catch { exit(4) }
            exit(0)
        }
    }
    var body: some Scene {
        Window(AppInfo.windowTitle, id: "console") {
            RootView(model: owner.model)
        }
        .defaultSize(width: 1030, height: 710).windowResizability(.contentMinSize)
        MenuBarExtra {
            MenuPanel(model: owner.model)
        } label: {
            Image(systemName: owner.listening ? "mic.fill" : "circle.circle")
        }
    }
}
