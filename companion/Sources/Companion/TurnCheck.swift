import AgentProviders
import Darwin
import Foundation
import RingCore

/// Read-only observer of two fresh Codex threads on a dedicated local socket.
/// The separate controller starts the turns and interrupts B at approval.
@MainActor
enum TurnCheck {
    struct Targets {
        let a: UUID
        let b: UUID

        init?(_ line: String) {
            let parts = line.components(separatedBy: " ")
            guard parts.count == 2, let a = UUID(uuidString: parts[0]),
                  let b = UUID(uuidString: parts[1]), a != b else { return nil }
            self.a = a
            self.b = b
        }

        // Bound both time and size, even if the writer stalls mid-identifier.
        // Read before opening the bridge or acquiring the observer heartbeat.
        static func readFromPipe() -> Targets? {
            guard isatty(STDIN_FILENO) == 0 else { return nil }
            var fd = pollfd(fd: STDIN_FILENO, events: Int16(POLLIN), revents: 0)
            let deadline = ProcessInfo.processInfo.systemUptime + 10
            var bytes = [UInt8]()
            while bytes.count < 74 {
                let left = deadline - ProcessInfo.processInfo.systemUptime
                var byte: UInt8 = 0
                guard left > 0, poll(&fd, 1, Int32(left * 1000)) > 0,
                      Darwin.read(STDIN_FILENO, &byte, 1) == 1 else { return nil }
                if byte == 10 { return Targets(String(decoding: bytes, as: UTF8.self)) }
                bytes.append(byte)
            }
            return nil
        }

        func match(_ rows: [AgentSession], binding: UUID?) -> (AgentSession, AgentSession)? {
            guard rows.count == 2, rows.allSatisfy({ $0.provider == .codex && $0.source == .shared && !$0.canSend }),
                  let first = rows.first(where: { UUID(uuidString: $0.id) == a }),
                  let second = rows.first(where: { UUID(uuidString: $0.id) == b }),
                  let current = first.binding, second.binding == current,
                  binding == nil || binding == current else { return nil }
            return (first, second)
        }
    }

    // Check location, hue, timing and dark gaps after the C engine's current
    // limiter. A nonempty frame alone cannot distinguish the five animations.
    static func validPixels(_ frame: RingSnapshot, phase: AgentPhase, cap: UInt32) -> Bool {
        guard frame.packet[1] == 1, frame.packet[2] == phase.rawValue, frame.packet[3] == 0 else { return false }
        func matches(_ ms: UInt32, _ lit: [Int], _ hue: (UInt8, UInt8, UInt8) -> Bool) -> Bool {
            let rgb = RingRenderer.rgb(frame, milliseconds: ms, cap: cap)
            guard rgb.count == 228 else { return false }
            let indices = (0..<76).filter { i in rgb[3*i] | rgb[3*i+1] | rgb[3*i+2] != 0 }
            return indices == lit && indices.allSatisfy { i in hue(rgb[3*i], rgb[3*i+1], rgb[3*i+2]) }
        }
        switch phase {
        case .idle:
            return matches(150, [42]) { $0 == 0 && $1 > 0 && $2 > $1 }
        case .running:
            // At 0 and 350 ms the brightest point moves by one quarter turn.
            for (ms, peak) in [(UInt32(0), 42), (350, 36)] {
                let lit = (-2...2).map { 36 + (peak - 36 + $0 + 24) % 24 }.sorted()
                let rgb = RingRenderer.rgb(frame, milliseconds: ms, cap: cap)
                guard matches(ms, lit, { $0 < $1 && $1 < $2 }),
                      lit.allSatisfy({ $0 == peak || rgb[3*$0+2] < rgb[3*peak+2] }) else { return false }
            }
            return true
        case .approval:
            let dots = Array(stride(from: 2, to: 36, by: 3))
            let amber: (UInt8, UInt8, UInt8) -> Bool = { $0 > $1 && $1 > 0 && $2 == 0 }
            return matches(150, dots, amber) && matches(230, [], amber)
                && matches(350, dots, amber) && matches(520, [], amber)
        case .success:
            let green: (UInt8, UInt8, UInt8) -> Bool = { $1 > $2 && $2 > $0 }
            return matches(150, Array(60..<76), green) && matches(650, Array(36..<60), green)
                && matches(1150, Array(0..<36), green)
        case .stopped:
            return matches(150, [60, 68]) { $0 > $1 && $1 > $2 && $2 > 0 }
        default:
            return false
        }
    }

