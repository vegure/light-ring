import AgentProviders
import Combine
import CryptoKit
import Foundation
import RingCore
import RingEngine
import Testing
@testable import Companion

private actor LocalSessions: SessionSource {
    private let delivery: DeliveryGate?
    init(delivery: DeliveryGate? = nil) { self.delivery = delivery }

    var commands: [String] = []
    var queries: [Provider] = []
    var resets = 0
    var timeout = false
    func forceTimeout() { timeout = true }
    func sessions() -> [AgentSession] {
        var rows = Examples.sessions(now: Date())
        for i in rows.indices {
            rows[i].phase = .idle
            rows[i].canSend = true
            rows[i].quota = nil
        }
        return rows
    }
    func updates() -> AsyncStream<SessionUpdate> {
        let rows = sessions()
        return AsyncStream { $0.yield(.snapshot(rows, ["Test"])) }
    }
    func resetFeed() { resets += 1 }
    func refreshQuota(for session: AgentSession) async throws -> Quota? {
        queries.append(session.provider)
        if timeout { throw BridgeError.timeout }
        try await Task.sleep(for: .milliseconds(30))
        return Quota(short: QuotaWindow(remaining: 23))
    }
    func send(_ text: String, to session: AgentSession) async throws {
        try await delivery?.wait()
        commands.append(session.id + " " + text)
    }
    nonisolated func revokePulse() {}
    func shutdown() {}
}

@MainActor private final class Microphone: SpeechIO {
    var handler: ((MacVoice.Outcome) -> Void)?
    var firstLevel: Int? = 45
    var meterCallback: ((Int) -> Void)?
    var ends = 0
    var permission: String?
    var replies: [String] = []
    func authorize(for language: SpeechLanguage) async -> String? { permission }
    func speak(_ text: String, language: SpeechLanguage) { replies.append(text) }
    func begin(language: SpeechLanguage, meter: @escaping (Int) -> Void, result: @escaping (MacVoice.Outcome) -> Void) {
        handler = result
        meterCallback = meter
        if let firstLevel { meter(firstLevel) }
    }
    func end() { ends += 1 }
    func cancel() { handler = nil; meterCallback = nil }
}

@MainActor
private func waitUntil(_ condition: () -> Bool) async throws {
    for _ in 0..<150 {
        if condition() { return }
        try await Task.sleep(for: .milliseconds(10))
    }
    throw BridgeError.timeout
}

@MainActor private final class DeliveryGate {
    var started = 0, released = 0, cancelled = 0

    func wait() async throws {
        started += 1
        let attempt = started
        // Model a late preflight callback. This independent wait is bounded
        // even when the caller cancels or a test fails before releasing it.
        try await Task { try await waitUntil { self.released >= attempt } }.value
        if Task.isCancelled {
            cancelled += 1
            throw CancellationError()
        }
    }
}

@MainActor
private func event(_ m: Console, _ code: UInt8, _ seq: UInt16, _ gesture: UInt16 = 0) {
    var b = [UInt8](repeating: 0, count: 20)
    precondition(lr_agent_event(&b, code, m.shelf.token, seq, gesture))
    m.bluetooth.packet?(Data(b))
}

@Suite("Companion offline integration", .serialized) @MainActor
struct ConsoleTests {
    @Test func appOwnerPublishesOnlyRecordingTransitions() async throws {
        let mic = Microphone()
        let model = Console(automate: false, speech: mic) { fatalError("Unexpected provider") }
        defer { model.stop() }
        let owner = AppOwner(model: model)
        var changes = 0
        let subscription = owner.objectWillChange.sink { changes += 1 }
        defer { subscription.cancel() }

        #expect(owner.model === model)
        model.setExample(.idle)
        model.setExample(.running)
        model.toggleVoice()
        try await waitUntil { model.ready }
        #expect(!owner.listening && mic.handler == nil && changes == 0)

        model.startSpeech(.screen) // Microphone also delivers a meter update.
        #expect(owner.listening && model.level == 45 && changes == 1)
        model.release(.screen)
        #expect(!owner.listening && model.transcribing && mic.ends == 1 && changes == 2)
        mic.handler?(.problem("No speech"))
        #expect(!model.onAir && changes == 2)

        model.startSpeech(.screen)
        #expect(owner.listening && changes == 3)
        model.cancelCenter()
        #expect(!owner.listening && mic.handler == nil && changes == 4)
        #expect(model.hint == "已取消语音输入。")
    }

