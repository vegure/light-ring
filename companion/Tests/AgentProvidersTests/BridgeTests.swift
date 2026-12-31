import Darwin
import Foundation
import Testing
@testable import AgentProviders

private let first = "11111111-2222-3333-4444-555555555555"
private let second = "66666666-7777-8888-9999-aaaaaaaaaaaa"
private let integration = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
    .deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("Integration")

/// All subprocesses run synthetic CLIs inside unique temp directories.
struct Lab {
    let dir: URL
    let cli: URL
    let state: URL
    let bridge: AgentBridge

    init(shared: Bool = false, noCodex: Bool = false, observeOnly: Bool = false, monitoring: Bool = false,
         desktop: Bool = false, socket: URL? = nil, targets: Set<String>? = nil) throws {
        dir = FileManager.default.temporaryDirectory.appendingPathComponent("ring-test-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: false)
        cli = dir.appendingPathComponent("fixture")
        state = dir.appendingPathComponent("Library/Application Support/LightRing/Bridge-v1")
        try FileManager.default.copyItem(at: integration.appendingPathComponent("tests/fake_cli.py"), to: cli)
        try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: cli.path)
        var config = ClientConfig(codex: noCodex ? nil : cli, state: state,
                                  observeOnly: observeOnly, monitoring: monitoring, monitorSocket: socket,
                                  turnTargets: targets)
        if desktop {
            let off = dir.appendingPathComponent("proxy-off")
            config.desktopNetwork = { _ in
                FileManager.default.fileExists(atPath: off.path) ? [:] :
                    ["HTTPS_PROXY": "http://localhost:44555", "INTERNAL": "omitted"]
            }
        }
        bridge = AgentBridge(config: config)
        if shared { try mark("shared") }
        if desktop { try mark("desktop") }
    }

    func mark(_ name: String) throws { try Data().write(to: dir.appendingPathComponent(name)) }
    func unmark(_ name: String) throws { try FileManager.default.removeItem(at: dir.appendingPathComponent(name)) }
    func read(_ name: String) -> String { (try? String(contentsOf: dir.appendingPathComponent(name), encoding: .utf8)) ?? "" }

    func hook(_ name: String, _ row: Object) throws {
        try JSONSerialization.data(withJSONObject: row).write(to: state.appendingPathComponent(name + ".json"), options: .atomic)
    }

    func enablePush() throws {
        try #require(mkfifo(dir.appendingPathComponent("events").path, 0o600) == 0)
    }

    func push(_ text: String) throws {
        let fd = open(dir.appendingPathComponent("events").path, O_WRONLY | O_NONBLOCK)
        try #require(fd >= 0)
        defer { Darwin.close(fd) }
        let bytes = Array(text.utf8)
        try #require(Darwin.write(fd, bytes, bytes.count) == bytes.count)
    }

    // While subscribed, sessions() reads the actor's published cache only.
    func published(_ matches: (AgentSession) -> Bool) async throws -> AgentSession {
        for _ in 0..<200 {
            if let row = await bridge.sessions().first(where: matches) { return row }
            try await Task.sleep(for: .milliseconds(20))
        }
        throw BridgeError.timeout
    }

    func finish() async {
        await bridge.shutdown()
        try? FileManager.default.removeItem(at: dir)
    }
}

@Suite("AgentProvidersTests", .serialized)
struct AgentProvidersTests {
    @Test(arguments: [true, false])
    func coldStartCancelledByRepeatedWakeCanRebind(shared: Bool) async throws {
        let lab = try Lab(shared: shared, monitoring: true)
        let kind = shared ? "proxy" : "stdio"
        try lab.mark("track-startup")
        try lab.mark("delay-" + kind)
        let stream = await lab.bridge.updates()
        defer { withExtendedLifetime(stream) {} }
        // Both resets land inside a startup, before it can return a binding.
        for attempt in 1...2 {
            for _ in 0..<200 {
                if lab.read(kind + "-launch").count == attempt { break }
                try await Task.sleep(for: .milliseconds(20))
            }
            if lab.read(kind + "-launch").count != attempt {
                let reads = await lab.bridge.observationCounts().codexReads
                let launches = lab.read(kind + "-launch").count
                Issue.record("Reset failed at launch \(attempt), observed \(launches), Codex reads \(reads)")
                await lab.finish()
                return
            }
            if attempt == 2 { try lab.unmark("delay-" + kind) }
            await lab.bridge.resetFeed()
        }
        let rebound = try? await lab.published { $0.id == first }
        #expect(rebound?.source == (shared ? .shared : .index))
        #expect(rebound?.canSend == false)
        #expect(lab.read(kind + "-launch") == "111")
        #expect(lab.read(shared ? "stdio-launch" : "proxy-launch") == (shared ? "" : "1"))
        await lab.finish()
    }

    @Test func coldStartProxyTimeoutRecoversWithoutAnotherEvent() async throws {
        let lab = try Lab(shared: true, monitoring: true)
        try lab.mark("track-startup")
        try lab.mark("delay-proxy")
        let stream = await lab.bridge.updates()
        defer { withExtendedLifetime(stream) {} }
        let fallback = try? await lab.published { $0.id == first && $0.source == .index }
        #expect(fallback?.phase == .unknown && fallback?.canSend == false)
        try lab.unmark("delay-proxy")
        let recovered = try? await lab.published { $0.id == first && $0.source == .shared }
        #expect(recovered?.phase == .running && recovered?.binding != fallback?.binding)
        #expect(lab.read("proxy-launch") == "11" && lab.read("stdio-launch") == "1")
        #expect(lab.read("quota").isEmpty && lab.read("delivery").isEmpty)
        await lab.finish()
    }

