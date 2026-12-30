import Foundation
import Darwin

/// Opt-in Hooks and Mods only write small, filtered metadata records here.
/// Commands use a short-lived private FIFO: no transcript or spool file.
struct BridgeFolder: Sendable {
    let url: URL
    let generation: UUID
    let connectedAt: Date
    let observeOnly: Bool
    private var files: FileManager { .default }

    private var privateDirectory: Bool {
        var info = stat()
        return lstat(url.path, &info) == 0 && (info.st_mode & S_IFMT) == S_IFDIR &&
            info.st_uid == getuid() && info.st_mode & 0o077 == 0
    }

    func pulse() throws {
        guard !observeOnly else { return }
        if !files.fileExists(atPath: url.path) {
            try files.createDirectory(at: url, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        }
        guard privateDirectory else { throw BridgeError.unavailable }
        let file = url.appendingPathComponent("active")
        try Data(generation.uuidString.utf8).write(to: file, options: .atomic)
    }

    func stop() {
        guard !observeOnly else { return }
        let file = url.appendingPathComponent("active")
        guard privateDirectory else { return }
        let fd = open(file.path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK)
        guard fd >= 0 else { return }
        defer { Darwin.close(fd) }
        var data = [UInt8](repeating: 0, count: 36)
        guard Darwin.read(fd, &data, data.count) == 36,
              String(decoding: data, as: UTF8.self) == generation.uuidString else { return }
        try? files.removeItem(at: file)
    }

    struct Record {
        let session: AgentSession
        let kind: String
        let lease: String?
        let quotaAt: Date?
        let invalidatedAt: Date?
    }

    func records(for provider: Provider, now: Date) -> [Record] {
        guard privateDirectory, let names = try? files.contentsOfDirectory(atPath: url.path) else { return [] }
        var rows = [Record]()
        for name in names.filter({ $0.hasPrefix(provider.rawValue + "-") && $0.hasSuffix(".json") }).prefix(512) {
            let file = url.appendingPathComponent(name)
            let fd = open(file.path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK)
            guard fd >= 0 else { continue }
            defer { Darwin.close(fd) }
            var info = stat()
            guard fstat(fd, &info) == 0, info.st_mode & S_IFMT == S_IFREG, info.st_uid == getuid(),
                  info.st_size <= 4096, info.st_size > 0 else { continue }
            var data = [UInt8](repeating: 0, count: Int(info.st_size))
            guard Darwin.read(fd, &data, data.count) == info.st_size,
                  let row = (try? JSONSerialization.jsonObject(with: Data(data))) as? Object,
                  let id = Snapshot.uuid(row["id"]), let kind = row["kind"] as? String,
                  ["mod", "hook", "status", "reset"].contains(kind),
                  name == "\(provider.rawValue)-\(kind)-\(id).json",
                  let at = Snapshot.number(row["at"]) else { continue }
            let age = now.timeIntervalSince1970 - at
            if age > 3600 {
                if !observeOnly { try? files.removeItem(at: file) }
                continue
            }
            guard age >= -2, age <= 600 else { continue }
            let cleared = Snapshot.number(row["invalidatedAt"]).flatMap { time -> Date? in
                guard provider == .claude, time <= at + 2 else { return nil }
                return Date(timeIntervalSince1970: time)
            }
            let active = (observeOnly || at >= connectedAt.timeIntervalSince1970) &&
                age <= (kind == "mod" ? 8 : kind == "hook" ? 45 : 600)
            // The login boundary must outlive the short Mod liveness lease.
            if !active || kind == "reset" {
                if let cleared {
                    let tombstone = AgentSession(id: id, provider: provider, label: "", phase: .unknown)
                    rows.append(Record(session: tombstone, kind: "reset", lease: nil,
                                       quotaAt: nil, invalidatedAt: cleared))
                }
                continue
            }
            let date = Date(timeIntervalSince1970: at)
            let lease: String?
            var phase = AgentPhase.unknown
            if kind == "mod", provider == .claude {
                lease = Snapshot.uuid(row["lease"])
                phase = Snapshot.claudePhase(row)
            } else {
                lease = nil
                if kind == "hook" {
                    switch row["event"] as? String {
                    case "SessionStart", "Stop": phase = .idle
                    case "StopFailure": phase = .failed
                    case "Interrupt": phase = .stopped
                    case "UserPromptSubmit", "PreToolUse", "PostToolUse": phase = .running
                    case "PermissionRequest": phase = .approval
                    default: continue
                    }
                }
            }
            let observed = Snapshot.number(row["quotaAt"]).flatMap { time -> Date? in
                guard provider == .claude, kind != "hook", time > 0, time <= at + 2,
                      let windows = row["rate_limits"] as? Object,
                      windows["five_hour"] != nil || windows["seven_day"] != nil else { return nil }
                return Date(timeIntervalSince1970: time)
            }
            let quota = observed.flatMap { Snapshot.quota(row, provider: .claude, observed: $0, now: now) }
            let session = AgentSession(id: id, provider: provider,
                                       label: Snapshot.label(row["folder"], fallback: provider.rawValue.capitalized),
                                       phase: phase, updatedAt: date, quota: quota, canSend: lease != nil && phase == .idle)
            rows.append(Record(session: session, kind: kind, lease: lease,
                               quotaAt: observed, invalidatedAt: cleared))
        }
        return rows.sorted { $0.session.updatedAt > $1.session.updatedAt }
    }

    func deliver(_ text: String, id: String, lease: String, deadline: Deadline) throws {
        guard !observeOnly, privateDirectory, Snapshot.uuid(id) == id,
              Snapshot.uuid(lease) == lease else { throw BridgeError.expired }
        let path = url.appendingPathComponent("send-\(id)-\(lease)").path
        guard mkfifo(path, 0o600) == 0 else { throw BridgeError.unavailable }
        defer { unlink(path) }
        while true {
            try deadline.check()
            let fd = open(path, O_WRONLY | O_NONBLOCK | O_NOFOLLOW)
            if fd == -1 {
                if errno != ENXIO { throw BridgeError.unavailable }
                usleep(40_000)
                continue
            }
            defer { Darwin.close(fd) }
            var info = stat()
            guard fstat(fd, &info) == 0, info.st_mode & S_IFMT == S_IFIFO, info.st_uid == getuid(),
                  fcntl(fd, F_SETNOSIGPIPE, 1) != -1 else { throw BridgeError.unavailable }
            try deadline.check()
            let payload = try JSONSerialization.data(withJSONObject: [
                "id": id, "lease": lease, "text": text, "expires": Date().timeIntervalSince1970 + 3
            ])
            guard payload.count <= 4096 else { throw BridgeError.rejected }
            let count = payload.withUnsafeBytes { Darwin.write(fd, $0.baseAddress!, $0.count) }
            if count != payload.count { throw BridgeError.unknownDelivery }
            return
        }
    }
}
