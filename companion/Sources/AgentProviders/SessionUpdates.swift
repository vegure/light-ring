import Foundation

/// A presence acknowledgement is deliberately not a request to redraw.
public enum SessionUpdate: Sendable {
    case snapshot([AgentSession], [String])
    case alive
}

/// Counts only. The verifier never needs identifiers, messages or balances.
public struct ObservationCounts: Sendable {
    public internal(set) var codexReads = 0
    public internal(set) var serviceEvents = 0
    public internal(set) var fileEvents = 0
    public internal(set) var maintenanceReads = 0
    public internal(set) var pulses = 0
}

/// AgentBridge owns this lane. A burst queues at most one follow-up
/// snapshot while a read is in progress.
final class SessionLane {
    var worker: Task<Void, Never>?
    var alarm: Task<Void, Never>?
    var dirty = false
    private var retry = 1.0

    func cancel() {
        worker?.cancel()
        worker = nil
        alarm?.cancel()
        alarm = nil
    }

    func nextDeadline(for snapshot: SessionList, now: Date) -> Date {
        let reconcile: Date
        if snapshot.unavailable {
            reconcile = now + retry
            retry = min(30, retry * 2)
        } else {
            retry = 1
            let busy = snapshot.rows.contains { [.running, .waitingUser, .approval, .waitingService].contains($0.phase) }
            reconcile = now + (busy ? 8 : 30)
        }
        var earliest = min(reconcile, snapshot.expires ?? .distantFuture)
        for row in snapshot.rows {
            if row.source == .hook { earliest = min(earliest, row.updatedAt + 45) }
            if [.success, .stopped, .failed].contains(row.phase) {
                earliest = min(earliest, row.updatedAt + 8)
            }
            if let quota = row.quota {
                for date in [quota.observedAt + Snapshot.quotaLifetime, quota.short?.resetsAt, quota.weekly?.resetsAt] {
                    if let date, date > now { earliest = min(earliest, date) }
                }
            }
        }
        return earliest
    }
}