    @Test(arguments: [true, false])
    func coldStartOnlyOneShortRetryForTimeouts(slow: Bool) async throws {
        let lab = try Lab(shared: true)
        try lab.mark("track-startup")
        try lab.mark(slow ? "delay-proxy" : "invalid_upgrade")
        let client = CodexClient(ClientConfig(codex: lab.cli, state: lab.state, monitoring: true))
        var snapshot = await client.sessions()
        if slow {
            let delay = snapshot.expires?.timeIntervalSinceNow ?? .infinity
            #expect(delay <= 2)
            if delay <= 2 {
                try await Task.sleep(for: .seconds(max(0, delay) + 0.05))
                snapshot = await client.sessions()
            }
        }
        #expect(snapshot.rows.count == 2 && snapshot.rows.allSatisfy { $0.source == .index })
        #expect((snapshot.expires?.timeIntervalSinceNow ?? 0) > 30)
        #expect(lab.read("proxy-launch") == (slow ? "11" : "1"))
        #expect(lab.read("stdio-launch") == "1")
        await client.shutdown()
        await lab.finish()
    }

    @Test func subscriptionPublishesFirstSnapshotAfterAnIdenticalOneShotRead() async throws {
        let lab = try Lab(noCodex: true, monitoring: true)
        try #require(await lab.bridge.beginObservation())
        try lab.hook("codex-hook-\(first)", ["kind":"hook", "id":first, "event":"SessionStart",
                                           "at":Date().timeIntervalSince1970])
        let prior = await lab.bridge.sessions()
        #expect(prior.map(\.id) == [first])
        let updates = await lab.bridge.updates()
        // Missing the first frame would leave only the next heartbeat.
        var iterator = updates.makeAsyncIterator()
        if case let .snapshot(rows, _) = await iterator.next() {
            #expect(rows == prior)
        } else {
            Issue.record("The subscription skipped its initial snapshot")
        }
        await lab.finish()
    }

    @Test func normalPanelCoalescesRepeatedNotificationsWithoutQueryingQuota() async throws {
        let lab = try Lab(shared: true, monitoring: true)
        try lab.enablePush()
        try lab.mark("empty")
        let stream = await lab.bridge.updates()
        defer { withExtendedLifetime(stream) {} }
        let row = try await lab.published { $0.id == first }
        #expect(row.phase == .idle && row.binding != nil)
        // Count event reads independently of any cold-start proxy retry.
        let before = await lab.bridge.observationCounts()
        try lab.mark("active-one")
        try lab.push(String(repeating: "a", count: 25))
        let running = try await lab.published { $0.id == first && $0.phase == .running }
        #expect(running.binding == row.binding && !running.canSend)
        try lab.mark("approval")
        try lab.push("a")
        _ = try await lab.published { $0.phase == .approval }
        let stats = await lab.bridge.observationCounts()
        #expect(stats.codexReads == before.codexReads + 2 && stats.serviceEvents == 2)
        #expect(lab.read("quota").isEmpty && lab.read("starts") == "1")
        await lab.finish()
    }

    @Test func eventsAfterUnexpectedEOFRebindWithoutAUserRefresh() async throws {
        let lab = try Lab(shared: true, monitoring: true)
        try lab.enablePush()
        try lab.mark("empty")
        let stream = await lab.bridge.updates()
        defer { withExtendedLifetime(stream) {} }
        let original = try await lab.published { $0.id == first }
        try lab.push("x")
        let rebound = try await lab.published {
            $0.id == first && $0.source == .shared && $0.binding != original.binding
        }
        #expect(rebound.quota == nil && !rebound.canSend && lab.read("starts") == "11")
        try lab.push("u")
        let replacement = try await lab.published {
            $0.id == first && $0.source == .shared && $0.binding != rebound.binding
        }
        #expect(replacement.binding != original.binding && lab.read("quota").isEmpty)
        await lab.finish()
    }

    @Test func pulseAndUnrelatedFilesDoNotTriggerReadsButAtomicHooksDo() async throws {
        let lab = try Lab(monitoring: true)
        // Fill the folder before observation. Unrelated metadata must consume
        // neither the directory watcher's 1,024 entries nor the reader's 512.
        try #require(await lab.bridge.beginObservation())
        for n in 0...1024 {
            try Data().write(to: lab.state.appendingPathComponent("codex-status-\(n).json"))
        }
        let stream = await lab.bridge.updates()
        defer { withExtendedLifetime(stream) {} }
        _ = try await lab.published { $0.id == first && $0.phase == .unknown }
        let pulse = lab.state.appendingPathComponent("active")
        let old = try FileManager.default.attributesOfItem(atPath: pulse.path)
        let begin = await lab.bridge.observationCounts()
        // Replacing unrelated state for a known ID should not trigger a read.
        for prefix in ["legacy-hook", "legacy-status", "codex-status"] {
            try lab.hook("\(prefix)-\(first)", ["kind":"hook", "id":first, "event":"PermissionRequest",
                                              "at":Date().timeIntervalSince1970])
        }
        try await Task.sleep(for: .milliseconds(5500))
        let idle = await lab.bridge.observationCounts()
        let new = try FileManager.default.attributesOfItem(atPath: pulse.path)
        #expect(idle.pulses >= 1 && idle.fileEvents == 0)
        #expect(begin.codexReads == idle.codexReads)
        #expect(old[.systemFileNumber] as? NSNumber == new[.systemFileNumber] as? NSNumber)
        #expect((new[.modificationDate] as? Date) != (old[.modificationDate] as? Date))
        for (event, phase) in [("UserPromptSubmit", AgentPhase.running), ("PermissionRequest", .approval)] {
            try lab.hook("codex-hook-\(first)", ["kind":"hook", "event":event,
                                                "at":Date().timeIntervalSince1970, "id":first])
            let observed = try await lab.published {
                $0.id == first && $0.source == .hook && $0.phase == phase
            }
            #expect(!observed.canSend)
        }
        try FileManager.default.removeItem(at: lab.state.appendingPathComponent("codex-hook-\(first).json"))
        _ = try await lab.published { $0.id == first && $0.phase == .unknown }
        await lab.finish()
    }

