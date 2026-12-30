import Foundation
import Testing
@testable import AgentProviders

private let first = "11111111-2222-3333-4444-555555555555"
private let second = "66666666-7777-8888-9999-aaaaaaaaaaaa"
private let integration = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
    .deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("Integration")

/// All subprocesses run synthetic CLIs inside unique temp directories.
private struct Lab {
    let dir: URL
    let cli: URL
    let state: URL
    let bridge: AgentBridge

    init(shared: Bool = false, noCodex: Bool = false, observeOnly: Bool = false) throws {
        dir = FileManager.default.temporaryDirectory.appendingPathComponent("ring-test-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: false)
        cli = dir.appendingPathComponent("fixture")
        state = dir.appendingPathComponent("Library/Application Support/LightRing/Bridge-v1")
        try FileManager.default.copyItem(at: integration.appendingPathComponent("tests/fake_cli.py"), to: cli)
        try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: cli.path)
        bridge = AgentBridge(config: ClientConfig(codex: noCodex ? nil : cli, claude: cli,
                                                 state: state, observeOnly: observeOnly))
        if shared { try mark("shared") }
    }

    func mark(_ name: String) throws { try Data().write(to: dir.appendingPathComponent(name)) }
    func read(_ name: String) -> String { (try? String(contentsOf: dir.appendingPathComponent(name), encoding: .utf8)) ?? "" }

    func hook(_ name: String, _ row: Object) throws {
        try JSONSerialization.data(withJSONObject: row).write(to: state.appendingPathComponent(name + ".json"))
    }

    func finish() async {
        await bridge.shutdown()
        try? FileManager.default.removeItem(at: dir)
    }
}

@Suite("AgentProvidersTests", .serialized)
struct AgentProvidersTests {
    @Test func slowQuotaDoesNotConsumeFollowingSnapshotBudget() async throws {
        let lab = try Lab(shared: true)
        try lab.mark("slow-quota")
        let rows = await lab.bridge.sessions()
        let target = try #require(rows.first { $0.provider == .codex && $0.id == first })
        let reading = Task { try await lab.bridge.refreshQuota(for: target) }
        for _ in 0..<100 where lab.read("quota").isEmpty { try await Task.sleep(nanoseconds: 10_000_000) }
        #expect(lab.read("quota") == "1")
        let current = await lab.bridge.sessions()
        let quota = try await reading.value
        let refreshed = try #require(current.first { $0.provider == .codex && $0.id == first })
        #expect(refreshed.phase == .running)
        #expect(refreshed.binding == target.binding)
        #expect(refreshed.quota == quota)
        #expect(current.count == 4)
        #expect(lab.read("starts") == "1")
        await lab.finish()
    }

    @Test func malformedParameterFallbackIsReadOnlyAndBound() async throws {
        let lab = try Lab()
        try lab.mark("legacy-params")
        let initial = await lab.bridge.sessions()
        let target = try #require(initial.first { $0.provider == .codex && $0.id == first })
        #expect(try await lab.bridge.refreshQuota(for: target)?.short?.remaining == 75)
        #expect(lab.read("quota") == "11")
        try lab.mark("switch-account")
        await #expect(throws: BridgeError.expired) { try await lab.bridge.refreshQuota(for: target) }
        let current = await lab.bridge.sessions()
        #expect(current.allSatisfy { $0.quota == nil })
        #expect(current.first { $0.provider == .codex && $0.id == first }?.binding != target.binding)
        #expect(lab.read("delivery").isEmpty)
        await lab.finish()
    }

    @Test func quotaTimeoutRetiresTheTransportBeforeLaterRequests() async throws {
        let lab = try Lab(shared: true)
        let rows = await lab.bridge.sessions()
        let target = try #require(rows.first { $0.provider == .codex && $0.id == first })
        try lab.mark("delayed")
        await #expect(throws: BridgeError.timeout) { try await lab.bridge.refreshQuota(for: target) }
        try FileManager.default.removeItem(at: lab.dir.appendingPathComponent("delayed"))
        let after = await lab.bridge.sessions()
        let rebound = try #require(after.first { $0.provider == .codex && $0.id == first })
        #expect(rebound.binding != target.binding)
        #expect(rebound.quota == nil)
        #expect(lab.read("starts") == "11")
        #expect(lab.read("quota") == "1")
        #expect(try await lab.bridge.refreshQuota(for: rebound)?.weekly?.remaining == 50)
        await lab.finish()
    }

