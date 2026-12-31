import Foundation
import Darwin

/// Opt-in Hooks and Mods only write small, filtered metadata records here.
/// Commands use a short-lived private FIFO: no transcript or spool file.
struct BridgeFolder: Sendable {
    private final class Lifetime: @unchecked Sendable {
        let lock = NSLock()
        var ended = false
        var held = false
        var feed = UUID()
    }
    private let lifetime = Lifetime()
    let url: URL
    let generation: UUID
    let connectedAt: Date
    let observeOnly: Bool
    let monitoring: Bool
    var allowsDelivery: Bool { !observeOnly && !monitoring }
    var feedGeneration: UUID { lifetime.lock.withLock { lifetime.feed } }

    func invalidateFeed() {
        lifetime.lock.withLock { lifetime.feed = UUID() }
    }

    /// The bridge owns this capability, even when provider queues use separate
    /// folder instances. Reset/stop and the irreversible operation serialize
    /// locally. The directory lock excludes a cooperating peer's takeover.
    final class DeliveryPermit: @unchecked Sendable {
        private let owner: BridgeFolder
        private let feed: UUID
        private var used = false // guarded by owner.lifetime.lock

        init(owner: BridgeFolder, feed: UUID) {
            self.owner = owner
            self.feed = feed
        }

        private func validateLocked() throws {
            guard !owner.lifetime.ended else { throw BridgeError.disconnected }
            guard owner.allowsDelivery, owner.lifetime.held, owner.lifetime.feed == feed,
                  !used else { throw BridgeError.expired }
        }

        func check() throws {
            try owner.lifetime.lock.withLock { try validateLocked() }
        }

        /// Never wait for a receiver, process exit or CLI response under either lock.
        func commit(until deadline: Deadline, _ submit: () throws -> Void) throws {
            try owner.lifetime.lock.withLock {
                try validateLocked()
                try owner.withOwnerLock(readOnly: true) { _, owned, fresh, _ in
                    guard owned && fresh else { throw BridgeError.expired }
                    try deadline.check()
                    used = true
                    try submit()
                }
            }
        }
    }

    private var pulseData: Data {
        Data(((monitoring ? "observe:" : "") + generation.uuidString).utf8)
    }
    private var files: FileManager { .default }

    private var privateDirectory: Bool {
        var info = stat()
        return lstat(url.path, &info) == 0 && (info.st_mode & S_IFMT) == S_IFDIR &&
            info.st_uid == getuid() && info.st_mode & 0o077 == 0
    }

    // The heartbeat also controls the Mod's capabilities. A second instance
    // must never upgrade or downgrade an active observer in another window.
    private func withOwnerLock(readOnly: Bool = false, _ operation: (URL, Bool, Bool, Int32?) throws -> Void) throws {
        let directory = open(url.path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)
        guard directory >= 0 else { throw BridgeError.unavailable }
        defer { Darwin.close(directory) }
        let mode = readOnly ? LOCK_SH : LOCK_EX
        guard privateDirectory else { throw BridgeError.unavailable }
        var retries = 10
        while flock(directory, mode | LOCK_NB) != 0 {
            guard errno == EWOULDBLOCK, retries > 0 else { throw BridgeError.unavailable }
            retries -= 1
            usleep(1_000)
        }
        let file = url.appendingPathComponent("active")
        let fd = open(file.path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)
        if fd < 0 {
            guard errno == ENOENT else { throw BridgeError.unavailable }
            return try operation(file, false, false, nil)
        }
        defer { Darwin.close(fd) }
        var info = stat()
        guard fstat(fd, &info) == 0, info.st_mode & S_IFMT == S_IFREG, info.st_uid == getuid()
        else { throw BridgeError.unavailable }
        var data = [UInt8](repeating: 0, count: 45)
        let n = Darwin.read(fd, &data, data.count)
        guard n >= 0 else { throw BridgeError.unavailable }
        let time = Double(info.st_mtimespec.tv_sec) + Double(info.st_mtimespec.tv_nsec) / 1e9
        let owned = Data(data.prefix(n)) == pulseData
        let age = Date().timeIntervalSince1970 - time
        // Match the Mod's -2 < age < 12 for our own lease. A peer's future
        // timestamp is still reserved: clock skew never licenses a takeover.
        try operation(file, owned, age < 12 && (!owned || age > -2), fd)
    }