    @Test func cancelledDragRequiresANewPressBeforeRecordingOrSwitching() async throws {
        let mic = Microphone()
        let model = Console(automate: false, speech: mic) { fatalError("Unexpected provider") }
        defer { model.stop() }
        model.toggleVoice()
        try await waitUntil { model.ready }

        var drag = false
        // Simulate a delayed first tick. Only 0.8 s of this press remains.
        model.buttonDown(dragStarted: &drag, at: ProcessInfo.processInfo.systemUptime - 7.2)
        try await waitUntil { model.listening == .screen }
        let late = mic.handler
        try await waitUntil { !model.onAir }
        model.buttonDown(dragStarted: &drag) // Pointer moved without releasing.
        try await Task.sleep(for: .milliseconds(600))
        late?(.recognized("Status"))
        #expect(!model.onAir && mic.handler == nil && mic.replies.isEmpty)
        #expect(model.hint.contains("8 秒") && model.hint.contains("已取消"))
        model.buttonUp()

        drag = false // New SwiftUI gesture.
        model.buttonDown(dragStarted: &drag)
        try await waitUntil { model.listening == .screen }
        model.next()
        let chosen = try #require(model.selected?.key)
        model.buttonDown(dragStarted: &drag)
        model.buttonUp()
        try await Task.sleep(for: .milliseconds(400))
        #expect(model.selected?.key == chosen && !model.onAir)
        #expect(mic.ends == 0 && mic.handler == nil)
    }

    @Test func dragResetCancelsOnlyAnUnreleasedPress() async throws {
        let mic = Microphone()
        let model = Console(automate: false, speech: mic) { fatalError("Unexpected provider") }
        defer { model.stop() }
        model.toggleVoice()
        try await waitUntil { model.ready }

        var drag = false
        model.buttonDown(dragStarted: &drag, at: ProcessInfo.processInfo.systemUptime - 0.6)
        try await waitUntil { model.receivingAudio }
        model.dragReset() // System cancelled the gesture, no onEnded.
        #expect(!model.onAir && mic.handler == nil && mic.ends == 0)
        let selected = model.selected?.key
        drag = false
        model.buttonDown(dragStarted: &drag)
        model.buttonUp()
        model.dragReset()
        try await waitUntil { model.selected?.key != selected }
        for _ in 0..<2 {
            drag = false
            model.buttonDown(dragStarted: &drag)
            model.buttonUp()
            model.dragReset()
        }
        #expect(model.showingQuota)

        drag = false
        model.buttonDown(dragStarted: &drag, at: ProcessInfo.processInfo.systemUptime - 0.6)
        try await waitUntil { model.receivingAudio }
        model.buttonUp()
        model.dragReset()
        #expect(model.transcribing && !model.receivingAudio && mic.ends == 1)
        mic.handler?(.recognized("Status"))
        #expect(!model.onAir && mic.replies.count == 1)
    }

    @Test func cancellingLocalTranscriptionClearsTheBusyPrompt() async throws {
        let mic = Microphone()
        let model = Console(automate: false, speech: mic) { fatalError("Unexpected provider") }
        defer { model.stop() }
        model.toggleVoice()
        try await waitUntil { model.ready }
        model.startSpeech(.screen)
        let late = mic.handler
        model.release(.screen)
        #expect(model.transcribing)
        model.cancelSpeech()
        late?(.recognized("Next session"))
        #expect(!model.onAir && model.hint == "已取消语音输入。")
        #expect(model.selected?.key == model.shelf.sessions.first?.key)
    }