    @Test func idleSafetyScanAndRealExpiryUseDifferentDeadlines() {
        let lane = SessionLane(), now = Date()
        var row = AgentSession(id: first, provider: .codex, label: "Sample", phase: .idle)
        var sample = SessionList(rows: [row], diagnostic: "sample")
        #expect(lane.nextDeadline(for: sample, now: now) == now + 30)
        row.quota = Quota(short: QuotaWindow(remaining: 75), observedAt: now - 85)
        sample = SessionList(rows: [row], diagnostic: "sample")
        #expect(lane.nextDeadline(for: sample, now: now) == now + 5)
        row.quota = nil
        row.updatedAt = now - 4
        for phase in [AgentPhase.success, .stopped, .failed] {
            row.phase = phase
            sample = SessionList(rows: [row], diagnostic: "sample")
            #expect(lane.nextDeadline(for: sample, now: now) == now + 4)
        }
        row.phase = .approval
        sample = SessionList(rows: [row], diagnostic: "sample")
        #expect(lane.nextDeadline(for: sample, now: now) == now + 8)
    }

    @Test func exitRevokesBeforeAsyncShutdownAndCannotRearm() async throws {
        let lab = try Lab(shared: true, monitoring: true)
        #expect(await lab.bridge.beginObservation())
        let pulse = lab.state.appendingPathComponent("active")
        let current = Task { await lab.bridge.sessions() }
        lab.bridge.revokePulse()
        #expect(!FileManager.default.fileExists(atPath: pulse.path))
        _ = await current.value
        #expect(!(await lab.bridge.beginObservation()))
        let next = AgentBridge(config: ClientConfig(codex: nil, state: lab.state, monitoring: true))
        #expect(await next.beginObservation())
        await lab.bridge.shutdown()
        #expect(await next.ownsObservation())
        await next.shutdown()
        await lab.finish()
    }

    @Test func daemonQuotaUsesAValidatedIndependentReader() async throws {
        let lab = try Lab(shared: true, monitoring: true, desktop: true)
        try lab.mark("slow-quota")
        let target = try #require(await lab.bridge.sessions().first { $0.id == first })
        let read = Task { try await lab.bridge.refreshQuota(for: target) }
        for _ in 0..<160 {
            if !lab.read("local-query").isEmpty { break }
            try await Task.sleep(for: .milliseconds(20))
        }
        #expect(lab.read("local-query") == "1")
        try lab.mark("approval")
        let next = try #require(await lab.bridge.sessions().first { $0.id == first })
        #expect(next.phase == .approval && next.quota == nil)
        #expect(try await read.value?.weekly?.remaining == 50)
        #expect(lab.read("local-check") == "11" && lab.read("shared-check") == "1")
        #expect(lab.read("shared-query").isEmpty && lab.read("delivery").isEmpty)
        await lab.finish()
    }

    @Test func independentQuotaFailsClosedOnLossOfOwnership() async throws {
        for reason in ["unmatched", "changed", "switch-account"] {
            let lab = try Lab(shared: true, monitoring: true, desktop: true)
            try lab.mark(reason)
            let t = try #require(await lab.bridge.sessions().first { $0.id == first })
            await #expect(throws: BridgeError.expired) { _ = try await lab.bridge.refreshQuota(for: t) }
            #expect(lab.read("local-query") == (reason == "unmatched" ? "" : "1"))
            #expect(lab.read("shared-query").isEmpty)
            #expect(await lab.bridge.sessions().allSatisfy { $0.quota == nil })
            await lab.finish()
        }
    }

    @Test func idleDaemonBindsOnlyConfirmedRowsAndKeepsHooksReadOnly() async throws {
        let lab = try Lab(shared: true, desktop: true)
        try lab.mark("no-loaded")
        let rows = await lab.bridge.sessions()
        let target = try #require(rows.first { $0.id == first })
        let other = try #require(rows.first { $0.id == second })
        #expect(target.source == .index && target.binding != nil && !target.canSend)
        #expect(other.source == .index && other.binding == nil && !other.canSend)
        #expect(try await lab.bridge.refreshQuota(for: other) == nil)
        #expect(lab.read("quota").isEmpty)
        let q = try await lab.bridge.refreshQuota(for: target)
        #expect(q?.weekly?.remaining == 50)
        #expect(lab.read("local-check") == "11" && lab.read("shared-check") == "1")
        try lab.hook("codex-hook-\(second)", ["kind":"hook", "event":"UserPromptSubmit",
                                              "at":Date().timeIntervalSince1970, "id":second])
        let updated = await lab.bridge.sessions()
        let hook = try #require(updated.first { $0.id == second })
        #expect(hook.source == .hook && hook.phase == .running && !hook.canSend)
        #expect(hook.binding == nil && hook.quota == nil)
        #expect(updated.first { $0.id == first }?.quota == q)
        await #expect(throws: BridgeError.expired) { try await lab.bridge.send("No", to: hook) }
        #expect(lab.read("index-match") == "1" && lab.read("delivery").isEmpty)
        try lab.mark("index-shrank")
        _ = await lab.bridge.sessions()
        #expect(lab.read("index-match") == "11")
        try lab.unmark("no-loaded")
        let loaded = try #require(await lab.bridge.sessions().first { $0.id == first })
        #expect(loaded.source == .shared && loaded.canSend && loaded.quota == nil)
        #expect(loaded.binding != target.binding && lab.read("index-match") == "11")
        await #expect(throws: BridgeError.expired) { _ = try await lab.bridge.refreshQuota(for: target) }
        await lab.finish()
    }

    @Test(arguments: ["no-match", "match-logout"])
    func idleDaemonNeverGuessesAQuotaOwner(reason: String) async throws {
        let lab = try Lab(shared: true, monitoring: true, desktop: true)
        try lab.mark("no-loaded")
        try lab.mark(reason)
        let rows = await lab.bridge.sessions()
        #expect(rows.count == 2 && rows.allSatisfy { $0.binding == nil && $0.quota == nil && !$0.canSend })
        let note = reason == "no-match" ? "未匹配" : "核对失败"
        #expect(await lab.bridge.diagnostics().first?.contains(note) == true)
        _ = await lab.bridge.sessions()
        #expect(lab.read("index-match") == "1" && lab.read("quota").isEmpty)
        await lab.finish()
    }