    @Test func queuedCallsExpireOrCancelWithoutStarting() async throws {
        let queue = SerialCLI(.codex)
        let signal = AsyncStream<Void>.makeStream()
        let operation = Task {
            try await queue.perform { deadline in
                signal.continuation.yield(())
                signal.continuation.finish()
                while true { try deadline.check(); Thread.sleep(forTimeInterval: 0.01) }
            } as Void
        }
        for await _ in signal.stream { break }
        await #expect(throws: BridgeError.timeout) {
            try await queue.perform({ _ in throw BridgeError.unavailable }, waitSeconds: 0.06) as Void
        }
        let cancelled = Task {
            try await queue.perform { _ in throw BridgeError.unavailable } as Void
        }
        try await Task.sleep(nanoseconds: 30_000_000)
        cancelled.cancel()
        await #expect(throws: BridgeError.disconnected) { try await cancelled.value }
        let queued = Task { try await queue.perform { _ in throw BridgeError.unavailable } as Void }
        await queue.close()
        await #expect(throws: BridgeError.disconnected) { try await operation.value }
        await #expect(throws: BridgeError.disconnected) { try await queued.value }
    }

    @Test func observeOnlyNeverCreatesOrSends() async throws {
        let lab = try Lab(shared: true, observeOnly: true)
        let rows = await lab.bridge.sessions()
        let session = try #require(rows.first { $0.provider == .codex })
        #expect(rows.allSatisfy { !$0.canSend })
        let q = try await lab.bridge.refreshQuota(for: session)
        #expect(q?.short?.remaining == 75)
        await #expect(throws: BridgeError.rejected) { try await lab.bridge.send("Test", to: session) }
        await lab.bridge.shutdown()
        #expect(!FileManager.default.fileExists(atPath: lab.state.path))
        #expect(lab.read("delivery").isEmpty)
        await lab.finish()
    }

    @Test func existingObserverStateNotPrunedOrRefreshed() async throws {
        let lab = try Lab(noCodex: true, observeOnly: true)
        try FileManager.default.createDirectory(at: lab.state, withIntermediateDirectories: true,
                                                attributes: [.posixPermissions: 0o700])
        let pulse = lab.state.appendingPathComponent("active")
        try Data("owner".utf8).write(to: pulse)
        let observed = Date().timeIntervalSince1970 - 20
        try lab.hook("claude-status-\(first)", ["id":first, "kind":"status", "at":observed, "quotaAt":observed,
                                             "rate_limits":["seven_day":["used_percentage":20]]])
        try lab.hook("claude-hook-\(second)", ["id":second, "kind":"hook", "at":1, "event":"Stop"])
        let rows = await lab.bridge.sessions()
        #expect(rows.first { $0.id == first }?.quota?.weekly?.remaining == 80)
        #expect(try String(contentsOf: pulse, encoding:.utf8) == "owner")
        await lab.bridge.shutdown()
        #expect(try String(contentsOf: pulse, encoding:.utf8) == "owner")
        #expect(FileManager.default.fileExists(atPath: lab.state.appendingPathComponent("claude-hook-\(second).json").path))
        await lab.finish()
    }

    @Test func invalidProxyHandshakeUsesReadOnlyStdio() async throws {
        let lab = try Lab(shared: true)
        try lab.mark("invalid_upgrade")
        let rows = await lab.bridge.sessions()
        let codex = rows.filter { $0.provider == .codex }
        #expect(codex.count == 2)
        #expect(codex.allSatisfy { !$0.canSend && $0.phase == .unknown })
        await lab.finish()
    }

    @Test func sharedDaemonAndExplicitQueue() async throws {
        let lab = try Lab(shared: true)
        let rows = await lab.bridge.sessions()
        #expect(rows.count == 4)
        #expect(!rows.contains { $0.label.contains("DO_NOT_PUBLISH") || $0.label.contains("/") })
        let codex = try #require(rows.first { $0.provider == .codex && $0.id == first })
        let waiting = try #require(rows.first { $0.provider == .codex && $0.id == second })
        #expect(codex.phase == .running && codex.canSend)
        #expect(waiting.phase == .waitingUser && !waiting.canSend)
        let claude = try #require(rows.first { $0.provider == .claude && $0.id == second })
        #expect(claude.phase == .approval && !claude.canSend)
        #expect(lab.read("quota").isEmpty)
        let quota = try await lab.bridge.refreshQuota(for: codex)
        #expect(quota?.short?.remaining == 75 && quota?.weekly?.remaining == 50)
        #expect(lab.read("quota") == "1")
        let next = await lab.bridge.sessions()
        #expect(next.first { $0.provider == .codex }?.quota == quota)
        #expect(next.first { $0.provider == .claude }?.quota == nil)
        #expect(lab.read("starts") == "1")
        let message = "Please run the test 'a b' & report."
        try await lab.bridge.send(message, to: codex)
        #expect(lab.read("delivery") == message)
        await #expect(throws: BridgeError.expired) { try await lab.bridge.send("No", to: waiting) }
        try lab.mark("approval")
        await #expect(throws: BridgeError.expired) { try await lab.bridge.send("No", to: codex) }
        #expect(lab.read("delivery") == message)
        try lab.mark("logout")
        let cleared = await lab.bridge.sessions()
        #expect(cleared.allSatisfy { $0.quota == nil })
        await #expect(throws: BridgeError.expired) { try await lab.bridge.refreshQuota(for: codex) }
        await lab.finish()
        #expect(await lab.bridge.sessions().isEmpty)
        await #expect(throws: BridgeError.disconnected) { try await lab.bridge.send("No", to: codex) }
    }

    @Test func fallbackAndHooksNeverPromoteUnknown() async throws {
        let lab = try Lab()
        let rows = await lab.bridge.sessions()
        let codex = try #require(rows.first { $0.provider == .codex && $0.id == first })
        #expect(codex.phase == .unknown && !codex.canSend)
        let q = try await lab.bridge.refreshQuota(for: codex)
        #expect(q?.weekly?.remaining == 50)
        let now = Date().timeIntervalSince1970
        try lab.hook("codex-hook-\(first)", ["kind":"hook", "event":"UserPromptSubmit", "at":now, "id":first])
        try lab.hook("codex-hook-\(second)", ["kind":"hook", "event":"PermissionRequest", "at":now - 100, "id":second])
        try lab.hook("claude-status-\(first)", ["kind":"status", "at":now, "quotaAt":now, "id":first,
                                              "rate_limits":["five_hour":["used_percentage":30]]])
        let active = await lab.bridge.sessions()
        let one = try #require(active.first { $0.provider == .codex && $0.id == first })
        #expect(one.phase == .running && one.canSend)
        #expect(active.first { $0.provider == .codex && $0.id == second }?.phase == .unknown)
        let other = try #require(active.first { $0.provider == .claude && $0.id == first })
        #expect(other.quota?.short?.remaining == 70 && !other.canSend)
        #expect(try await lab.bridge.refreshQuota(for: other)?.short?.remaining == 70)
        #expect(active.first { $0.provider == .claude && $0.id == second }?.quota == nil)
        await #expect(throws: BridgeError.expired) { try await lab.bridge.send("No", to: other) }
        await lab.finish()
    }

    @Test func closesWhileWaitingAndCoalesces() async throws {
        let lab = try Lab(noCodex: true)
        try lab.mark("hang")
        let a = Task { await lab.bridge.sessions() }
        let b = Task { await lab.bridge.sessions() }
        for _ in 0..<60 where lab.read("blocked").isEmpty { try await Task.sleep(nanoseconds: 20_000_000) }
        await lab.bridge.shutdown()
        #expect(await a.value.isEmpty)
        #expect(await b.value.isEmpty)
        #expect(lab.read("blocked") == "1")
        await lab.finish()
    }

    @Test func boundedMalformedAndTimeout() async throws {
        let lab = try Lab()
        try lab.mark("bad")
        #expect(await lab.bridge.sessions().isEmpty)
        #expect(await lab.bridge.diagnostics().allSatisfy { !$0.contains("DO_NOT_PUBLISH") })
        await lab.finish()

        let hung = try Lab()
        try hung.mark("hang")
        #expect(throws: BridgeError.timeout) {
            try ClientProcess.run(hung.cli, ["agents"], until: Deadline(0.15))
        }
        await hung.finish()

        let flood = try Lab()
        try flood.mark("flood")
        #expect(throws: BridgeError.invalidSnapshot) {
            try ClientProcess.run(flood.cli, ["agents"], until: Deadline(3))
        }
        await flood.finish()
    }

    @Test func idleModOnlyReceivesOnceThroughPrivatePipe() async throws {
        let lab = try Lab(noCodex: true)
        _ = await lab.bridge.sessions()
        let lease = UUID().uuidString.lowercased()
        let now = Date().timeIntervalSince1970
        for id in [first, second] {
            try lab.hook("claude-mod-\(id)", ["kind":"mod", "at":now, "id":id, "lease":lease, "status":"idle"])
        }
        let active = await lab.bridge.sessions()
        let target = try #require(active.first { $0.id == first })
        #expect(target.phase == .idle && target.canSend)
        #expect(active.first { $0.id == second }?.canSend == false)
        // Worst-case JSON string escaping exceeds 2048 bytes, even at the 1 KiB plaintext bound.
        let message = String(repeating: "\\", count: 1024)
        let send = Task { try await lab.bridge.send(message, to: target) }
        let pipe = lab.state.appendingPathComponent("send-\(first)-\(lease)")
        for _ in 0..<120 where !FileManager.default.fileExists(atPath: pipe.path) {
            try await Task.sleep(nanoseconds: 20_000_000)
        }
        #expect(FileManager.default.fileExists(atPath: pipe.path))
        let task = Process()
        task.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        task.environment = ["HOME": lab.dir.path, "PATH": "/usr/bin:/bin"]
        task.arguments = ["-I", integration.appendingPathComponent("ClaudeMod/bridge.py").path, "receive", first, lease]
        let output = Pipe()
        task.standardOutput = output
        try task.run()
        let bytes = output.fileHandleForReading.readDataToEndOfFile()
        task.waitUntilExit()
        try await send.value
        let packet = try #require(JSONSerialization.jsonObject(with: bytes) as? Object)
        #expect(packet["text"] as? String == message)
        #expect(packet["id"] as? String == first)
        #expect(!FileManager.default.fileExists(atPath: pipe.path))
        try lab.hook("claude-mod-\(first)", ["kind":"mod", "at":Date().timeIntervalSince1970,
                                             "id":first, "lease":UUID().uuidString, "status":"idle"])
        await #expect(throws: BridgeError.expired) { try await lab.bridge.send("Do not reroute", to: target) }
        await lab.finish()
    }

    @Test func freshHeartbeatDoesNotRefreshQuotaOrHideAValidStatusLine() async throws {
        let lab = try Lab(noCodex: true)
        _ = await lab.bridge.sessions()
        let now = Date().timeIntervalSince1970
        let lease = UUID().uuidString
        let blank: Object = ["kind":"mod", "at":now, "id":first, "lease":lease, "status":"idle"]
        var mod = blank
        mod["quotaAt"] = now - 601
        mod["rate_limits"] = ["five_hour":["used_percentage":5]]
        try lab.hook("claude-mod-\(first)", mod)
        var rows = await lab.bridge.sessions()
        let session = try #require(rows.first { $0.id == first })
        #expect(session.canSend && session.quota == nil)
        #expect(try await lab.bridge.refreshQuota(for: session) == nil)
        try lab.hook("claude-status-\(first)", ["kind":"status", "at":now, "quotaAt":now - 45, "id":first,
                                               "rate_limits":["seven_day":["used_percentage":13]]])
        try lab.hook("claude-mod-\(first)", blank)
        rows = await lab.bridge.sessions()
        let valid = try #require(rows.first { $0.id == first }?.quota)
        #expect(valid.short == nil)
        #expect(valid.weekly?.remaining == 87)
        #expect(abs(valid.observedAt.timeIntervalSince1970 - now + 45) < 0.001)
        #expect(try await lab.bridge.refreshQuota(for: session) == valid)
        mod["quotaAt"] = now - 30
        mod["rate_limits"] = ["seven_day":["used_percentage":30, "resets_at":now - 1]]
        try lab.hook("claude-mod-\(first)", mod)
        #expect(try await lab.bridge.refreshQuota(for: session) == nil)
        mod = blank
        mod["invalidatedAt"] = now - 10
        try lab.hook("claude-mod-\(first)", mod)
        #expect(try await lab.bridge.refreshQuota(for: session) == nil)
        await lab.finish()
    }

    @Test func laterBlockingHookVetoesPreviouslyIdleModWithoutCLI() async throws {
        let lab = try Lab(noCodex: true)
        let bridge = AgentBridge(config: ClientConfig(codex:nil, claude:nil, state:lab.state))
        _ = await bridge.sessions()
        let now = Date().timeIntervalSince1970
        try lab.hook("claude-mod-\(first)", ["kind":"mod", "status":"idle", "at":now,
                                           "id":first,"lease":UUID().uuidString])
        let initial = await bridge.sessions()
        let allowed = try #require(initial.first)
        #expect(allowed.canSend)
        try lab.hook("claude-hook-\(first)", ["kind":"hook", "id":first, "event":"PermissionRequest", "at":now + 0.01])
        await #expect(throws: BridgeError.expired) { try await bridge.send("Retry test", to: allowed) }
        let blocked = await bridge.sessions()
        #expect(blocked.first?.canSend == false)
        #expect(blocked.first?.phase == .approval)
        try lab.hook("claude-hook-\(first)", ["kind":"hook", "id":first, "event":"UserPromptSubmit", "at":now + 0.02])
        let running = await bridge.sessions()
        #expect(running.first?.phase == .running)
        #expect(running.first?.canSend == false)
        await bridge.shutdown()
        await lab.finish()
    }
}