    @Test func delayedAudioRouteDoesNotSignalReadyOrReuseAnEarlierCapture() async throws {
        let mic = Microphone()
        mic.firstLevel = nil
        let model = Console(automate: false, speech: mic)
        defer { model.stop() }
        model.toggleVoice()
        try await waitUntil { model.ready }
        model.startSpeech(.screen)
        let oldMeter = try #require(mic.meterCallback)
        let oldResult = try #require(mic.handler)
        #expect(model.level == nil && !model.receivingAudio && model.hint.contains("启动中"))
        #expect(model.frame.packet[3] & 2 == 0)
        model.release(.screen)
        #expect(!model.onAir && model.hint.contains("尚未就绪") && mic.ends == 0)
        model.startSpeech(.screen)
        oldMeter(30)
        oldResult(.recognized("Next session"))
        #expect(model.level == nil && model.selected?.key == model.shelf.sessions.first?.key)
        mic.meterCallback?(0)
        #expect(model.level == 0 && model.receivingAudio && model.frame.packet[3] & 2 != 0)
        model.release(.screen)
        mic.handler?(.recognized("Next session."))
        #expect(model.selected?.key == model.shelf.sessions[1].key && model.hint.contains("语音已切换"))
        #expect(!model.onAir && mic.ends == 1)
    }

    @Test func shortSpeechHintsOnlyUseLocalCommands() {
        for language in SpeechLanguage.allCases {
            let request = language.localRequest()
            #expect(request.requiresOnDeviceRecognition)
            #expect(!request.shouldReportPartialResults)
            #expect(request.contextualStrings == language.commandPhrases)
            #expect(request.taskHint == .dictation)
            let intents = language.commandPhrases.map(Intent.init)
            #expect(intents.contains(.next) && intents.contains(.quota) && intents.contains(.status))
            #expect(intents.allSatisfy { [.status, .quota, .next].contains($0) })
        }
    }

    @Test func spokenMandarinSwitchIsExactAndVoiceOnly() {
        for raw in ["下 一 个 会 话。", "下 1 个会话", "下１个会话", "下个会话", "下一个对话",
                    "下个对话", "切换　会话", "下\u{00a0}1个对话！"] {
            #expect(Intent(SpeechLanguage.chinese.spokenText(raw)) == .next)
            #expect(SpeechLanguage.english.spokenText(raw) == raw)
            #expect(Intent(raw) == .draft(raw))
        }
        for raw in ["下一个绘画", "下一个回话", "下一个会画", "下一个", "下1个会议", "下11个会话",
                    "不要切换会话", "请解释下一个会话", "下一个会话的名字", "  请保留 空格和１。 ",
                    "下1个\n会话", "/下一个对话", "下一个对话？", "Next session", "查询额度"] {
            #expect(SpeechLanguage.chinese.spokenText(raw) == raw)
        }
    }

    @Test func silentSpeechCheckNeverPromotesAlternativesOrLogsText() {
        func outcome(_ top: String, _ others: [String] = []) -> String {
            SpeechCheck.outcome(best: top, alternatives: others, language: .chinese, expected: .next)
        }
        #expect(outcome("下 １ 个会话。") == "PASS")
        #expect(outcome("下一个绘画", ["下一个会话"]) == "FAIL · intent mismatch · homophone · matching alternative=true")
        #expect(outcome("下2个会话") == "FAIL · intent mismatch · number · matching alternative=false")
        #expect(outcome("private text", ["another draft"]) == "FAIL · intent mismatch · other · matching alternative=false")
    }

    @Test func appOwnerReleasesConsoleAndSubscription() {
        weak var observedOwner: AppOwner?
        weak var observedModel: Console?
        do {
            let owner = AppOwner(model: Console(automate: false, speech: Microphone()))
            observedOwner = owner
            observedModel = owner.model
        }
        #expect(observedOwner == nil)
        #expect(observedModel == nil)
    }