    @Test(arguments: ["proxy-off", "unmatched", "changed"])
    func idleDaemonRechecksAStaleMatch(reason: String) async throws {
        let lab = try Lab(shared: true, monitoring: true, desktop: true)
        try lab.mark("no-loaded")
        let target = try #require(await lab.bridge.sessions().first { $0.id == first })
        #expect(target.binding != nil)
        try lab.mark(reason)
        await #expect(throws: BridgeError.expired) { _ = try await lab.bridge.refreshQuota(for: target) }
        #expect(lab.read("local-query") == (reason == "changed" ? "1" : ""))
        #expect(lab.read("shared-query").isEmpty && lab.read("delivery").isEmpty)
        try lab.unmark(reason)
        let rebound = try #require(await lab.bridge.sessions().first { $0.id == first })
        #expect(rebound.binding != nil && rebound.binding != target.binding && rebound.quota == nil)
        #expect(lab.read("index-match") == "11")
        await lab.finish()
    }

    @Test func idleDaemonRechecksTheIndexAfterAnAccountNotification() async throws {
        let lab = try Lab(shared: true, monitoring: true, desktop: true)
        try lab.mark("no-loaded")
        try lab.enablePush()
        let stream = await lab.bridge.updates()
        defer { withExtendedLifetime(stream) {} }
        let firstRow = try await lab.published { $0.id == first && $0.binding != nil }
        #expect(firstRow.binding != nil)
        try lab.mark("no-match")
        try lab.push("u")
        let changed = try await lab.published { $0.id == first && $0.binding == nil }
        #expect(changed.quota == nil && !changed.canSend)
        for _ in 0..<100 {
            if await lab.bridge.diagnostics().first?.contains("未匹配") == true { break }
            try await Task.sleep(for: .milliseconds(20))
        }
        #expect(lab.read("index-match") == "11" && lab.read("quota").isEmpty)
        await lab.finish()
    }

    @Test func slowIndexMatchDoesNotDelayHooksOrWaitForMaintenance() async throws {
        let lab = try Lab(shared: true, monitoring: true, desktop: true)
        try lab.mark("no-loaded")
        try lab.mark("hold-index")
        let stream = await lab.bridge.updates()
        defer { withExtendedLifetime(stream) {} }
        _ = try await lab.published { $0.id == first }
        try lab.hook("codex-hook-\(second)", ["kind":"hook", "event":"UserPromptSubmit",
                                              "at":Date().timeIntervalSince1970, "id":second])
        let hook = try await lab.published { $0.id == second && $0.source == .hook }
        #expect(hook.phase == .running && hook.binding == nil)
        #expect(await lab.bridge.diagnostics().first?.contains("正在核对") == true)
        try lab.unmark("hold-index")
        _ = try await lab.published { $0.id == first && $0.binding != nil }
        #expect(lab.read("index-match") == "1" && lab.read("quota").isEmpty)
        #expect(await lab.bridge.observationCounts().maintenanceReads == 0)
        await lab.finish()
    }

    @Test(arguments: ["no-match", "match-logout"])
    func idleDaemonCachesEmptyMatchesAndBacksOffErrors(reason: String) async throws {
        final class Clock: @unchecked Sendable {
            let start = Date()
            let lock = NSLock()
            var seconds = 0
            func now() -> Date { lock.withLock { start + Double(seconds) } }
        }
        let clock = Clock()
        let lab = try Lab(shared: true, monitoring: true, desktop: true)
        try lab.mark("no-loaded")
        try lab.mark(reason)
        var config = ClientConfig(codex: lab.cli, state: lab.state, monitoring: true)
        config.desktopNetwork = { _ in ["HTTPS_PROXY": "http://localhost:44555"] }
        let client = CodexClient(config, indexClock: { clock.now() })
        let schedule = reason == "no-match" ? [0, 600, 1200] : [0, 30, 90, 210, 450, 930, 1530]
        for t in [0, 15, 30, 89, 90, 120, 209, 210, 449, 450, 599, 600, 929, 930, 1200, 1529, 1530] {
            clock.lock.withLock { clock.seconds = t }
            let snapshot = await client.sessions()
            #expect(snapshot.expires == nil && snapshot.rows.count == 2)
            #expect(snapshot.rows.allSatisfy { $0.binding == nil && $0.quota == nil })
            #expect(lab.read("index-match").count == schedule.filter { $0 <= t }.count)
        }
        #expect(lab.read("quota").isEmpty)
        await client.shutdown()
        await lab.finish()
    }

    @Test func idleDaemonWithoutProxyDoesNotLaunchAnIndexHelper() async throws {
        let lab = try Lab(shared: true, monitoring: true, desktop: true)
        try lab.mark("no-loaded")
        try lab.mark("proxy-off")
        let stream = await lab.bridge.updates()
        defer { withExtendedLifetime(stream) {} }
        let target = try await lab.published { $0.id == first && $0.binding != nil }
        #expect(try await lab.bridge.refreshQuota(for: target)?.weekly?.remaining == 50)
        #expect(lab.read("starts") == "1" && lab.read("shared-query") == "1")
        #expect(lab.read("index-match").isEmpty && lab.read("local-query").isEmpty)
        await lab.finish()
    }

