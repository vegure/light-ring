import AgentProviders
import AppKit
import Combine
import Foundation
import RingCore

protocol SessionSource: Actor {
    func updates() async -> AsyncStream<SessionUpdate>
    func resetFeed() async
    func refreshQuota(for session: AgentSession) async throws -> Quota?
    func send(_ text: String, to session: AgentSession) async throws
    nonisolated func revokePulse()
    func shutdown() async
}

extension AgentBridge: SessionSource {}

/// One owner for app, menu bar and physical ring. Only the explicit Connect
/// action constructs a provider bridge. The initial view is completely offline.
@MainActor
final class Console: ObservableObject {
    enum Origin: Equatable { case screen, device(UInt16) }
    @Published private(set) var live = false
    @Published private(set) var monitorOnly = false
    @Published private(set) var shelf = SessionShelf()
    @Published private(set) var progress: WorkProgress?
    @Published private(set) var showingQuota = false
    @Published private(set) var requesting = false
    @Published private(set) var quotaIssue: String?
    @Published private(set) var listening: Origin?
    @Published private(set) var transcribing = false
    @Published private(set) var level: Int?
    @Published private(set) var diagnostics: [String] = []
    @Published private(set) var hint = "离线示例 · 可切换会话，或播放 12 项测试。"
    @Published private(set) var ready = false
    @Published private(set) var authorizing = false
    @Published private(set) var sending = false
    @Published private(set) var replay: DemoRun?
    @Published private(set) var began = Date()
    @Published var language = SpeechLanguage.english {
        didSet { if language != oldValue { disableVoice() } }
    }
    @Published var speakBack = true {
        didSet { if !speakBack { cancelSpeech() } }
    }
    @Published var draft: Draft? {
        didSet {
            draftExpiry?.cancel()
            guard let id = draft?.id else { return }
            draftExpiry = Task { [weak self] in
                do { try await Task.sleep(for: .seconds(45)) } catch { return }
                guard let self, self.draft?.id == id else { return }
                self.draft = nil
                self.hint = "原会话已变化或草稿已过期。"
            }
        }
    }
    @Published var text = ""
    @Published var physicalMic = false {
        didSet {
            if !physicalMic { events.cancelPress(); cancelSpeech() }
            publish()
        }
    }
    @Published var cap: UInt32 = 30
    @Published var showDevices = false
    @Published var showHelp = false
    @Published var showTask = false
    @Published private(set) var taskLink: ProgressLink?
    @Published private(set) var taskReading: TaskReading?
    @Published var askConnect = false
    private var center = CenterKey()
    private var screenDown = false
    private var centerTask: Task<Void, Never>?
    private var subscriptions = Set<AnyCancellable>()

    lazy var displayPower = DisplayPower()
    let bluetooth = RingBluetooth()
    private let voice: any SpeechIO
    private let makeSource: (() -> any SessionSource)?
    let pinnedSocket: URL?
    private var bridge: (any SessionSource)?
    private var subscription: Task<Void, Never>?
    private var stale: Task<Void, Never>?
    private var draftExpiry: Task<Void, Never>?
    var didAcceptSnapshot: (() -> Void)?
    private var heartbeat: Task<Void, Never>?
    private var overlay: Task<Void, Never>?
    private var timeline: Task<Void, Never>?
    private var monitor: Task<Void, Never>?
    private var inquiry: Task<Void, Never>?
    private var delivery: Task<Void, Never>?
    private var events = EventFilter()
    private var refreshID = UUID()
    private var lastPacket: RingSnapshot?
    private var lastMeter: TimeInterval = 0
    private var captureID: UUID?
    private var authorizingID = UUID()
    var openWindow: (() -> Void)?

