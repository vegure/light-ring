import Darwin
import Foundation

/// The queue wait has its own deadline. Only the owner of the continuation
/// (the waiting ticket or the executing operation) may complete a call.
private final class CLITicket<Value: Sendable>: @unchecked Sendable {
    private let lock = NSLock()
    private var waiting: CheckedContinuation<Value, Error>?
    private var rejected: BridgeError?
    private var executing: Deadline?

    func attach(_ continuation: CheckedContinuation<Value, Error>) -> Bool {
        let early = lock.withLock {
            if rejected == nil { waiting = continuation }
            return rejected
        }
        if let early { continuation.resume(throwing: early); return false }
        return true
    }

    func begin(_ deadline: Deadline) -> CheckedContinuation<Value, Error>? {
        lock.withLock {
            guard let continuation = waiting else { return nil }
            waiting = nil
            executing = deadline
            return continuation
        }
    }

    func reject(_ reason: BridgeError) {
        let pending: CheckedContinuation<Value, Error>? = lock.withLock {
            if let executing {
                if reason == .disconnected { executing.cancel() }
                return nil
            }
            guard rejected == nil else { return nil }
            rejected = reason
            defer { waiting = nil }
            return waiting
        }
        pending?.resume(throwing: reason)
    }
}

/// One serial queue per CLI. No pipe waits or file access on the main actor.
/// A cancelled/replaced connection must not launch a command still waiting on a queue.
final class SerialCLI: @unchecked Sendable {
    private let queue: DispatchQueue
    // Pipe readiness and request/response handling must have one reader.
    var ioQueue: DispatchQueue { queue }
    private let lock = NSLock()
    private var closed = false

    init(_ provider: Provider) {
        queue = DispatchQueue(label: "LightRing.\(provider.rawValue)", qos: .userInitiated)
    }

    func perform<T: Sendable>(_ job: @escaping @Sendable (Deadline) throws -> T,
                              seconds: Double = 3, waitSeconds: Double = 10) async throws -> T {
        guard !isClosed else { throw BridgeError.disconnected }
        let ticket = CLITicket<T>()
        return try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { continuation in
                guard ticket.attach(continuation) else { return }
                let latestStart = DispatchTime.now() + waitSeconds
                // Cancel this alarm as soon as the serial queue takes the job.
                // A completed refresh should not wake the app ten seconds later.
                let alarm = DispatchSource.makeTimerSource(queue: .global())
                alarm.setEventHandler { [weak ticket] in ticket?.reject(.timeout) }
                alarm.schedule(deadline: latestStart)
                alarm.activate()
                queue.async { [weak self] in
                    alarm.cancel()
                    if DispatchTime.now() >= latestStart { ticket.reject(.timeout); return }
                    let deadline = Deadline(seconds, closed: { [weak self] in self?.isClosed ?? true })
                    guard let continuation = ticket.begin(deadline) else { return }
                    do {
                        try deadline.check()
                        continuation.resume(returning: try job(deadline))
                    } catch { continuation.resume(throwing: error) }
                }
            }
        } onCancel: { ticket.reject(.disconnected) }
    }

    private var isClosed: Bool { lock.withLock { closed } }

    func close(_ cleanup: @escaping @Sendable () -> Void = {}) async {
        lock.withLock { closed = true }
        await withCheckedContinuation { continuation in
            queue.async {
                cleanup()
                continuation.resume()
            }
        }
    }
}

final class Deadline: @unchecked Sendable {
    private let lock = NSLock()
    private let end: TimeInterval
    private var cancelled = false
    private let closed: () -> Bool

    init(_ seconds: Double, closed: @escaping () -> Bool = { false }) {
        end = ProcessInfo.processInfo.systemUptime + seconds
        self.closed = closed
    }
    func cancel() { lock.withLock { cancelled = true } }
    func check() throws {
        if closed() || lock.withLock({ cancelled }) { throw BridgeError.disconnected }
        if ProcessInfo.processInfo.systemUptime >= end { throw BridgeError.timeout }
    }
    func limited(to seconds: Double) -> Deadline {
        Deadline(min(seconds, end - ProcessInfo.processInfo.systemUptime)) {
            self.closed() || self.lock.withLock { self.cancelled }
        }
    }
    func wait(_ fd: Int32, _ events: Int32) throws {
        var descriptor = pollfd(fd: fd, events: Int16(events), revents: 0)
        while true {
            try check()
            let count = poll(&descriptor, 1, 40)
            if count > 0 { return }
            if count < 0 && errno != EINTR { throw BridgeError.disconnected }
        }
    }
}

/// Only known installations, never a relative executable or an untrusted working directory.
struct ClientConfig: Sendable {
    let codex: URL?
    let claude: URL?
    let state: URL
    private let generation = UUID()
    private let connectedAt = Date()
    var observeOnly = false
    var monitoring = false
    var monitorSocket: URL?
    var turnTargets: Set<String>?
    var desktopNetwork: (@Sendable (Deadline) -> [String: String])?
    var folder: BridgeFolder {
        BridgeFolder(url: state, generation: generation, connectedAt: connectedAt, observeOnly: observeOnly,
                     monitoring: monitoring)
    }

    static func system() -> Self {
        let home = FileManager.default.homeDirectoryForCurrentUser
        func executable(_ name: String, extra: [String] = []) -> URL? {
            let roots = [home.appendingPathComponent(".local/bin").path, "/opt/homebrew/bin", "/usr/local/bin"]
            return (roots.map { "\($0)/\(name)" } + extra)
                .first(where: FileManager.default.isExecutableFile(atPath:))
                .map { URL(fileURLWithPath: $0) }
        }
        return Self(codex: executable("codex", extra: [
            "/Applications/Codex.app/Contents/Resources/codex",
            "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
        ]), claude: executable("claude"),
                    state: home.appendingPathComponent("Library/Application Support/LightRing/Bridge-v1"),
                    desktopNetwork: { DesktopProxy.current($0) })
    }
}

