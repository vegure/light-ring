import Foundation

/// A presence acknowledgement is deliberately not a request to redraw.
public enum SessionUpdate: Sendable {
    case snapshot([AgentSession], [String])
    case alive
}

/// Counts only. The verifier never needs identifiers, messages or balances.
public struct ObservationCounts: Sendable {
    public internal(set) var codexReads = 0
    public internal(set) var claudeLaunches = 0
    public internal(set) var serviceEvents = 0
    public internal(set) var fileEvents = 0
    public internal(set) var maintenanceReads = 0
    public internal(set) var pulses = 0
}

/// One lane per provider, owned exclusively by AgentBridge. A burst can
/// queue at most one follow-up read while this lane is busy.
final class SessionLane {
    var result: SessionList?
    var worker: Task<Void, Never>?
    var alarm: Task<Void, Never>?
    var dirty = false
    var force = false
    var retry = 1.0
    var reconcile = Date.distantPast

    func cancel() {
        worker?.cancel()
        alarm?.cancel()
    }

    func nextDeadline(for snapshot: SessionList, full: Bool, now: Date) -> Date {
        let busy = snapshot.rows.contains { [.running, .waitingUser, .approval, .waitingService].contains($0.phase) }
        if full {
            if snapshot.unavailable {
                reconcile = now + retry
                retry = min(30, retry * 2)
            } else {
                retry = 1
                reconcile = now + (busy ? 8 : 30)
            }
        } else if busy {
            reconcile = min(reconcile, now + 8)
        }
        var earliest = min(reconcile, snapshot.expires ?? .distantFuture)
        for row in snapshot.rows {
            if row.source == .hook { earliest = min(earliest, row.updatedAt + 45) }
            if row.provider == .codex, [.success, .stopped, .failed].contains(row.phase) {
                earliest = min(earliest, row.updatedAt + 8)
            }
            if let quota = row.quota {
                let ttl: TimeInterval = row.provider == .codex ? 90 : 600
                for date in [quota.observedAt + ttl, quota.short?.resetsAt, quota.weekly?.resetsAt] {
                    if let date, date > now { earliest = min(earliest, date) }
                }
            }
        }
        return earliest
    }
}
