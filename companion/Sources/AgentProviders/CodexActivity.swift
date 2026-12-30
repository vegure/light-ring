import Foundation

/// One loaded root on one connection. A shared "idle" status by itself does
/// not distinguish a normal finish, cancellation and a dropped request.
struct CodexActivity {
    private var active = false
    private var turn: String?
    private var retired: String?
    private var sampled: Date
    private var notBefore: Date
    private var lastHook = Date.distantPast
    private var closed: Date?
    private var result: (phase: AgentPhase, at: Date)?
    var endedAt: Date? { result?.at }

    init(since: Date) {
        sampled = since
        notBefore = since
    }

    mutating func display(_ phase: AgentPhase, sawActivity: Bool, hook: BridgeFolder.Record?,
                          now: Date) -> AgentPhase {
        defer { sampled = now }
        let busy = phase == .running || phase == .waitingUser || phase == .approval
        guard now >= sampled, busy || phase == .idle else {
            self = Self(since: now)
            return phase
        }
        if (busy || sawActivity) && !active {
            active = true
            // Bound each turn by the last quiet sample on this connection.
            // A reconnect cannot promote an earlier session's last Stop.
            notBefore = sampled
            retired = turn ?? retired
            turn = nil
            closed = nil
            result = nil
        }
        // Turn-scoped Hooks may arrive just before or just after the idle
        // snapshot. Never let stale records from a previous turn win.
        if let hook, hook.session.updatedAt <= now, hook.session.updatedAt > lastHook, let marker = hook.turn,
           marker != retired, let began = hook.beganAt, began >= notBefore,
           began <= hook.session.updatedAt {
            let event = hook.session
            lastHook = event.updatedAt
            let withinTurn = active || closed.map { now.timeIntervalSince($0) < 3 } == true
            if event.phase == .running || event.phase == .approval {
                if active {
                    turn = marker
                    result = nil
                }
            } else if withinTurn, [.success, .failed, .stopped].contains(event.phase),
                      turn == nil || marker == turn, result == nil || (result?.phase == .success && event.phase == .stopped) {
                turn = marker
                result = (event.phase, event.updatedAt)
            }
        }
        if busy { return phase }
        if active {
            active = false
            closed = now
        }
        if let result, (-2...8).contains(now.timeIntervalSince(result.at)) {
            return result.phase
        }
        return .idle
    }
}