/// Deadline-bounded, single-owner child I/O. stdin, stderr, stdout never inherit
/// the app's terminal. The CLI handles its own existing login.
final class ClientProcess {
    private let process = Process()
    private let output = Pipe()
    private let input = Pipe()
    private var buffer = Data()
    private var eof = false
    private var retired = false
    private let maxBytes = 1 << 20

    init(_ executable: URL, _ arguments: [String], codexNetwork: [String: String] = [:]) throws {
        process.executableURL = executable
        process.arguments = arguments
        process.currentDirectoryURL = URL(fileURLWithPath: "/")
        let home = FileManager.default.homeDirectoryForCurrentUser.path
        var environment = [
            "HOME": home, "USER": NSUserName(), "LOGNAME": NSUserName(), "LANG": "en_US.UTF-8",
            "TMPDIR": FileManager.default.temporaryDirectory.path,
            "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "NO_COLOR": "1"
        ]
        if arguments == ["app-server", "--stdio"] {
            for key in ["HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY"] { environment[key] = codexNetwork[key] }
        }
        process.environment = environment
        process.standardInput = input
        process.standardOutput = output
        process.standardError = FileHandle.nullDevice
        do { try process.run() } catch { throw BridgeError.unavailable }
        let fd = input.fileHandleForWriting.fileDescriptor
        guard fcntl(fd, F_SETNOSIGPIPE, 1) != -1,
              fcntl(fd, F_SETFL, O_NONBLOCK) != -1 else {
            close()
            throw BridgeError.unavailable
        }
    }

    deinit { close() }
    var isRunning: Bool { !retired && process.isRunning }
    var hasBufferedOutput: Bool { !buffer.isEmpty }

    /// Dispatch owns the duplicate until its cancellation handler runs. The
    /// original descriptor remains the sole reader, including for partial frames.
    func duplicateForReadSource() throws -> Int32 {
        guard !retired else { throw BridgeError.disconnected }
        let fd = output.fileHandleForReading.fileDescriptor
        let flags = fcntl(fd, F_GETFL)
        guard flags >= 0, fcntl(fd, F_SETFL, flags | O_NONBLOCK) != -1 else {
            throw BridgeError.unavailable
        }
        let copy = fcntl(fd, F_DUPFD_CLOEXEC, 0)
        guard copy >= 0 else { throw BridgeError.unavailable }
        return copy
    }

    func close() {
        guard !retired else { return }
        retired = true
        try? input.fileHandleForWriting.close()
        try? output.fileHandleForReading.close()
        if process.isRunning {
            process.terminate()
            for _ in 0..<10 where process.isRunning { usleep(5_000) }
            if process.isRunning { _ = kill(process.processIdentifier, SIGKILL) }
        }
    }

    func write(_ data: Data, until deadline: Deadline) throws {
        let fd = input.fileHandleForWriting.fileDescriptor
        try data.withUnsafeBytes { bytes in
            var sent = 0
            while sent < bytes.count {
                try deadline.wait(fd, POLLOUT)
                let n = Darwin.write(fd, bytes.baseAddress!.advanced(by: sent), bytes.count - sent)
                if n > 0 { sent += n }
                else if errno != EINTR && errno != EAGAIN { throw BridgeError.disconnected }
            }
        }
    }

    @discardableResult
    private func fill(until deadline: Deadline, wait: Bool = true) throws -> Bool {
        guard !eof else { throw BridgeError.disconnected }
        let fd = output.fileHandleForReading.fileDescriptor
        if wait { try deadline.wait(fd, POLLIN) }
        else { try deadline.check() }
        var data = [UInt8](repeating: 0, count: 16384)
        let count = Darwin.read(fd, &data, data.count)
        if count == 0 { eof = true; return true }
        if count < 0 {
            if errno == EINTR { return true }
            if errno == EAGAIN { return false }
            throw BridgeError.disconnected
        }
        guard buffer.count + count <= maxBytes else { throw BridgeError.invalidSnapshot }
        buffer.append(data, count: count)
        return true
    }

    func next(through separator: Data, until deadline: Deadline) throws -> Data {
        while true {
            if let end = buffer.range(of: separator) {
                let result = Data(buffer[..<end.lowerBound])
                buffer.removeSubrange(buffer.startIndex..<end.upperBound)
                return result
            }
            try fill(until: deadline)
        }
    }

    /// A readiness callback may end in the middle of a frame. Leave all bytes
    /// intact until the requested field is present and return on EAGAIN.
    func next(count: Int, until deadline: Deadline, wait: Bool = true) throws -> Data? {
        guard (0...maxBytes).contains(count) else { throw BridgeError.invalidSnapshot }
        while buffer.count < count {
            if try !fill(until: deadline, wait: wait), !wait { return nil }
        }
        defer { buffer.removeFirst(count) }
        return Data(buffer.prefix(count))
    }

    /// Used for the documented one-shot commands only. Bounded stdout is decoded
    /// locally. Never return provider diagnostics, the command line or its input.
    static func run(_ executable: URL, _ args: [String], until deadline: Deadline) throws -> Data {
        try deadline.check()
        let child = try ClientProcess(executable, args)
        defer { child.close() }
        try child.input.fileHandleForWriting.close()
        while !child.eof { try child.fill(until: deadline) }
        while child.isRunning {
            try deadline.check()
            usleep(5_000)
        }
        guard child.process.terminationStatus == 0 else { throw BridgeError.unavailable }
        return child.buffer
    }
}
