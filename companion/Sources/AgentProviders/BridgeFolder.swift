import Foundation
import Darwin

/// Opt-in Codex Hooks publish small, filtered metadata records here.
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

    /// The bridge owns this capability, even though Codex uses a separate
    /// folder instance. Reset/stop and the irreversible operation serialize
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

        /// Never wait for process exit or a CLI response under either lock.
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

    // The heartbeat gates delivery. A second instance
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
        // Require -2 < age < 12 for our own lease. A peer's future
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
        let turn: String?
        let beganAt: Date?
    }

    func records(now: Date, only sessions: Set<String>? = nil) -> [Record] {
        guard privateDirectory, observeOnly || hasCurrentPulse() else { return [] }
        let names: [String]
        if let sessions {
            names = sessions.map { "codex-hook-\($0).json" }
        } else {
            names = (try? files.contentsOfDirectory(atPath: url.path)) ?? []
        }
        var rows = [Record]()
        for name in names.lazy.filter({ $0.hasPrefix("codex-hook-") && $0.hasSuffix(".json") }).prefix(512) {
            let file = url.appendingPathComponent(name)
            let fd = open(file.path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)
            guard fd >= 0 else { continue }
            defer { Darwin.close(fd) }
            var info = stat()
            guard fstat(fd, &info) == 0, info.st_mode & S_IFMT == S_IFREG, info.st_uid == getuid(),
                  info.st_size <= 4096, info.st_size > 0 else { continue }
            var data = [UInt8](repeating: 0, count: Int(info.st_size))
            guard Darwin.read(fd, &data, data.count) == info.st_size,
                  let row = (try? JSONSerialization.jsonObject(with: Data(data))) as? Object,
                  let id = Snapshot.uuid(row["id"]), row["kind"] as? String == "hook",
                  name == "codex-hook-\(id).json",
                  let at = Snapshot.number(row["at"]) else { continue }
            let age = now.timeIntervalSince1970 - at
            if age > 3600 {
                if !observeOnly { try? files.removeItem(at: file) }
                continue
            }
            guard (-2...45).contains(age), observeOnly || at >= connectedAt.timeIntervalSince1970 else { continue }
            let date = Date(timeIntervalSince1970: at)
            let turn = Snapshot.uuid(row["turn"])
            let began = Snapshot.number(row["beganAt"]).flatMap { start -> Date? in
                guard turn != nil, start > 0, start <= at else { return nil }
                return Date(timeIntervalSince1970: start)
            }
            var phase: AgentPhase
            switch row["event"] as? String {
            case "SessionStart": phase = .idle
            case "Stop": phase = .success
            case "StopFailure": phase = .failed
            case "Interrupt": phase = .stopped
            case "UserPromptSubmit", "PreToolUse", "PostToolUse": phase = .running
            case "PermissionRequest": phase = .approval
            default: continue
            }
            // Display only recent, tagged endings observed during this connection.
            if [.stopped, .success, .failed].contains(phase),
               age > 8 || began.map({ observeOnly || $0 >= connectedAt }) != true {
                phase = .idle
            }
            // Hook metadata never grants delivery or supplies account limits.
            var session = AgentSession(id: id, provider: .codex,
                                       label: Snapshot.label(row["folder"], fallback: "Codex"),
                                       phase: phase, updatedAt: date)
            session.source = .hook
            rows.append(Record(session: session, turn: turn, beganAt: began))
        }
        return rows.sorted { $0.session.updatedAt > $1.session.updatedAt }
    }
}