    @Test func expiredQueuedMatchCanRetryWithoutPublishingCancelledWork() async throws {
        final class Gate: @unchecked Sendable {
            let release = DispatchSemaphore(value: 0)
            let lock = NSLock()
            var probes = 0
            var signals = 0
            func settings() -> [String: String] {
                // Hold the first lookup even after cancellation so that its
                // replacement expires before reaching the serial probe queue.
                if lock.withLock({ probes += 1; return probes == 1 }) {
                    _ = release.wait(timeout: .now() + 8)
                }
                return ["HTTPS_PROXY": "http://localhost:44555"]
            }
            func waitFor(_ condition: () -> Bool) async throws {
                for _ in 0..<200 {
                    if lock.withLock(condition) { return }
                    try await Task.sleep(for: .milliseconds(15))
                }
                throw BridgeError.timeout
            }
        }
        let lab = try Lab(shared: true, monitoring: true, desktop: true)
        try lab.mark("no-loaded")
        let gate = Gate()
        var config = ClientConfig(codex: lab.cli, state: lab.state, monitoring: true)
        config.desktopNetwork = { _ in gate.settings() }
        let client = CodexClient(config)
        await client.observe { gate.lock.withLock { gate.signals += 1 } }
        _ = await client.sessions()
        try await gate.waitFor { gate.probes == 1 }
        try lab.mark("index-shrank")
        let changed = await client.sessions()
        #expect(changed.rows.count == 1 && changed.rows.first?.binding == nil)
        try await Task.sleep(for: .milliseconds(2150))
        gate.release.signal()
        try await gate.waitFor { gate.signals >= 1 }
        #expect(lab.read("index-match").isEmpty)
        _ = await client.sessions()
        try await gate.waitFor { gate.signals >= 2 }
        let rebound = await client.sessions()
        #expect(rebound.rows.first?.id == first && rebound.rows.first?.binding != nil)
        #expect(gate.lock.withLock { gate.signals == 2 && gate.probes == 2 })
        #expect(lab.read("index-match") == "1" && lab.read("quota").isEmpty)
        await client.shutdown()
        await lab.finish()
    }

    @Test func macSocketAliasesCheckTheEndpointAndBothParents() throws {
        let files = FileManager.default
        let name = "lr-" + UUID().uuidString
        let dir = URL(fileURLWithPath: "/private/tmp/" + name)
        try files.createDirectory(at: dir, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
        defer { try? files.removeItem(at: dir) }
        let target = dir.appendingPathComponent("instance")
        try files.createDirectory(at: target, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
        let socketFile = target.appendingPathComponent("service.sock")
        let entry = dir.appendingPathComponent("published.sock")
        let fd = try bindSocket(socketFile)
        defer { Darwin.close(fd) }
        try files.createSymbolicLink(at: entry, withDestinationURL: socketFile)
        for path in [entry.path, "/tmp/" + name + "/published.sock", socketFile.path] {
            #expect(try CodexRPC.socketPath(URL(fileURLWithPath: path)) == socketFile.path)
        }
        for changed in [dir, target, socketFile] {
            try files.setAttributes([.posixPermissions: 0o755], ofItemAtPath: changed.path)
            #expect(throws: RPCFailure.self) { try CodexRPC.socketPath(entry) }
            try files.setAttributes([.posixPermissions: 0o700], ofItemAtPath: changed.path)
        }
        #expect(throws: RPCFailure.self) { try CodexRPC.socketPath(target) }
    }

    private func bindSocket(_ socketFile: URL) throws -> Int32 {
        let fd = socket(AF_UNIX, SOCK_STREAM, 0)
        try #require(fd >= 0)
        var boundOK = false
        defer { if !boundOK { Darwin.close(fd) } }
        var address = sockaddr_un()
        address.sun_family = sa_family_t(AF_UNIX)
        let length = MemoryLayout<sockaddr_un>.size
        address.sun_len = UInt8(length)
        try #require(socketFile.path.utf8.count + 1 < MemoryLayout.size(ofValue: address.sun_path))
        withUnsafeMutableBytes(of: &address.sun_path) { $0.copyBytes(from: socketFile.path.utf8) }
        let bound = withUnsafePointer(to: &address) { addr in
            addr.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.bind(fd, $0, socklen_t(length)) }
        }
        try #require(bound == 0)
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: socketFile.path)
        boundOK = true
        return fd
    }

    @Test func twoTurnObserverRejectsOtherRootsBeforeReadingAndDoesNotQuery() async throws {
        // Keep sockaddr_un short on systems with a long per-user TMPDIR.
        let dir = URL(fileURLWithPath: "/tmp", isDirectory: true).resolvingSymlinksInPath()
            .appendingPathComponent("lr-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: false,
                                                attributes: [.posixPermissions: 0o700])
        defer { try? FileManager.default.removeItem(at: dir) }
        let path = dir.appendingPathComponent("service.sock")
        let fd = try bindSocket(path)
        defer { Darwin.close(fd) }
        for mode in ["extra-root", "more-roots", "wrong-pair", "two"] {
            let targets: Set<String> = [first, mode == "wrong-pair" ? UUID().uuidString.lowercased() : second]
            let lab = try Lab(shared: true, monitoring: true, socket: path, targets: targets)
            try lab.mark("empty")
            try lab.mark(mode)
            #expect(await lab.bridge.beginObservation())
            let other = UUID().uuidString.lowercased()
            try lab.hook("codex-hook-\(other)", ["id":other, "kind":"hook", "event":"UserPromptSubmit",
                                                 "at":Date().timeIntervalSince1970])
            let rows = await lab.bridge.sessions()
            if mode == "two" {
                #expect(Set(rows.map(\.id)) == targets && rows.allSatisfy { !$0.canSend })
                #expect(lab.read("metadata") == "11")
                let target = try #require(rows.first)
                #expect(try await lab.bridge.refreshQuota(for: target) == nil)
                await #expect(throws: BridgeError.rejected) { try await lab.bridge.send("example", to: target) }
            } else {
                #expect(rows.isEmpty && lab.read("metadata").isEmpty)
            }
            for counter in ["quota", "delivery", "index-load"] {
                #expect(lab.read(counter).isEmpty)
            }
            await lab.finish()
        }
    }

