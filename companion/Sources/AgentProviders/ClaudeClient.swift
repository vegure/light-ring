import Foundation

/// The cache and one-shot calls are confined to the same CLI queue.
final class ClaudeClient: @unchecked Sendable {
    private let queue = SerialCLI(.claude)
    private let executable: URL?
    private let folder: BridgeFolder
    private var lastCLI: [String: AgentSession]?

    init(_ config: ClientConfig) {
        executable = config.claude
        folder = config.folder
    }

    func shutdown() async { await queue.close() }

    private func list(_ deadline: Deadline) throws -> [String: AgentSession] {
        guard let executable else { throw BridgeError.unavailable }
        let data = try ClientProcess.run(executable, ["agents", "--json", "--all"], until: deadline)
        guard let items = (try? JSONSerialization.jsonObject(with: data)) as? [Object] else {
            throw BridgeError.invalidSnapshot
        }
        var rows = [String: AgentSession]()
        for item in items.prefix(256) {
            // Ended background jobs persist in --all. They cannot own an active voice binding.
            if item["status"] == nil, ["done", "stopped", "failed"].contains(item["state"] as? String ?? "") {
                continue
            }
            guard var row = Snapshot.claude(item, now: Date()) else { continue }
            if rows[row.id] != nil { row.phase = .unknown }
            rows[row.id] = row
        }
        return rows
    }

    /// A more recent empty heartbeat cannot mask a valid statusLine, and a
    /// known reset cannot be filled with an older copy from the other source.
    private func quota(in records: [BridgeFolder.Record]) -> Quota? {
        let cutoff = records.compactMap(\.invalidatedAt).max() ?? .distantPast
        let reports = records.filter { ($0.quotaAt ?? .distantPast) > cutoff }
        return reports.max {
            ($0.quotaAt ?? .distantPast) < ($1.quotaAt ?? .distantPast)
        }?.session.quota
    }

    private func snapshot(_ deadline: Deadline, localOnly: Bool = false) -> (SessionList, [String: String]) {
        // An atomic Mod heartbeat does not warrant starting another process.
        // Discovery and pre-delivery checks still require a fresh CLI result.
        if !localOnly { lastCLI = try? list(deadline) }
        let active = lastCLI
        var rows = active ?? [:]
        let local = folder.records(for: .claude, now: Date())
        let grouped = Dictionary(grouping: local, by: { $0.session.id })
        var leases = [String: String]()
        for entry in local where entry.kind == "hook" {
            let id = entry.session.id
            if rows[id] == nil || (localOnly && rows[id]?.phase != .approval &&
                entry.session.updatedAt > (rows[id]?.updatedAt ?? .distantPast)) {
                rows[id] = entry.session
            }
        }
        for entry in local where entry.kind == "mod" {
            let id = entry.session.id
            var row = rows[id] ?? entry.session
            // Either source can veto submission. A live CLI permission request wins.
            if active?[id] == nil || entry.session.phase == .approval ||
                (row.phase == .idle || row.phase == .unknown) && entry.session.phase != .unknown {
                row.phase = entry.session.phase
                row.source = .mod
                row.updatedAt = entry.session.updatedAt
            }
            if let hook = grouped[id]?.first(where: { $0.kind == "hook" }),
               hook.session.updatedAt >= entry.session.updatedAt, hook.session.phase != .idle,
               row.phase != .approval {
                row.phase = hook.session.phase
                row.source = .hook
                row.updatedAt = hook.session.updatedAt
            }
            row.canSend = row.phase == .idle && entry.session.canSend
            row.binding = entry.lease.flatMap(UUID.init(uuidString:))
            if row.canSend { leases[id] = entry.lease }
            rows[id] = row
        }
        for (id, records) in grouped {
            rows[id]?.quota = quota(in: records)
        }
        let detail = active != nil ? "Claude · 本机 CLI" :
            (executable == nil ? "Claude · 未找到 CLI" : "Claude · 本机会话查询不可用")
        let mods = local.filter { $0.kind == "mod" }.count
        let note = mods > 0 ? "Claude · Mod 已连接 \(mods) 个会话" : detail
        let expiry = local.compactMap { item -> Date? in
            switch item.kind {
            case "mod": return item.session.updatedAt + 8
            case "hook": return item.session.updatedAt + 45
            default: return nil
            }
        }.min()
        return (SessionList(rows: Array(rows.values), diagnostic: note, expires: expiry), leases)
    }

    func sessions(localOnly: Bool = false) async -> SessionList {
        (try? await queue.perform { [self] deadline in snapshot(deadline, localOnly: localOnly).0 }) ??
            SessionList(rows: [], diagnostic: "Claude · 已断开")
    }

    func quota(for session: AgentSession) async throws -> Quota? {
        try await queue.perform { [self] _ in
            let records = folder.records(for: .claude, now: Date()).filter { $0.session.id == session.id }
            let lease = records.first { $0.kind == "mod" }?.lease.flatMap(UUID.init(uuidString:))
            guard lease == session.binding else { throw BridgeError.expired }
            return quota(in: records)
        }
    }

    func send(_ text: String, to session: AgentSession, permit: BridgeFolder.DeliveryPermit) async throws {
        try await queue.perform({ [self] deadline in
            try permit.check()
            let (list, leases) = snapshot(deadline.limited(to: 2))
            guard let lease = leases[session.id], session.binding?.uuidString.lowercased() == lease,
                  session.phase == .idle,
                  list.rows.contains(where: { $0.id == session.id && $0.canSend }) else { throw BridgeError.expired }
            try folder.deliver(text, id: session.id, lease: lease, deadline: deadline, permit: permit)
        }, seconds: 6)
    }
}