    private static func check(_ m: Console, _ target: AgentSession, step: Step? = nil) -> Bool {
        let bytes = (0..<4).map { UInt8(truncatingIfNeeded: m.shelf.token >> (8 * $0)) }
        guard m.selected?.key == target.key, m.frame.packet[4...7].elementsEqual(bytes),
              validPixels(m.frame, phase: target.phase, cap: m.cap) else { return false }
        // Separate first validated LED frame from the much slower offscreen
        // bitmap capture and any subsequent round-trip checks.
        if let step { LiveCheck.log("turns frame " + step.rawValue) }
        return LiveCheck.stage(m, target)
    }

    private static func roundTrip(_ m: Console, from: AgentSession, via: AgentSession) -> Bool {
        guard m.selected?.key == from.key else { return false }
        for row in [via, from] {
            let old = m.shelf.token
            m.next()
            guard m.shelf.token != old, check(m, row) else { return false }
        }
        return true
    }

    enum Step: String, CaseIterable {
        case runA = "A running", success = "A success"
        case runB = "B running", approval = "B approval", stopped = "B stopped"
    }

    static func run(_ m: Console, targets: Targets) async -> Bool {
        // Observe the same snapshots as the panel, with no sampling timer.
        let (updates, signal) = AsyncStream<Void>.makeStream(bufferingPolicy: .bufferingNewest(1))
        m.didAcceptSnapshot = { signal.yield(()) }
        signal.yield(())
        let timeout = Task {
            do { try await Task.sleep(for: .seconds(300)) } catch { return }
            signal.finish()
        }
        defer {
            m.didAcceptSnapshot = nil
            timeout.cancel()
            signal.finish()
        }
        var binding: UUID?
        var seen = [Step]()
        var followingB = false
        var aReturnedIdle = false
        var switches = 0
        for await _ in updates {
            let rows = m.shelf.sessions
            // Both target roots must already be present before this observer
            // starts. Fail on a mismatched socket after the first snapshot.
            if binding == nil && rows.isEmpty && m.diagnostics.isEmpty { continue }
            guard let (a, b) = targets.match(rows, binding: binding) else {
                LiveCheck.log("turns target or binding mismatch")
                return false
            }
            if binding == nil {
                guard a.phase == .idle, b.phase == .idle else { return false }
                binding = a.binding
                m.select(a.key)
                guard check(m, a), roundTrip(m, from: a, via: b) else {
                    LiveCheck.log("turns initial switch mismatch")
                    return false
                }
                switches += 2
                LiveCheck.log("turns ready")
                continue
            }
            let step: Step
            let target: AgentSession
            if !seen.contains(.success) {
                guard b.phase == .idle, m.selected?.key == a.key else { return false }
                target = a
                switch a.phase {
                case .idle: continue
                case .running: step = .runA
                case .success: step = .success
                default: LiveCheck.log("turns A unexpected phase"); return false
                }
            } else {
                guard a.phase == .idle || a.phase == .success else { return false }
                if a.phase == .idle { aReturnedIdle = true }
                if aReturnedIdle && a.phase == .success {
                    LiveCheck.log("turns stale A completion")
                    return false
                }
                target = b
                switch b.phase {
                case .idle: continue
                case .running: step = .runB
                case .approval: step = .approval
                case .stopped: step = .stopped
                default: LiveCheck.log("turns B unexpected phase"); return false
                }
            }
            // Never hide a lost selection by reselecting after each update.
            guard m.selected?.key == (followingB ? b.key : a.key) else {
                LiveCheck.log("turns selection lost")
                return false
            }
            if seen.last == step { continue }
            if seen.contains(step) {
                LiveCheck.log("turns phase regressed")
                return false
            }
            if target.key == b.key && !followingB {
                m.select(b.key)
                followingB = true
            }
            guard check(m, target, step: step) else { LiveCheck.log("turns phase render mismatch"); return false }
            if step == .approval || step == .stopped {
                guard roundTrip(m, from: b, via: a) else { LiveCheck.log("turns switch mismatch"); return false }
                switches += 2
            }
            seen.append(step)
            LiveCheck.log("turns " + step.rawValue)
            if step == .stopped { break }
        }
        let missing = Step.allCases.filter { !seen.contains($0) }.map(\.rawValue)
        LiveCheck.log("turns switches=\(switches) missing=" + (missing.isEmpty ? "none" : missing.joined(separator: ",")))
        if missing.isEmpty && seen != Step.allCases { LiveCheck.log("turns phase order mismatch") }
        return seen == Step.allCases && switches == 6
    }
}