    @Test func directRootHooksAndActivityBroadcastRespectPhaseAndBinding() async throws {
        let lab = try Lab(shared: true, monitoring: true)
        try lab.mark("empty")
        try lab.mark("terminal")
        func session(_ id: String) async throws -> AgentSession {
            let rows = await lab.bridge.sessions()
            return try #require(rows.first { $0.id == id })
        }
        let idle = try await session(second)
        #expect(idle.phase == .idle)
        let marker = UUID().uuidString
        let start = Date().timeIntervalSince1970
        func emit(_ id: String, _ event: String, _ tag: String) throws {
            try lab.hook("codex-hook-\(id)", ["id":id, "kind":"hook", "event":event,
                       "at":Date().timeIntervalSince1970, "turn":tag, "beganAt":start])
        }
        try lab.mark("active-two")
        try emit(second, "UserPromptSubmit", marker)
        let busy = try await session(second)
        #expect(busy.phase == .running && busy.binding == idle.binding && busy.label == idle.label)
        try lab.mark("approval")
        try emit(second, "PermissionRequest", marker)
        #expect(try await session(second).phase == .approval)
        try emit(second, "Interrupt", marker)
        #expect(try await session(second).phase == .approval)
        try lab.unmark("active-two")
        let ended = try await session(second)
        #expect(ended.phase == .stopped && ended.binding == idle.binding && !ended.canSend)
        try lab.unmark("empty")
        let indexed = try await session(second)
        #expect(indexed.binding == idle.binding && indexed.label == idle.label)
        await lab.finish()
    }

    @Test func quickTurnNeedsActivityAndATaggedStart() async throws {
        let lab = try Lab(shared: true, monitoring: true)
        try lab.mark("empty")
        _ = await lab.bridge.sessions()
        let start = Date().timeIntervalSince1970
        try lab.mark("broadcast")
        for id in [first, second] {
            try lab.hook("codex-hook-\(id)", ["id":id, "kind":"hook", "event":"Stop",
                         "at":Date().timeIntervalSince1970, "turn":UUID().uuidString, "beganAt":start])
        }
        let rows = await lab.bridge.sessions()
        #expect(rows.first { $0.id == first }?.phase == .success)
        #expect(rows.first { $0.id == second }?.phase == .idle)
        await lab.finish()
    }

    @Test func sameOwnerRoutingIsNotASignOut() async throws {
        let lab = try Lab(shared: true, monitoring: true)
        try lab.mark("route-ready")
        let session = try #require(await lab.bridge.sessions().first)
        #expect(try await lab.bridge.refreshQuota(for: session)?.weekly?.remaining == 50)
        #expect(await lab.bridge.sessions().first { $0.id == session.id }?.binding == session.binding)
        try lab.mark("unknown-reason")
        await #expect(throws: BridgeError.expired) { _ = try await lab.bridge.refreshQuota(for: session) }
        let next = try #require(await lab.bridge.sessions().first)
        #expect(next.binding != session.binding && next.quota == nil)
        #expect(lab.read("quota") == "11" && lab.read("delivery").isEmpty)
        await lab.finish()
    }

    @Test func secondClientCannotOverwriteOrStopObserver() async throws {
        let lab = try Lab(shared: true, monitoring: true)
        _ = await lab.bridge.sessions()
        let pulse = lab.state.appendingPathComponent("active")
        let owner = try String(contentsOf: pulse, encoding: .utf8)
        #expect(owner.hasPrefix("observe:"))
        #expect(await lab.bridge.ownsObservation())
        let other = AgentBridge(config: ClientConfig(codex: lab.cli, state: lab.state))
        let watcher = AgentBridge(config: ClientConfig(codex: nil, state: lab.state, monitoring: true))
        try lab.hook("codex-hook-\(first)", ["kind":"hook","id":first,"at":Date().timeIntervalSince1970,
                                          "event":"SessionStart"])
        #expect(await watcher.sessions().isEmpty)
        #expect(!(await watcher.ownsObservation()))
        #expect(!(await watcher.beginObservation()))
        await watcher.shutdown()
        let rows = await other.sessions()
        #expect(!rows.isEmpty && rows.allSatisfy { !$0.canSend })
        #expect(await other.diagnostics().contains { $0.contains("桥接权限") })
        await other.shutdown()
        #expect(try String(contentsOf: pulse, encoding: .utf8) == owner)
        await lab.bridge.shutdown()
        #expect(!FileManager.default.fileExists(atPath: pulse.path))
        await lab.finish()
    }