    @Test func suspendedDeliveryCannotClearANewerConfirmation() async throws {
        let gate = DeliveryGate()
        let bridge = LocalSessions(delivery: gate)
        let model = Console(automate: false, speech: Microphone()) { bridge }
        defer { model.stop() }
        model.connect()
        try await waitUntil { !model.shelf.sessions.isEmpty }
        model.next()
        model.text = "Review before sleep"
        model.process()
        model.confirm(try #require(model.draft))
        try await waitUntil { gate.started == 1 }
        model.suspend()
        try #require(!model.sending && model.selected == nil)

        model.accept(await bridge.sessions(), notes: [])
        model.next()
        let target = try #require(model.selected)
        model.text = "Review after wake"
        model.process()
        model.confirm(try #require(model.draft))
        try await waitUntil { gate.started == 2 }
        model.screenSleeping()
        let hint = model.hint
        gate.released = 1
        try await waitUntil { gate.cancelled == 1 }
        #expect(model.sending && model.hint == hint)
        gate.released = 2
        try await waitUntil { !model.sending }
        let sent = await bridge.commands
        #expect(sent == [target.id + " Review after wake"])
    }

    @Test(arguments: [false, true])
    func closingBridgeCancelsPendingDelivery(stop: Bool) async throws {
        let gate = DeliveryGate()
        let bridge = LocalSessions(delivery: gate)
        let model = Console(automate: false, speech: Microphone()) { bridge }
        defer { model.stop() }
        model.connect()
        try await waitUntil { !model.shelf.sessions.isEmpty }
        model.next()
        model.text = "Review pending change"
        model.process()
        model.confirm(try #require(model.draft))
        try await waitUntil { gate.started == 1 }
        if stop { model.stop() } else { model.disconnect() }
        #expect(!model.sending && model.draft == nil)
        let hint = model.hint
        gate.released = 1
        try await waitUntil { gate.cancelled == 1 }
        #expect(model.hint == hint)
        #expect(await bridge.commands.isEmpty)
    }

    @Test func suspendCancelsStaleResetButScreenSleepKeepsExpiry() async throws {
        let awake = LocalSessions(), sleeping = LocalSessions()
        let dark = Console(automate: false, speech: Microphone()) { awake }
        let suspended = Console(automate: false, speech: Microphone()) { sleeping }
        defer { dark.stop(); suspended.stop() }
        for model in [suspended, dark] {
            model.connect(monitor: true)
            try await waitUntil { !model.shelf.sessions.isEmpty }
            model.next()
            try #require(model.selected != nil)
        }
        let selected = dark.shelf.selection
        dark.screenSleeping()
        suspended.suspend()
        let revision = suspended.shelf.revision
        #expect(dark.shelf.selection == selected)
        #expect(suspended.selected == nil && suspended.shelf.sessions.isEmpty)

        // These sources send no heartbeats. Only the dark display still has
        // live state to expire at the real twelve-second deadline.
        try await Task.sleep(for: .seconds(12))
        // The test and both deadlines can resume together. Wait for the
        // control's actor callback before sampling either counter.
        for _ in 0..<200 {
            if await awake.resets > 0 { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        let screenResets = await awake.resets
        let suspendResets = await sleeping.resets
        #expect(screenResets == 1)
        #expect(suspendResets == 0)
        #expect(suspended.shelf.revision == revision)
        #expect(dark.selected == nil && dark.shelf.sessions.isEmpty)
        let restored = await awake.sessions()
        for model in [dark, suspended] {
            model.accept(restored, notes: [])
            #expect(!model.shelf.sessions.isEmpty && model.selected == nil)
        }
    }

    @Test func pinnedSocketForcesObservationEvenAfterAReconnect() async throws {
        let bridge = LocalSessions()
        let m = Console(automate: false, speech: Microphone(), pinnedSocket: URL(fileURLWithPath: "/example.sock")) { bridge }
        defer { m.stop() }
        for _ in 0..<2 {
            m.connect()
            try await waitUntil { !m.shelf.sessions.isEmpty }
            #expect(m.live && m.monitorOnly && m.shelf.sessions.allSatisfy { !$0.canSend })
            m.disconnect()
        }
        #expect(await bridge.commands.isEmpty)
    }

    @Test func observerSwitchesCodexSessionsAndQueriesOnlyOnDemandWithoutSending() async throws {
        let bridge = LocalSessions()
        let m = Console(automate: false, speech: Microphone()) { bridge }
        defer { m.stop() }
        m.connect(monitor: true)
        try await waitUntil { m.shelf.sessions.count >= 2 }
        var rows = m.shelf.sessions
        for i in rows.indices {
            rows[i].canSend = true
            rows[i].source = .shared
        }
        m.accept(rows, notes: [])
        let first = try #require(rows.first)
        let second = try #require(rows.dropFirst().first)
        #expect(m.monitorOnly && m.live && m.shelf.sessions.allSatisfy { !$0.canSend })
        m.select(first.key)
        #expect(await bridge.queries.isEmpty)
        m.query()
        try await waitUntil { m.showingQuota }
        #expect(m.frame.packet[14] == 23 && m.frame.packet[15] == 255)
        let old = m.shelf.token
        m.select(second.key)
        #expect(m.shelf.token != old && !m.showingQuota && m.selected?.quota == nil)
        #expect(m.frame.packet[1] == 1 && m.frame.packet[3] == 0)
        #expect(await bridge.queries == [.codex])
        event(m, 2, 1)
        try await waitUntil { m.showingQuota }
        #expect(await bridge.queries == [.codex, .codex])
        m.restore()
        m.text = "Review the changes"
        m.process()
        #expect(m.draft == nil && !m.sending)
        #expect(await bridge.commands.isEmpty)
        m.disconnect()
        #expect(!m.monitorOnly && !m.live)
    }

    @Test func unlinkedQuotaKeepsCurrentTaskAndNeverBorrowsAnotherSession() async throws {
        let mic = Microphone(), bridge = LocalSessions()
        let m = Console(automate: false, speech: mic) { bridge }
        defer { m.stop() }
        m.connect(monitor: true)
        try await waitUntil { m.shelf.sessions.count >= 2 }
        var rows = m.shelf.sessions
        rows[1].source = .index
        rows[1].binding = UUID()
        rows[1].quota = Quota(short: QuotaWindow(remaining: 75))
        m.toggleVoice()
        try await waitUntil { m.ready }
        for source in [PhaseSource.index, .hook] {
            rows[0].source = source
            rows[0].binding = nil
            rows[0].phase = .running
            m.accept(rows, notes: [])
            m.select(rows[0].key)
            let token = m.shelf.token
            #expect(m.quotaUnlinked(rows[0]))
            m.query()
            #expect(m.hint.contains("额度未关联") && !m.requesting)
            m.startSpeech(.screen)
            m.release(.screen)
            mic.handler?(.recognized("Quota"))
            #expect(m.selected?.key == rows[0].key && m.shelf.token == token)
            #expect(!m.requesting && !m.showingQuota && m.selected?.quota == nil)
            #expect(m.frame.packet[2] == AgentPhase.running.rawValue && m.frame.packet[3] == 0)
        }
        #expect(mic.replies.count == 2)
        rows[0].phase = .approval
        m.accept(rows, notes: [])
        m.query()
        #expect(m.hint.contains("授权") && m.frame.packet[2] == AgentPhase.approval.rawValue)
        #expect(await bridge.queries.isEmpty)
    }

    @Test func linkedIndexAndHookCanStillQueryQuota() async throws {
        let bridge = LocalSessions()
        let m = Console(automate: false, speech: Microphone()) { bridge }
        defer { m.stop() }
        m.connect(monitor: true)
        try await waitUntil { !m.shelf.sessions.isEmpty }
        var row = try #require(m.shelf.sessions.first)
        row.binding = UUID()
        for source in [PhaseSource.index, .hook] {
            row.source = source
            m.accept([row], notes: [])
            m.select(row.key)
            #expect(!m.quotaUnlinked(row))
            m.query()
            try await waitUntil { m.showingQuota }
            #expect(m.frame.packet[14] == 23)
            m.restore()
        }
        #expect(await bridge.queries == [.codex, .codex])
    }

    @Test func quotaRendererChecksBothMarkersIncludingMissingShortWindow() {
        for a in [nil, 0, 1, 50, 99, 100] as [Int?] {
            for b in [nil, 0, 1, 50, 99, 100] as [Int?] {
                let q = Quota(short: a.map { QuotaWindow(remaining: $0) },
                              weekly: b.map { QuotaWindow(remaining: $0) })
                let row = AgentSession(id: "sample", provider: .codex, label: "sample", phase: .idle, quota: q)
                let state = RingSnapshot(session: row, token: 1, quota: true)
                #expect(LiveCheck.validPixels(state, quota: q, cap: 30))
                #expect(!LiveCheck.validPixels(state, quota: q, cap: 0))
            }
        }
    }

    @Test func visibleTimeoutSurvivesReplacementUntilManualSelection() async throws {
        let bridge = LocalSessions()
        await bridge.forceTimeout()
        let m = Console(automate: false, speech: Microphone()) { bridge }
        defer { m.stop() }
        m.connect()
        try await waitUntil { !m.shelf.sessions.isEmpty }
        m.next()
        var row = try #require(m.selected)
        m.query()
        try await waitUntil { m.showingQuota }
        #expect(m.frame.packet[14] == 255 && m.frame.packet[15] == 255)
        row.binding = UUID()
        m.accept([row], notes: [])
        m.accept([row], notes: [])
        #expect(m.hint.contains("超时"))
        #expect(!m.showingQuota && m.selected == nil)
        m.select(row.key)
        #expect(!m.hint.contains("超时") && m.quotaIssue == nil)
    }

    @Test func liveChecksAcceptOnlyCodexModesAndRequireExplicitSocketPaths() {
        let modes = LiveCheck.Mode.allCases.map(\.rawValue).sorted()
        #expect(modes == ["codex", "hooks", "idle", "shared", "turns"])
        #expect(LiveCheck.Request([]) == nil)
        #expect(LiveCheck.Request(["unknown", "/example.sock"]) == nil)
        for name in ["codex", "hooks"] {
            #expect(LiveCheck.Request([name])?.mode.rawValue == name)
            #expect(LiveCheck.Request([name, "/extra"]) == nil)
        }
        for name in ["shared", "turns", "idle"] {
            #expect(LiveCheck.Request([name]) == nil)
            #expect(LiveCheck.Request([name, "relative.sock"]) == nil)
            #expect(LiveCheck.Request([name, "/example.sock"])?.socket?.path == "/example.sock")
        }
    }

    @Test func onlyMatchingCodexReceiptsExposeAQuotedHookCommand() throws {
        let fm = FileManager.default
        let root = fm.temporaryDirectory.resolvingSymlinksInPath().appendingPathComponent(UUID().uuidString)
        let resources = root.appendingPathComponent("Contents/Resources")
        let reference = resources.appendingPathComponent("Codex/bridge.py")
        let base = root.appendingPathComponent("Example's apps/Integration-v1")
        let receipt = base.appendingPathComponent("install.json")
        try fm.createDirectory(at: reference.deletingLastPathComponent(), withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: root) }
        let helper = Data("# fixture\n".utf8)
        let digest = SHA256.hash(data: helper).map { String(format: "%02x", $0) }.joined()
        try helper.write(to: reference)
        func command() -> String? { LocalSetup.command(base: base, resources: resources) }
        for path in ["Codex/bridge.py", "ClaudeMod/bridge.py", "unknown/bridge.py"] {
            let file = base.appendingPathComponent(path)
            try fm.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
            try helper.write(to: file)
            #expect(command() == nil)
            func receiptData(_ schema: Int, targets: [String] = ["codex"], files: [String: String]) throws -> Data {
                let entries = Dictionary(uniqueKeysWithValues: targets.map { ($0, [String: String]()) })
                let fields: [String: Any] = ["schema": schema, "targets": entries, "bridge": path, "files": files]
                return try JSONSerialization.data(withJSONObject: fields)
            }
            try receiptData(1, files: [path: digest]).write(to: receipt)
            #expect(command() == nil)
            try receiptData(2, targets: ["codex", "other"], files: [path: digest]).write(to: receipt)
            #expect(command() == nil)
            try receiptData(2, files: [path: digest, "other": digest]).write(to: receipt)
            #expect(command() == nil)
            try receiptData(2, files: [path: "old"]).write(to: receipt)
            #expect(command() == nil)
            try receiptData(2, files: [path: digest]).write(to: receipt)
            let quoted = file.path.replacingOccurrences(of: "'", with: "'\\''")
            let expected = path.hasPrefix("unknown/") ? nil : "/usr/bin/python3 -I '\(quoted)' config codex"
            #expect(command() == expected)
            try Data("# older helper\n".utf8).write(to: file)
            #expect(command() == nil)
            try fm.removeItem(at: receipt)
        }
        #expect(LocalSetup.command(base: URL(fileURLWithPath: "/Example\nApps/"), resources: resources) == nil)
        #expect(LocalSetup.command(base: URL(string: "https://example.org/")!, resources: resources) == nil)
    }

    @Test func hundredInterleavedButtonTurns() async throws {
        let mic = Microphone(), bridge = LocalSessions()
        let m = Console(automate: false, speech: mic) { bridge }
        defer { m.stop() }
        m.connect()
        try await waitUntil { !m.shelf.sessions.isEmpty }
        m.next()
        m.toggleVoice()
        try await waitUntil { m.ready }
        m.physicalMic = true
        var expected: [String] = []
        for i: UInt16 in 1...100 {
            let row = try #require(m.selected)
            let answer = "Review change \(i)"
            event(m, 3, i*3, i)
            let callback = try #require(mic.handler)
            if i.isMultiple(of: 5) {
                event(m, 5, i*3+1, i)
            } else {
                event(m, 4, i*3+1, i)
                if i.isMultiple(of: 3) { m.next() }
            }
            callback(.recognized(answer))
            if i.isMultiple(of: 5) || i.isMultiple(of: 3) {
                #expect(m.draft == nil)
            } else {
                let reviewed = try #require(m.draft)
                #expect(reviewed.key == row.key)
                expected.append(row.id + " " + answer)
                m.confirm(reviewed)
                try await waitUntil { !m.sending }
            }
            callback(.recognized("Unexpected repeated callback"))
            #expect(m.draft == nil)
            m.next()
        }
        let sent = await bridge.commands
        #expect(sent.count == 53)
        #expect(sent == expected)
    }

    @Test func simulatedRingRunsWithoutAnyProvider() async throws {
        let mic = Microphone()
        let m = Console(automate: false, speech: mic) { fatalError("Demo accessed a provider") }
        defer { m.stop() }
        #expect(!m.live && !m.ready)
        #expect(m.frame.packet[3] & 8 != 0)
        let old = m.shelf.token
        event(m, 1, 1)
        #expect(m.shelf.token != old)
        event(m, 2, 2)
        #expect(m.showingQuota)
        #expect(m.frame.packet[14] != 255)
        m.restore()
        m.text = "Run the tests"
        m.process()
        try await waitUntil { m.replay?.stage == .running }
        m.next()
        #expect(m.replay == nil && m.progress == nil)
        m.setExample(.approval)
        m.query()
        #expect(!m.showingQuota)
        #expect(m.frame.packet[2] == 4 && m.frame.packet[3] & 7 == 0)
    }

    @Test func deviceButtonThroughVoiceAndQueueNeedsReview() async throws {
        let mic = Microphone(), bridge = LocalSessions()
        let m = Console(automate: false, speech: mic) { bridge }
        defer { m.stop() }
        m.connect()
        try await waitUntil { !m.shelf.sessions.isEmpty }
        #expect(m.selected == nil)
        m.next()
        let chosen = try #require(m.selected)
        m.toggleVoice()
        try await waitUntil { m.ready }
        event(m, 3, 1, 8)
        #expect(!m.onAir)   // microphone permission alone does not arm the ring
        m.physicalMic = true
        event(m, 3, 2, 9)
        #expect(m.level == 45 && m.frame.packet[3] & 6 == 6)
        m.cancelCenter() // Closing the Mac window releases only the screen key.
        #expect(m.listening == .device(9) && mic.handler != nil)
        event(m, 4, 3, 99)
        #expect(m.listening != nil && mic.ends == 0)
        event(m, 4, 4, 9)
        #expect(m.transcribing && mic.ends == 1)
        mic.handler?(.recognized("Summarize the build"))
        let review = try #require(m.draft)
        let pending = await bridge.commands
        #expect(pending.isEmpty)
        m.confirm(review)
        try await waitUntil { !m.sending }
        m.confirm(review)
        let sent = await bridge.commands
        #expect(sent == [chosen.id + " Summarize the build"])
    }

    @Test func lateSpeechAndQuotaNeverCrossSessions() async throws {
        let mic = Microphone(), bridge = LocalSessions()
        let m = Console(automate: false, speech: mic) { bridge }
        defer { m.stop() }
        m.connect()
        try await waitUntil { !m.shelf.sessions.isEmpty }
        m.next()
        m.toggleVoice()
        try await waitUntil { m.ready }
        m.startSpeech(.screen)
        m.release(.screen)
        let late = mic.handler
        m.next()
        late?(.recognized("Send something"))
        #expect(m.draft == nil && !m.onAir)
        m.query()
        #expect(m.requesting)
        m.next()
        try await Task.sleep(for: .milliseconds(100))
        #expect(!m.showingQuota && m.selected?.quota == nil)
        m.startSpeech(.screen)
        m.release(.screen)
        mic.handler?(.recognized("How much of my plan is left?"))
        try await waitUntil { m.showingQuota }
        #expect(m.frame.packet[14] == 23 && m.frame.packet[15] == 255)
        #expect(mic.replies.last?.contains("23") == true)
        let sent = await bridge.commands
        #expect(sent.isEmpty)
        m.physicalMic = true
        event(m, 3, 7, 42)
        let old = mic.handler
        m.bluetooth.linkChanged?(false)
        old?(.recognized("Do not send"))
        #expect(!m.physicalMic && !m.onAir && m.draft == nil)
    }

    @Test func stopsAtApprovalsAndLossOfIdentity() async throws {
        let mic = Microphone(), bridge = LocalSessions()
        let m = Console(automate: false, speech: mic) { bridge }
        defer { m.stop() }
        m.connect()
        try await waitUntil { !m.shelf.sessions.isEmpty }
        m.next()
        m.toggleVoice()
        try await waitUntil { m.ready }
        m.startSpeech(.screen)
        let late = mic.handler
        var row = try #require(m.selected)
        row.phase = .approval
        m.accept([row], notes: [])
        late?(.recognized("Yes"))
        #expect(!m.onAir && !m.canListen && m.draft == nil)
        row.phase = .idle
        m.accept([row], notes: [])
        m.text = "Send to original session"
        m.process()
        let old = try #require(m.draft)
        row.binding = UUID()
        m.accept([row], notes: [])
        #expect(m.selected == nil && m.draft == nil)
        m.confirm(old)
        let sent = await bridge.commands
        #expect(sent.isEmpty)
    }
}