    init(automate: Bool = true, speech: (any SpeechIO)? = nil, pinnedSocket: URL? = nil,
         makeSource: (() -> any SessionSource)? = nil) {
        self.pinnedSocket = pinnedSocket
        voice = speech ?? MacVoice()
        self.makeSource = makeSource
        loadExamples()
        bluetooth.linkChanged = { [weak self] up in
            guard let self else { return }
            self.deviceHeartbeat(up)
            self.events = EventFilter()
            self.physicalMic = false
            self.shelf.rotate()
            self.invalidate()
            self.hint = up ? "设备已连接。需要按键录音时，请单独允许硬件按键。" : "设备已断开。虚拟灯环继续工作。"
            self.publish(force: true)
        }
        bluetooth.packet = { [weak self] data in self?.receive(data) }
        if automate {
            let system = NSWorkspace.shared.notificationCenter
            // A dark display is normal for a desk indicator. Keep the selected
            // agent visible but stop capture and discard all pending text.
            system.publisher(for: NSWorkspace.screensDidSleepNotification)
                .receive(on: DispatchQueue.main)
                .sink { [weak self] _ in self?.screenSleeping() }.store(in: &subscriptions)
            for name in [NSWorkspace.willSleepNotification, NSWorkspace.sessionDidResignActiveNotification] {
                system.publisher(for: name).receive(on: DispatchQueue.main)
                    .sink { [weak self] _ in self?.suspend() }.store(in: &subscriptions)
            }
            NotificationCenter.default.publisher(for: NSApplication.willTerminateNotification)
                .sink { [weak self] _ in self?.stop() }.store(in: &subscriptions)
            NotificationCenter.default.publisher(for: NSApplication.didResignActiveNotification)
                .sink { [weak self] _ in self?.cancelCenter() }.store(in: &subscriptions)
            for name in [NSWorkspace.didWakeNotification, NSWorkspace.sessionDidBecomeActiveNotification] {
                system.publisher(for: name).receive(on: DispatchQueue.main)
                    .sink { [weak self] _ in
                        guard let bridge = self?.bridge else { return }
                        Task { await bridge.resetFeed() }
                    }.store(in: &subscriptions)
            }
            if pinnedSocket != nil { connect(monitor: true) }
        }
    }

    var selected: AgentSession? { shelf.selected }

    func quotaUnlinked(_ session: AgentSession) -> Bool {
        live && session.binding == nil && (session.source == .index || session.source == .hook)
    }
    var canListen: Bool { ready && selected != nil && selected?.phase != .approval && !sending && draft == nil }
    var isArmed: Bool { physicalMic && canListen && !transcribing }
    var onAir: Bool { listening != nil || transcribing }
    var receivingAudio: Bool { listening != nil && level != nil }
    var frame: RingSnapshot {
        var target = selected
        if let job = taskReading, target?.phase != .approval && target?.phase != .waitingUser {
            target?.phase = job.phase
        }
        if requesting && target?.phase != .approval { target?.phase = .waitingService }
        return RingSnapshot(session: target, token: shelf.token, progress: progress,
                            quota: showingQuota, microphone: level, armed: isArmed, demo: !live)
    }

    private func publish(force: Bool = false) {
        let next = frame
        if let p = lastPacket?.packet, p[2] != next.packet[2] || p[3] & 3 != next.packet[3] & 3 ||
            p[4...7] != next.packet[4...7] { began = Date() }
        if force || next != lastPacket { bluetooth.offer(next) }
        lastPacket = next
    }

    // The firmware's six-second link watchdog is independent of agent state.
    // No paired device means no periodic BLE work.
    private func deviceHeartbeat(_ connected: Bool) {
        heartbeat?.cancel()
        guard connected else { heartbeat = nil; return }
        heartbeat = Task { [weak self] in
            while !Task.isCancelled {
                do { try await Task.sleep(for: .seconds(2)) } catch { return }
                guard let self else { return }
                self.publish(force: true)
            }
        }
    }

    private func markPresent() {
        stale?.cancel()
        guard !shelf.sessions.isEmpty else { return }
        stale = Task { [weak self] in
            do { try await Task.sleep(for: .seconds(12)) } catch { return }
            guard let self, self.live, !Task.isCancelled else { return }
            self.cancelDelivery()
            self.shelf.clear()
            self.invalidate()
            self.hint = "电脑端状态过期，恢复后请重新选择会话。"
            self.publish(force: true)
            await self.bridge?.resetFeed()
        }
    }

    private func loadExamples() {
        let examples = Examples.sessions(now: Date())
        shelf.clear()
        shelf.replace(examples)
        shelf.select(examples[0].key)
        progress = WorkProgress(8, of: 12)
        hint = "离线示例 · 可切换会话，或播放 12 项测试。"
        publish(force: true)
    }

    func connect(monitor: Bool = false) {
        guard !live else { return }
        invalidate()
        physicalMic = false
        shelf.clear()
        diagnostics = []
        monitorOnly = monitor || pinnedSocket != nil
        live = true
        hint = "正在读取本机 Codex 会话…"
        publish(force: true)
        let local = makeSource?() ?? (monitorOnly ? AgentBridge.monitor(codexSocket: pinnedSocket) : AgentBridge())
        bridge = local
        subscription = Task { [weak self] in
            for await change in await local.updates() {
                guard let self, !Task.isCancelled, self.bridge === local else { return }
                switch change {
                case let .snapshot(rows, notes): self.accept(rows, notes: notes)
                case .alive: self.markPresent()
                }
            }
        }
    }

