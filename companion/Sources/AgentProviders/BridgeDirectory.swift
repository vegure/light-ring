import Darwin
import Foundation

/// Hooks and Mods publish by atomic replacement. Watch their directory, not
/// individual inodes. An observer heartbeat is never itself a provider event.
final class BridgeDirectory: @unchecked Sendable {
    enum Change: Sendable { case provider(Provider), detached }

    private struct Stamp: Equatable {
        let inode: ino_t
        let seconds: Int
        let nanoseconds: Int
    }

    private let source: DispatchSourceFileSystemObject
    private let root: URL
    private let targets: Set<String>?
    private let monitoring: Bool
    private let send: @Sendable (Change) -> Void
    // Used only on the dispatch source's serial queue after activation.
    private var files = [String: Stamp]()

    init?(_ folder: BridgeFolder, targets: Set<String>?, send: @escaping @Sendable (Change) -> Void) {
        root = folder.url
        monitoring = folder.monitoring
        self.targets = targets.map { Set($0.map { "codex-hook-\($0).json" }) }
        self.send = send
        let fd = open(root.path, O_EVTONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)
        guard fd >= 0 else { return nil }
        guard Self.owns(root, fd) else { Darwin.close(fd); return nil }
        let queue = DispatchQueue(label: "LightRing.BridgeDirectory", qos: .utility)
        source = DispatchSource.makeFileSystemObjectSource(
            fileDescriptor: fd, eventMask: [.write, .delete, .rename, .revoke, .attrib], queue: queue
        )
        source.setCancelHandler { Darwin.close(fd) }
        // Registration is asynchronous. Compare once after it completes to
        // catch a replacement between the baseline and the first kernel event.
        files = scan()
        source.setRegistrationHandler { [weak self] in self?.inspect(fd) }
        source.setEventHandler { [weak self] in self?.inspect(fd) }
        source.activate()
    }

    func cancel() { source.cancel() }
    deinit { cancel() }

    private static func owns(_ root: URL, _ fd: Int32) -> Bool {
        var path = stat(), watched = stat()
        return fstat(fd, &watched) == 0 && lstat(root.path, &path) == 0 &&
            path.st_dev == watched.st_dev && path.st_ino == watched.st_ino &&
            path.st_mode & S_IFMT == S_IFDIR && path.st_mode & 0o077 == 0 && path.st_uid == getuid()
    }

    private func scan() -> [String: Stamp] {
        let names = targets.map(Array.init) ?? ((try? FileManager.default.contentsOfDirectory(atPath: root.path)) ?? [])
        var result = [String: Stamp]()
        for name in names where name.hasSuffix(".json") {
            guard name.hasPrefix("codex-hook-") || name.hasPrefix("claude-mod-") ||
                name.hasPrefix("claude-hook-") || name.hasPrefix("claude-reset-") ||
                (!monitoring && name.hasPrefix("claude-status-")) else { continue }
            var s = stat()
            guard lstat(root.appendingPathComponent(name).path, &s) == 0, s.st_uid == getuid(),
                  s.st_mode & S_IFMT == S_IFREG, s.st_size <= 4096 else { continue }
            result[name] = Stamp(inode: s.st_ino, seconds: s.st_mtimespec.tv_sec, nanoseconds: s.st_mtimespec.tv_nsec)
            if result.count >= 1024 { break }
        }
        return result
    }

    private func inspect(_ fd: Int32) {
        guard !source.isCancelled else { return }
        guard Self.owns(root, fd) else {
            source.cancel()
            send(.detached)
            return
        }
        let current = scan()
        guard current != files else { return }
        let prior = files
        files = current
        let names = Set(prior.keys).union(current.keys)
        for provider in Provider.allCases where names.contains(where: {
            $0.hasPrefix(provider.rawValue + "-") && current[$0] != prior[$0]
        }) {
            send(.provider(provider))
        }
    }
}
