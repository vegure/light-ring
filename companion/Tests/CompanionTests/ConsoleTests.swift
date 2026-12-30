import AgentProviders
import Foundation
import RingCore
import RingEngine
import Testing
@testable import Companion

private actor LocalSessions: SessionSource {
    var commands: [String] = []
    var queries: [Provider] = []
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
    func resetFeed() {}
    func refreshQuota(for session: AgentSession) async throws -> Quota? {
        queries.append(session.provider)
        if timeout { throw BridgeError.timeout }
        try await Task.sleep(for: .milliseconds(30))
        return Quota(short: QuotaWindow(remaining: 23))
    }
    func send(_ text: String, to session: AgentSession) { commands.append(session.id + " " + text) }
    nonisolated func revokePulse() {}
    func shutdown() {}
}

@MainActor private final class Microphone: SpeechIO {
    var handler: ((MacVoice.Outcome) -> Void)?
    var ends = 0
    var permission: String?
    var replies: [String] = []
    func authorize(for language: SpeechLanguage) async -> String? { permission }
    func speak(_ text: String, language: SpeechLanguage) { replies.append(text) }
    func begin(language: SpeechLanguage, meter: @escaping (Int) -> Void, result: @escaping (MacVoice.Outcome) -> Void) {
        handler = result
        meter(45)
    }
    func end() { ends += 1 }
    func cancel() { handler = nil }
}

@MainActor
private func waitUntil(_ condition: () -> Bool) async throws {
    for _ in 0..<150 {
        if condition() { return }
        try await Task.sleep(for: .milliseconds(10))
    }
    throw BridgeError.timeout
}

@MainActor
private func event(_ m: Console, _ code: UInt8, _ seq: UInt16, _ gesture: UInt16 = 0) {
    var b = [UInt8](repeating: 0, count: 20)
    precondition(lr_agent_event(&b, code, m.shelf.token, seq, gesture))
    m.bluetooth.packet?(Data(b))
}

@Suite("Companion offline integration", .serialized) @MainActor
struct ConsoleTests {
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

    @Test func observerWalksAgentsWithoutSendingOrQueryingClaude() async throws {
        let bridge = LocalSessions()
        let m = Console(automate: false, speech: Microphone()) { bridge }
        defer { m.stop() }
        m.connect(monitor: true)
        try await waitUntil { m.shelf.sessions.count >= 2 }
        var rows = m.shelf.sessions
        for i in rows.indices {
            rows[i].canSend = true
            rows[i].quota = Quota(weekly: QuotaWindow(remaining: 10))
            rows[i].source = rows[i].provider == .codex ? .shared : .mod
        }
        m.accept(rows, notes: [])
        let c = try #require(rows.first { $0.provider == .codex })
        let a = try #require(rows.first { $0.provider == .claude })
        #expect(m.monitorOnly && m.live && m.shelf.sessions.allSatisfy { !$0.canSend })
        m.select(c.key)
        m.query()
        try await waitUntil { m.showingQuota }
        #expect(m.frame.packet[14] == 23 && m.frame.packet[15] == 255)
        let old = m.shelf.token
        m.select(a.key)
        #expect(m.shelf.token != old && !m.showingQuota && m.selected?.quota == nil)
        m.query()
        event(m, 2, 1)
        #expect(!m.requesting && !m.showingQuota && m.frame.packet[3] == 0)
        #expect(m.frame.packet[14] == 255 && m.frame.packet[15] == 255)
        #expect(await bridge.queries == [.codex])
        #expect(await bridge.commands.isEmpty)
        m.disconnect()
        #expect(!m.monitorOnly && !m.live)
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

    @Test func optInCommandsUseOnlyQuotedLocalPaths() throws {
        let path = URL(fileURLWithPath: "/Example's apps/Light Ring.app/ClaudeMod")
        let quoted = "'/Example'\\''s apps/Light Ring.app/ClaudeMod"
        #expect(LocalSetup.claude.command(path) == "claude --plugin-dir " + quoted + "'")
        #expect(LocalSetup.codex.command(path) == "/usr/bin/python3 -I " + quoted + "/bridge.py' config codex")
        let status = try #require(LocalSetup.status.command(path))
        #expect(status == "claude --settings \"$(/usr/bin/python3 -I " + quoted + "/bridge.py' config claude-status)\"")
        for cmd in LocalSetup.allCases {
            #expect(cmd.command(URL(fileURLWithPath: "/Example\nApps/")) == nil)
            #expect(cmd.command(URL(string: "https://example.org/")!) == nil)
        }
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