    func accept(_ sessions: [AgentSession], notes: [String]) {
        guard live else { return }
        let previous = selected
        shelf.replace(monitorOnly ? sessions.map { row in
            var safe = row
            safe.canSend = false
            return safe
        } : sessions)
        markPresent()
        if diagnostics != notes { diagnostics = notes }
        if previous?.key != selected?.key {
            cancelDelivery()
            let interrupted = requesting ? "额度查询过程中连接已变化。" : quotaIssue
            invalidate()
            // A timed-out Codex transport is retired. Its replacement has a
            // new binding, so keep the reason visible without reselecting it.
            quotaIssue = interrupted
            hint = interrupted.map { $0 + " 当前额度未知，请重新选择会话。" } ?? "原会话不可用，请重新选择。"
        } else if selected == nil {
            if quotaIssue == nil {
                hint = sessions.isEmpty ? "未找到可用会话。请检查本机工具及接入设置。" : "选择左侧会话开始同步。"
            }
        } else if let phase = selected?.phase, phase != previous?.phase {
            if phase == .approval || phase == .unknown || phase == .stopped {
                invalidate()
                shelf.rotate()
            } else if draft != nil {
                draft = nil
            }
            hint = phase == .approval ? "有待授权操作，请回到原窗口确认。" : phase.title
        }
        if let draft, draft.target(in: shelf, now: Date()) == nil {
            self.draft = nil
            hint = "原会话已变化或草稿已过期。"
        }
        publish()
        didAcceptSnapshot?()
    }

    private func closeBridge() {
        cancelDelivery()
        subscription?.cancel()
        subscription = nil
        stale?.cancel()
        stale = nil
        if let bridge {
            bridge.revokePulse()
            Task { await bridge.shutdown() }
        }
        bridge = nil
    }

    func disconnect() {
        closeBridge()
        invalidate()
        physicalMic = false
        live = false
        monitorOnly = false
        diagnostics = []
        loadExamples()
    }

    func suspend() {
        cancelDelivery()
        // Wake revalidates the feed. The old snapshot no longer needs an expiry.
        stale?.cancel()
        stale = nil
        physicalMic = false
        invalidate()
        shelf.rotate()
        if live { shelf.clear() }
        publish(force: true)
    }

    func screenSleeping() {
        physicalMic = false
        draft = nil
        text = ""
        cancelCenter()
        stopOverlay()
        publish(force: true)
    }

    func stop() {
        openWindow = nil
        heartbeat?.cancel()
        closeBridge()
        invalidate()
        bluetooth.disconnect()
    }

    private func invalidate() {
        quotaIssue = nil
        stopTask()
        cancelCenter()
        cancelSpeech()
        draft = nil
        text = ""
        progress = nil
        events.cancelPress()
        stopOverlay()
        timeline?.cancel()
        replay = nil
    }

    func select(_ key: SessionKey) {
        guard key != shelf.selection, !sending else { return }
        invalidate()
        shelf.select(key)
        hint = live ? (selected?.canSend == true ? "文字会在电脑确认后投递。" : "当前会话仅供观察。") : "离线示例 · 不会发送真实指令。"
        publish()
    }

    func attachTests() {
        guard selected != nil, !onAir, selected?.phase != .approval else { return }
        if taskLink != nil { showTask = true; return }
        invalidate()
        do { taskLink = try ProgressLink() }
        catch { hint = "无法创建本机进度目录。"; return }
        let revision = shelf.revision
        showTask = true
        hint = "等待本地自检程序上报，5 分钟内有效。"
        monitor = Task { [weak self] in
            while !Task.isCancelled {
                guard self?.shelf.revision == revision, self?.checkProgress() == true else { return }
                do { try await Task.sleep(for: .milliseconds(100)) } catch { return }
            }
        }
    }