    @Test func loopbackProxyOnlyForOfficialClient() {
        for value in ["http://localhost:80", "http://127.0.0.1:23456/", "https://[::1]:65535"] {
            #expect(DesktopProxy.loopback(value + "\n") == value)
        }
        for invalid in ["http://localhost:0", "http://localhost:65536", "ftp://localhost:80",
                        "http://user@127.0.0.1:80", "https://localhost:8443/forward",
                        "http://127.0.0.1:80/?query", "http://127.0.0.1:80/#secret",
                        "http://localhost:80\nanything", "http://localhost.invalid:80",
                        " http://127.0.0.1:80", "http://[::]:80", "http://localhost:80/pac"] {
            #expect(DesktopProxy.loopback(invalid) == nil)
        }
        let env = DesktopProxy.settings(env: ["http_proxy": "http://localhost:80", "OTHER": "ignored"]) {
            $0 == "HTTPS_PROXY" ? "http://127.0.0.1:8123\n" : nil
        }
        #expect(env == ["HTTP_PROXY": "http://localhost:80", "HTTPS_PROXY": "http://127.0.0.1:8123",
                        "NO_PROXY": "localhost,127.0.0.1,::1"])
        #expect(DesktopProxy.settings(env: ["HTTPS_PROXY": "https://external.invalid:443"]) { _ in nil }.isEmpty)
    }

    @Test func ephemeralThreadsAreReadOnlyEvenWhenShared() async throws {
        let lab = try Lab(shared: true)
        try lab.mark("empty")
        let rows = await lab.bridge.sessions()
        #expect(rows.count == 2 && lab.read("metadata") == "11")
        #expect(rows.allSatisfy { $0.source == .shared && $0.phase == .idle && !$0.canSend })
        var target = try #require(rows.first)
        #expect(try await lab.bridge.refreshQuota(for: target)?.weekly?.remaining == 50)
        target.canSend = true
        let forged = target
        await #expect(throws: BridgeError.expired) { try await lab.bridge.send("Test", to: forged) }
        #expect(lab.read("delivery").isEmpty)
        for name in ["child", "foreign"] {
            try lab.mark(name)
            let roots = await lab.bridge.sessions()
            #expect(roots.map(\.id) == [first])
            try FileManager.default.removeItem(at: lab.dir.appendingPathComponent(name))
        }
        try lab.mark("terminal")
        let terminal = try #require(await lab.bridge.sessions().first { $0.id == second })
        #expect(terminal.source == .shared && terminal.phase == .idle && !terminal.canSend)
        #expect(!terminal.label.contains("project"))
        await lab.finish()
    }

    @Test func activeObservationRejectsSubmissionButAllowsExplicitQuota() async throws {
        let lab = try Lab(shared: true, monitoring: true)
        let root = try #require(await lab.bridge.sessions().first)
        let pulse = lab.state.appendingPathComponent("active")
        let value = try String(contentsOf: pulse, encoding: .utf8)
        #expect(value.hasPrefix("observe:") && UUID(uuidString: String(value.dropFirst(8))) != nil)
        let rows = await lab.bridge.sessions()
        #expect(rows.count == 2)
        #expect(rows.allSatisfy { !$0.canSend && $0.quota == nil })
        #expect(lab.read("quota").isEmpty)
        #expect(try await lab.bridge.refreshQuota(for: root)?.short?.remaining == 75)
        for session in rows {
            await #expect(throws: BridgeError.rejected) { try await lab.bridge.send("Test", to: session) }
        }
        #expect(lab.read("delivery").isEmpty)
        await lab.bridge.shutdown()
        #expect(!FileManager.default.fileExists(atPath: pulse.path))
        await lab.finish()
    }

    @Test func slowQuotaDoesNotConsumeFollowingSnapshotBudget() async throws {
        let lab = try Lab(shared: true)
        try lab.mark("slow-quota")
        let rows = await lab.bridge.sessions()
        let target = try #require(rows.first { $0.id == first })
        let reading = Task { try await lab.bridge.refreshQuota(for: target) }
        for _ in 0..<100 where lab.read("quota").isEmpty { try await Task.sleep(nanoseconds: 10_000_000) }
        #expect(lab.read("quota") == "1")
        let current = await lab.bridge.sessions()
        let quota = try await reading.value
        let refreshed = try #require(current.first { $0.id == first })
        #expect(refreshed.phase == .running)
        #expect(refreshed.binding == target.binding)
        #expect(refreshed.quota == quota)
        #expect(current.count == 2)
        #expect(lab.read("starts") == "1")
        await lab.finish()
    }

    @Test func malformedParameterFallbackIsReadOnlyAndBound() async throws {
        let lab = try Lab()
        try lab.mark("legacy-params")
        let initial = await lab.bridge.sessions()
        let target = try #require(initial.first { $0.id == first })
        #expect(try await lab.bridge.refreshQuota(for: target)?.short?.remaining == 75)
        #expect(lab.read("quota") == "11")
        try lab.mark("switch-account")
        await #expect(throws: BridgeError.expired) { try await lab.bridge.refreshQuota(for: target) }
        let current = await lab.bridge.sessions()
        #expect(current.allSatisfy { $0.quota == nil })
        #expect(current.first { $0.id == first }?.binding != target.binding)
        #expect(lab.read("delivery").isEmpty)
        await lab.finish()
    }

    @Test func quotaTimeoutRetiresTheTransportBeforeLaterRequests() async throws {
        let lab = try Lab(shared: true)
        let stream = await lab.bridge.updates()
        defer { withExtendedLifetime(stream) {} }
        let target = try await lab.published { $0.id == first }
        try lab.mark("delayed")
        await #expect(throws: BridgeError.timeout) { try await lab.bridge.refreshQuota(for: target) }
        try FileManager.default.removeItem(at: lab.dir.appendingPathComponent("delayed"))
        let rebound = try await lab.published { $0.id == first && $0.binding != target.binding }
        #expect(rebound.binding != target.binding)
        #expect(rebound.quota == nil)
        #expect(lab.read("starts") == "11")
        #expect(lab.read("quota") == "1")
        #expect(try await lab.bridge.refreshQuota(for: rebound)?.weekly?.remaining == 50)
        _ = try await lab.published { $0.id == first && $0.quota?.weekly?.remaining == 50 }
        #expect(lab.read("quota") == "11")
        await lab.finish()
    }

    @Test(arguments: ["reset", "takeover", "shutdown"])
    func revokedCodexPreflightNeverLaunchesQueue(_ event: String) async throws {
        let lab = try Lab(shared: true)
        let stream = await lab.bridge.updates()
        defer { withExtendedLifetime(stream) {} }
        let target = try await lab.published { $0.id == first && $0.canSend }
        try lab.mark("delay-preflight")
        let send = Task { try await lab.bridge.send("fixture", to: target) }
        for _ in 0..<200 {
            if !lab.read("preflight-started").isEmpty { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        try #require(lab.read("preflight-started") == "1")
        try lab.unmark("delay-preflight")
        let peer = ClientConfig(codex: nil, state: lab.state).folder
        if event == "reset" {
            await lab.bridge.resetFeed()
        } else if event == "takeover" {
            try FileManager.default.setAttributes([.modificationDate: Date().addingTimeInterval(-60)],
                                                  ofItemAtPath: lab.state.appendingPathComponent("active").path)
            try peer.pulse()
        } else {
            await lab.bridge.shutdown()
        }
        let expected: BridgeError = event == "shutdown" ? .disconnected : .expired
        await #expect(throws: expected) { try await send.value }
        if event == "reset" {
            // A skipped empty snapshot must not let the same shared binding
            // resurrect a confirmation captured before the reset.
            let fresh = try await lab.published { $0.id == first && $0.canSend }
            #expect(fresh.binding == target.binding && fresh.feedGeneration != target.feedGeneration)
            await #expect(throws: BridgeError.expired) { try await lab.bridge.send("stale", to: target) }
            await #expect(throws: BridgeError.expired) { try await lab.bridge.refreshQuota(for: target) }
        }
        #expect(lab.read("delivery").isEmpty && lab.read("quota").isEmpty)
        await lab.bridge.shutdown()
        if event == "takeover" { #expect(peer.hasCurrentPulse()) }
        await lab.finish()
    }

    @Test func interruptedPreflightRequiresFreshConnectionWithoutDelivery() async throws {
        let lab = try Lab(shared: true)
        let rows = await lab.bridge.sessions()
        let target = try #require(rows.first { $0.id == first })
        try lab.mark("delay-preflight")
        let send = Task { try await lab.bridge.send("fixture", to: target) }
        for _ in 0..<100 {
            if !lab.read("preflight-started").isEmpty { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        #expect(lab.read("preflight-started") == "1")
        send.cancel()
        await #expect(throws: BridgeError.disconnected) { try await send.value }
        try lab.unmark("delay-preflight")
        let updated = await lab.bridge.sessions()
        let next = try #require(updated.first { $0.id == first })
        #expect(next.binding != target.binding)
        #expect(lab.read("starts") == "11")
        #expect(lab.read("delivery").isEmpty)
        await lab.finish()
    }

    @Test func queuedCallsExpireOrCancelWithoutStarting() async throws {
        let queue = SerialCLI()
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
        let session = try #require(rows.first)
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
        try lab.hook("codex-hook-\(first)", ["id":first, "kind":"hook", "at":observed, "event":"PermissionRequest"])
        try lab.hook("codex-hook-\(second)", ["id":second, "kind":"hook", "at":1, "event":"Stop"])
        let rows = await lab.bridge.sessions()
        #expect(rows.map(\.id) == [first])
        #expect(rows.first?.phase == .approval && rows.first?.canSend == false)
        #expect(try String(contentsOf: pulse, encoding:.utf8) == "owner")
        await lab.bridge.shutdown()
        #expect(try String(contentsOf: pulse, encoding:.utf8) == "owner")
        #expect(FileManager.default.fileExists(atPath: lab.state.appendingPathComponent("codex-hook-\(second).json").path))
        await lab.finish()
    }

    @Test func invalidProxyHandshakeUsesReadOnlyStdio() async throws {
        let lab = try Lab(shared: true)
        try lab.mark("invalid_upgrade")
        let codex = await lab.bridge.sessions()
        #expect(codex.count == 2)
        #expect(codex.allSatisfy { !$0.canSend && $0.phase == .unknown })
        await lab.finish()
    }

    @Test func sharedDaemonAndExplicitQueue() async throws {
        let lab = try Lab(shared: true)
        let rows = await lab.bridge.sessions()
        #expect(rows.count == 2 && rows.allSatisfy { $0.provider == .codex })
        #expect(!rows.contains { $0.label.contains("DO_NOT_PUBLISH") || $0.label.contains("/") })
        let codex = try #require(rows.first { $0.id == first })
        let waiting = try #require(rows.first { $0.id == second })
        #expect(codex.phase == .running && codex.canSend)
        #expect(waiting.phase == .waitingUser && !waiting.canSend)
        #expect(lab.read("quota").isEmpty)
        let quota = try await lab.bridge.refreshQuota(for: codex)
        #expect(quota?.short?.remaining == 75 && quota?.weekly?.remaining == 50)
        #expect(lab.read("quota") == "1")
        let next = await lab.bridge.sessions()
        #expect(next.count == 2 && next.allSatisfy { $0.quota == quota })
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
        let codex = try #require(rows.first { $0.id == first })
        #expect(codex.phase == .unknown && !codex.canSend)
        let q = try await lab.bridge.refreshQuota(for: codex)
        #expect(q?.weekly?.remaining == 50)
        let now = Date().timeIntervalSince1970
        try lab.hook("codex-hook-\(first)", ["kind":"hook", "event":"UserPromptSubmit", "at":now, "id":first])
        try lab.hook("codex-hook-\(second)", ["kind":"hook", "event":"PermissionRequest", "at":now - 100, "id":second])
        let active = await lab.bridge.sessions()
        let one = try #require(active.first { $0.id == first })
        #expect(one.phase == .running && !one.canSend && one.source == .hook)
        #expect(active.first { $0.id == second }?.phase == .unknown)
        #expect(one.quota == q)
        await #expect(throws: BridgeError.expired) { try await lab.bridge.send("No", to: one) }
        #expect(lab.read("delivery").isEmpty)
        await lab.finish()
    }

    @Test func closesWhileWaitingAndCoalesces() async throws {
        let lab = try Lab()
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
            try ClientProcess.run(hung.cli, ["app-server", "--stdio"], until: Deadline(0.15))
        }
        await hung.finish()

        let flood = try Lab()
        try flood.mark("flood")
        #expect(throws: BridgeError.invalidSnapshot) {
            try ClientProcess.run(flood.cli, ["app-server", "--stdio"], until: Deadline(3))
        }
        await flood.finish()
    }

    @Test func onlyValidCodexHooksAreConsumedAndNeverGrantDelivery() async throws {
        let lab = try Lab(noCodex: true)
        _ = await lab.bridge.sessions()
        let now = Date().timeIntervalSince1970
        // Stale unrelated files are not ours to prune.
        try lab.hook("legacy-hook-\(first)", ["kind":"hook", "event":"UserPromptSubmit", "id":first, "at":1])
        try lab.hook("codex-hook-\(second)", ["kind":"status", "id":second, "at":now])
        try lab.hook("codex-hook-\(first)", ["kind":"hook", "event":"SessionStart", "id":first, "at":now,
                                             "canSend":true, "rateLimits":["primary":["usedPercent":5]]])
        let rows = await lab.bridge.sessions()
        #expect(rows.map(\.id) == [first])
        let row = try #require(rows.first)
        #expect(row.source == .hook && row.phase == .idle && !row.canSend && row.quota == nil)
        await #expect(throws: BridgeError.expired) { try await lab.bridge.send("fixture", to: row) }
        #expect(try await lab.bridge.refreshQuota(for: row) == nil)
        #expect(FileManager.default.fileExists(atPath: lab.state.appendingPathComponent("legacy-hook-\(first).json").path))
        await lab.finish()
    }
}