    /// True only for uninterrupted ownership. A confirmed send may renew a
    /// current heartbeat, but cannot reclaim a missing or expired one.
    @discardableResult
    func pulse(requireCurrent: Bool = false) throws -> Bool {
        guard !requireCurrent || allowsDelivery else { throw BridgeError.rejected }
        guard !observeOnly else { return false }
        lifetime.lock.lock()
        var renewed = false
        var continued = false
        defer {
            if lifetime.held != renewed || (renewed && !continued) { lifetime.feed = UUID() }
            lifetime.held = renewed
            lifetime.lock.unlock()
        }
        guard !lifetime.ended else { throw BridgeError.disconnected }
        if !files.fileExists(atPath: url.path) {
            guard !requireCurrent else { throw BridgeError.expired }
            try files.createDirectory(at: url, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        }
        try withOwnerLock { file, owned, fresh, fd in
            continued = owned && fresh
            guard !requireCurrent || continued else { throw BridgeError.expired }
            guard owned || !fresh else { throw BridgeError.unavailable }
            if owned, let fd {
                // Renew the locked inode in place. No rename or directory
                // mutation on each heartbeat, and no write through a symlink.
                guard futimes(fd, nil) == 0 else { throw BridgeError.unavailable }
            } else {
                try pulseData.write(to: file, options: .atomic)
            }
        }
        renewed = true
        return continued
    }

    func stop() {
        guard !observeOnly else { return }
        lifetime.lock.lock()
        defer { lifetime.lock.unlock() }
        lifetime.ended = true
        lifetime.held = false
        lifetime.feed = UUID()
        try? withOwnerLock { file, owned, _, _ in
            if owned { try files.removeItem(at: file) }
        }
    }

    func hasCurrentPulse() -> Bool {
        guard !observeOnly else { return false }
        var current = false
        try? withOwnerLock(readOnly: true) { _, owned, fresh, _ in current = owned && fresh }
        return current
    }

    struct Record {
        let session: AgentSession
        let kind: String
        let lease: String?
        let quotaAt: Date?
        let invalidatedAt: Date?
        var turn: String? = nil
        var beganAt: Date? = nil
    }

    func records(for provider: Provider, now: Date, only sessions: Set<String>? = nil) -> [Record] {
        guard privateDirectory, observeOnly || hasCurrentPulse(),
              let names = try? files.contentsOfDirectory(atPath: url.path) else { return [] }
        var rows = [Record]()
        let allowed = sessions.map { ids in Set(ids.map { "\(provider.rawValue)-hook-\($0).json" }) }
        for name in names.filter({ $0.hasPrefix(provider.rawValue + "-") && $0.hasSuffix(".json")
            && (allowed?.contains($0) ?? true) }).prefix(512) {
            if monitoring && name.hasPrefix("claude-status-") { continue }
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
            let turn = provider == .codex ? Snapshot.uuid(row["turn"]) : nil
            let began = Snapshot.number(row["beganAt"]).flatMap { start -> Date? in
                guard turn != nil, start > 0, start <= at else { return nil }
                return Date(timeIntervalSince1970: start)
            }
            let lease: String?
            var phase = AgentPhase.unknown
            if kind == "mod", provider == .claude {
                lease = Snapshot.uuid(row["lease"])
                phase = Snapshot.claudePhase(row)
            } else {
                lease = nil
                if kind == "hook" {
                    switch row["event"] as? String {
                    case "SessionStart": phase = .idle
                    case "Stop": phase = provider == .codex ? .success : .idle
                    case "StopFailure": phase = .failed
                    case "Interrupt": phase = .stopped
                    case "UserPromptSubmit", "PreToolUse", "PostToolUse": phase = .running
                    case "PermissionRequest": phase = .approval
                    default: continue
                    }
                    // A turn ending is a short indication, never a permanent
                    // state or an assertion that the user's task was correct.
                    if provider == .codex, [.stopped, .success, .failed].contains(phase),
                       age > 8 || began.map({ observeOnly || $0 >= connectedAt }) != true {
                        phase = .idle
                    }
                }
            }
            let observed = Snapshot.number(row["quotaAt"]).flatMap { time -> Date? in
                guard !monitoring, provider == .claude, kind != "hook", time > 0, time <= at + 2,
                      let windows = row["rate_limits"] as? Object,
                      windows["five_hour"] != nil || windows["seven_day"] != nil else { return nil }
                return Date(timeIntervalSince1970: time)
            }
            let quota = monitoring ? nil : observed.flatMap { Snapshot.quota(row, provider: .claude, observed: $0, now: now) }
            let permitted = (row["canSend"] as? NSNumber).map {
                CFGetTypeID($0) == CFBooleanGetTypeID() && $0.boolValue
            } ?? false
            var session = AgentSession(id: id, provider: provider,
                                       label: Snapshot.label(row["folder"], fallback: provider.rawValue.capitalized),
                                       phase: phase, updatedAt: date, quota: quota,
                                       canSend: allowsDelivery && lease != nil && phase == .idle && permitted)
            session.source = kind == "mod" ? .mod : .hook
            rows.append(Record(session: session, kind: kind, lease: lease,
                               quotaAt: observed, invalidatedAt: cleared,
                               turn: turn, beganAt: began))
        }
        return rows.sorted { $0.session.updatedAt > $1.session.updatedAt }
    }

    func deliver(_ text: String, id: String, lease: String, deadline: Deadline, permit: DeliveryPermit) throws {
        guard allowsDelivery, privateDirectory, Snapshot.uuid(id) == id,
              Snapshot.uuid(lease) == lease else { throw BridgeError.expired }
        let path = url.appendingPathComponent("send-\(id)-\(lease)").path
        guard mkfifo(path, 0o600) == 0 else { throw BridgeError.unavailable }
        defer { unlink(path) }
        while true {
            try deadline.check()
            try permit.check()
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
            try permit.commit(until: deadline) {
                let count = payload.withUnsafeBytes { Darwin.write(fd, $0.baseAddress!, $0.count) }
                if count != payload.count { throw BridgeError.unknownDelivery }
            }
            return
        }
    }
}