    private func checkProgress() -> Bool {
        guard let taskLink else { return false }
        if taskLink.expired(at: Date()) {
            let finished = taskLink.completed
            stopTask()
            if !finished { hint = "未收到新的自检进度，已恢复会话状态。" }
            publish()
            return false
        }
        if taskLink.poll(), let reading = taskLink.reading {
            showTask = false
            taskReading = reading
            progress = reading.meter
            let message = reading.final ? (reading.successful ? "通过" : "未通过") : "执行中"
            hint = "本地自检\(message) · 通过 \(reading.passed) / \(reading.total) · 仅代表这组测试"
            publish()
        }
        return true
    }

    func stopTask() {
        showTask = false
        monitor?.cancel()
        monitor = nil
        if taskLink != nil { progress = nil }
        taskLink = nil
        taskReading = nil
        publish()
    }

    func next() {
        let rows = shelf.sessions
        guard !rows.isEmpty else { return }
        let index = rows.firstIndex { $0.key == shelf.selection } ?? -1
        select(rows[(index + 1) % rows.count].key)
    }

    private var uptime: TimeInterval { ProcessInfo.processInfo.systemUptime }
    func buttonDown(dragStarted: inout Bool, at pressed: TimeInterval = ProcessInfo.processInfo.systemUptime) {
        // Only SwiftUI ending this drag can rearm it. A timeout, cancellation or
        // session change must not turn further pointer motion into another press.
        guard !dragStarted else { return }
        dragStarted = true
        guard !screenDown, !onAir, draft == nil else { return }
        screenDown = true
        centerTask?.cancel()
        center.down(pressed)
        centerTask = Task { [weak self] in
            // Opening an audio route can block the first tick. Count that time
            // against the same eight-second limit enforced on pointer release.
            for deadline in [pressed + 0.501, pressed + 8] {
                while let now = self?.uptime, now < deadline {
                    do { try await Task.sleep(for: .seconds(deadline - now)) } catch { return }
                }
                guard !Task.isCancelled, let self else { return }
                self.keyTick()
            }
        }
    }

    func dragReset() {
        // A cancelled SwiftUI drag can reset GestureState without onEnded.
        // Normal releases have already cleared screenDown and may be waiting
        // for a second tap or a final transcription.
        if screenDown { cancelCenter() }
    }

    func buttonUp() {
        guard screenDown else { return }
        screenDown = false
        centerTask?.cancel()
        if let effect = center.up(uptime) { apply(effect); return }
        centerTask = Task { [weak self] in
            do { try await Task.sleep(for: .milliseconds(305)) } catch { return }
            self?.keyTick()
        }
    }

    private func keyTick() {
        if let effect = center.tick(uptime) { apply(effect) }
    }

    private func apply(_ effect: CenterKey.Effect) {
        switch effect {
        case .next: next()
        case .quota: query()
        case .begin: startSpeech(.screen)
        case .end: release(.screen)
        case .cancel: cancelCenter(timedOut: true)
        }
    }

    func cancelCenter(timedOut: Bool = false) {
        centerTask?.cancel()
        center = CenterKey()
        screenDown = false
        if listening == .screen {
            cancelSpeech()
            if timedOut { hint = "按住超过 8 秒，录音已取消。" }
        }
    }

    private func receive(_ data: Data) {
        guard let event = events.accept(data, token: shelf.token, armed: isArmed) else { return }
        switch event.action {
        case .next: next()
        case .quota: query()
        case .begin: startSpeech(.device(event.gesture))
        case .end: release(.device(event.gesture))
        case .cancel: if listening == .device(event.gesture) { cancelSpeech(); publish() }
        }
    }

    func setExample(_ phase: AgentPhase) {
        guard !live, let key = shelf.selection else { return }
        invalidate()
        setPhase(phase, key: key)
        if phase == .running { progress = WorkProgress(8, of: 12) }
        hint = phase == .approval ? "演示权限提示 · 只能在电脑处理授权。" : "离线示例 · \(phase.title)"
        publish()
    }

    private func setPhase(_ phase: AgentPhase, key: SessionKey) {
        var rows = shelf.sessions
        if let i = rows.firstIndex(where: { $0.key == key }) {
            rows[i].phase = phase
            rows[i].updatedAt = Date()
        }
        shelf.replace(rows)
    }

    func play(retry: Bool = false) {
        guard !live, let selected else { return }
        if retry {
            guard replay?.retry(for: selected.key, at: Date()) == true else {
                if replay?.stage == .retryPrompt { setExample(.failed) }
                hint = "当前没有可重试的演示请求。"
                return
            }
        } else {
            invalidate()
            replay = DemoRun(for: selected.key, now: Date())
        }
        let revision = shelf.revision
        timeline?.cancel()
        timeline = Task { [weak self] in
            while !Task.isCancelled {
                guard self?.shelf.revision == revision, self?.advance() == true else { return }
                do { try await Task.sleep(for: .milliseconds(200)) } catch { return }
            }
        }
    }

    private func advance() -> Bool {
        guard var run = replay, !live, run.key == shelf.selection else { return false }
        run.update(at: Date())
        replay = run
        progress = WorkProgress(run.completed, of: 12)
        setPhase(run.phase, key: run.key)
        switch run.stage {
        case .running: hint = "离线回放 · 已通过 \(run.completed) / 12 项。"
        case .retryPrompt:
            hint = "第 12 项失败。60 秒内说 “Try it again” 或点重试。"
            say("第十二项测试失败。是否重试？", "One test failed. Retry?")
        case .retrying: hint = "离线回放 · 正在重试第 12 项。"
        case .passed:
            hint = "离线回放 · 12 项全部通过。"
            say("十二项测试全部通过。", "All twelve tests passed.")
        }
        publish()
        return run.phase == .running
    }

    private func stopOverlay() {
        refreshID = UUID()
        inquiry?.cancel()
        overlay?.cancel()
        requesting = false
        showingQuota = false
    }

    func query(announce: Bool = false) {
        guard let session = selected, !onAir, !requesting else { return }
        stopOverlay()
        let revision = shelf.revision
        let request = refreshID
        if session.phase == .approval { hint = "授权提示优先，请先在电脑上处理。"; return }
        if quotaUnlinked(session) {
            hint = "额度未关联，请选择已关联额度的会话。"
            if announce { say(hint, "Please select a session linked to your plan.") }
            return
        }
        quotaIssue = nil
        if let bridge {
            requesting = true
            publish()
            inquiry = Task { [weak self] in
                var q: Quota?
                var issue: String?
                do {
                    q = try await bridge.refreshQuota(for: session)
                    if q?.valid(at: Date()) == nil {
                        issue = "未取得可用窗口。请检查 Codex 当前账户和会话归属。"
                    }
                } catch BridgeError.timeout {
                    issue = "额度查询超时，请检查原客户端的连接。"
                } catch {
                    issue = (error as? BridgeError)?.errorDescription ?? "查询暂不可用。"
                }
                guard let self, !Task.isCancelled, self.refreshID == request, self.shelf.revision == revision else { return }
                self.requesting = false
                self.quotaIssue = issue
                self.shelf.updateQuota(q, for: session.key)
                self.showGauge(announce: announce)
            }
        } else if !live {
            shelf.updateQuota(Examples.sessions(now: Date()).first { $0.key == session.key }?.quota, for: session.key)
            showGauge(announce: announce)
        }
    }

    private func showGauge(announce: Bool) {
        let q = selected?.quota?.valid(at: Date())
        showingQuota = true
        let short = q?.short?.percent ?? "未知"
        let week = q?.weekly?.percent ?? "未知"
        hint = q == nil ? (quotaIssue ?? "额度不可用或已过期。内圈琥珀灯代表未知。") : "外圈 \(short) · 中圈 \(week) · 8 秒后返回"
        if announce {
            let first = q?.short?.english ?? "unknown"
            let second = q?.weekly?.english ?? "unknown"
            let outer = q?.short?.chinese ?? "未知", middle = q?.weekly?.chinese ?? "未知"
            say("外圈剩余\(outer)，中圈剩余\(middle)。", "First window: \(first). Second window: \(second).")
        }
        publish()
        overlay = Task { [weak self] in
            do { try await Task.sleep(for: .seconds(8)) } catch { return }
            self?.restore()
        }
    }

    func restore() {
        stopOverlay()
        hint = live ? (quotaIssue ?? "已恢复会话状态。") : "离线示例 · 显示会话状态。"
        publish()
    }

    func toggleVoice() {
        if ready { disableVoice(); return }
        guard !authorizing else { return }
        authorizing = true
        let id = UUID()
        authorizingID = id
        Task {
            let error = await voice.authorize(for: language)
            guard id == authorizingID else { return }
            ready = error == nil
            authorizing = false
            hint = error ?? "已启用本机识别，按住中心键说话。"
            publish()
        }
    }

    private func disableVoice() {
        authorizingID = UUID()
        authorizing = false
        ready = false
        physicalMic = false
        hint = "语音已关闭。仍可通过文本联调。"
    }

    func startSpeech(_ origin: Origin) {
        guard ready else { hint = "请先启用本机听写，或使用下方文字输入。"; return }
        guard canListen, !onAir else { return }
        stopOverlay()
        listening = origin
        let id = UUID(), revision = shelf.revision
        captureID = id
        hint = "麦克风启动中，请按住，等青色灯亮起再说话。"
        voice.begin(language: language) { [weak self] value in
            guard let self, self.captureID == id, self.listening != nil else { return }
            let stamp = ProcessInfo.processInfo.systemUptime
            guard self.level == nil || stamp - self.lastMeter >= 0.09 else { return }
            if self.level == nil { self.hint = "正在使用 Mac 麦克风 · 松开结束 · 8 秒超时" }
            self.lastMeter = stamp
            self.level = value
            self.publish()
        } result: { [weak self] result in
            guard let self, self.captureID == id, self.shelf.revision == revision else { return }
            self.captureID = nil
            self.listening = nil
            self.level = nil
            self.transcribing = false
            self.events.cancelPress()
            switch result {
            case .recognized(let message):
                let isNext = Intent(message) == .next
                let original = self.shelf.selection
                self.text = message
                self.process()
                if isNext, self.selected?.phase != .approval {
                    self.hint = original == self.shelf.selection ? "没有其他会话可切换。" : "语音已切换会话。"
                }
            case .problem(let problem): self.hint = problem
            }
            self.publish()
        }
    }

    func release(_ origin: Origin) {
        guard listening == origin else { return }
        guard level != nil else {
            cancelSpeech()
            hint = "麦克风尚未就绪。请重新按住，等青色灯亮起再说话。"
            return
        }
        listening = nil
        level = nil
        transcribing = true
        hint = "正在本机识别…"
        publish()
        voice.end()
    }

    func cancelSpeech() {
        if onAir { hint = "已取消语音输入。" }
        captureID = nil
        listening = nil
        transcribing = false
        level = nil
        events.cancelPress()
        voice.cancel()
        publish()
    }

    private func say(_ zh: String, _ en: String) {
        if speakBack && ready && !onAir {
            voice.speak(language == .english ? en : zh, language: language)
        }
    }

    func process() {
        guard !onAir, !sending, draft == nil else { return }
        let input = text
        let intent = Intent(input)
        text = ""
        if intent == .next { next(); return }
        guard let s = selected else { hint = "请选择目标会话。"; return }
        switch intent {
        case .quota: query(announce: true)
        case .status:
            let en = ["unknown","idle","running","waiting for your answer","needs approval on your Mac",
                      "waiting for a service","turn complete","failed","stopped"][Int(s.phase.rawValue)]
            hint = "\(s.provider.title) · \(s.phase.title)"
            say(hint, "\(s.provider.title) is \(en).")
        case .tests where !live: play()
        case .retry where !live: play(retry: true)
        case .unsupported:
            hint = "请用明确的文字。权限、命令和确认请在原窗口处理。"
        case .retry: hint = "请回到原会话确认要重试的具体操作。"
        default:
            guard live else { hint = "离线模式下可输入 Run the tests、Quota、Status 或 Next session。"; return }
            guard let review = Draft(input, shelf: shelf, now: Date()) else {
                text = input
                hint = "此会话不能直接投递。可复制文字，在原窗口处理。"
                openWindow?()
                return
            }
            draft = review
            publish()
            openWindow?()
        }
    }

    private func cancelDelivery() {
        guard let delivery else { return }
        delivery.cancel()
        self.delivery = nil
        sending = false
    }

    func confirm(_ reviewed: Draft) {
        guard !monitorOnly, draft?.id == reviewed.id, !sending, let bridge,
              let target = reviewed.target(in: shelf, now: Date()) else {
            draft = nil
            hint = "会话或草稿已失效。"
            return
        }
        draft = nil
        sending = true
        publish()
        let revision = shelf.revision
        delivery = Task { [weak self] in
            guard !Task.isCancelled else { return }
            var message = "已交给本机 Codex 队列，执行结果请查看原会话。"
            do { try await bridge.send(reviewed.text, to: target) }
            catch { message = (error as? BridgeError)?.errorDescription ?? "投递未确认，请查看原会话。" }
            // A transport may finish after cancellation. Never retry or clear a newer send.
            guard !Task.isCancelled, let self, self.bridge === bridge else { return }
            self.delivery = nil
            self.sending = false
            if self.shelf.revision == revision { self.hint = message }
            self.publish()
        }
    }
}
