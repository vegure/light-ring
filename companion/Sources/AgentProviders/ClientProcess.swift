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
    private var active: Deadline?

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
                    guard let self else { ticket.reject(.disconnected); return }
                    let deadline = Deadline(seconds)
                    guard let continuation = ticket.begin(deadline) else { return }
                    let stopped = self.lock.withLock { self.active = deadline; return self.closed }
                    defer { self.lock.withLock { self.active = nil } }
                    do {
                        guard !stopped else { throw BridgeError.disconnected }
                        try deadline.check()
                        continuation.resume(returning: try job(deadline))
                    } catch { continuation.resume(throwing: error) }
                }
            }
        } onCancel: { ticket.reject(.disconnected) }
    }

    private var isClosed: Bool { lock.withLock { closed } }

    func close(_ cleanup: @escaping @Sendable () -> Void = {}) async {
        let running = lock.withLock { closed = true; return active }
        running?.cancel()
        await withCheckedContinuation { continuation in
            queue.async {
                cleanup()
                continuation.resume()
            }
        }
    }
}

/// A single serial reader may block on readiness or exit, never both. A child
/// inherits cancellation and the outer time bound, but never cancels its parent.
final class Deadline: @unchecked Sendable {
    private let lock = NSLock()
    private let end: DispatchTime
    private let parent: Deadline?
    private var cancelled = false
    private var wake: (() -> Void)?

    init(_ seconds: Double, parent: Deadline? = nil) {
        end = min(DispatchTime.now() + seconds, parent?.end ?? .distantFuture)
        self.parent = parent
    }
    func cancel() {
        lock.withLock {
            guard !cancelled else { return }
            cancelled = true
            // Only a nonblocking kernel notification or semaphore signal.
            // The owner cannot disarm and close its kqueue during this call.
            wake?()
        }
    }
    func check() throws {
        try parent?.check()
        if lock.withLock({ cancelled }) { throw BridgeError.disconnected }
        if DispatchTime.now() >= end { throw BridgeError.timeout }
    }
    func limited(to seconds: Double) -> Deadline { Deadline(seconds, parent: self) }

    private func interruptible(_ notify: @escaping () -> Void, _ body: () throws -> Void) throws {
        try lock.withLock {
            guard !cancelled, wake == nil else { throw BridgeError.disconnected }
            wake = notify
        }
        defer { lock.withLock { wake = nil } }
        if let parent { try parent.interruptible(notify, body) }
        else { try body() }
        try check()
    }

    fileprivate func waitForExit(_ done: DispatchSemaphore) throws {
        try interruptible({ done.signal() }) {
            try check()
            guard done.wait(timeout: end) == .success else { throw BridgeError.timeout }
        }
    }

    func wait(_ fd: Int32, _ events: Int32) throws {
        try check()
        guard fd >= 0, events == POLLIN || events == POLLOUT else { throw BridgeError.disconnected }
        // The single owner first attempts nonblocking I/O. Only EAGAIN
        // requires a wait. A zero-time poll on an empty pipe can itself
        // cost an interrupt wakeup. Never run a periodic timeout here.
        let queue = kqueue()
        // A request may already be in flight. Retire the connection on local
        // I/O failure so a late response cannot be mistaken for a new one.
        guard queue >= 0 else { throw BridgeError.disconnected }
        defer { Darwin.close(queue) }
        func change(_ filter: Int32, id: UInt64 = 0, trigger: Bool = false) -> Bool {
            var event = kevent64_s()
            event.filter = Int16(filter)
            event.ident = id
            event.flags = trigger ? 0 : UInt16(EV_ADD)
            event.fflags = trigger ? UInt32(NOTE_TRIGGER) : 0
            while kevent64(queue, &event, 1, nil, 0, 0, nil) < 0 {
                if errno != EINTR { return false }
            }
            return true
        }
        let filter = events == POLLIN ? EVFILT_READ : EVFILT_WRITE
        guard fcntl(queue, F_SETFD, FD_CLOEXEC) != -1,
              change(EVFILT_USER), change(filter, id: UInt64(fd)) else {
            throw BridgeError.disconnected
        }
        try interruptible({ _ = change(EVFILT_USER, trigger: true) }) {
            while true {
                try check()
                let now = DispatchTime.now()
                guard now < end else { throw BridgeError.timeout }
                let ns = end.uptimeNanoseconds - now.uptimeNanoseconds
                var timeout = timespec(tv_sec: Int(ns / 1_000_000_000), tv_nsec: Int(ns % 1_000_000_000))
                var event = kevent64_s()
                let n = kevent64(queue, nil, 0, &event, 1, 0, &timeout)
                if n < 0 && errno == EINTR { continue }
                if n == 0 { throw BridgeError.timeout }
                guard n == 1, event.flags & UInt16(EV_ERROR) == 0, event.filter == Int16(filter) else {
                    throw BridgeError.disconnected
                }
                return // EV_EOF may still have unread bytes.
            }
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
    private let exited = DispatchSemaphore(value: 0)
    private let output = Pipe()
    private let input = Pipe()
    private var buffer = Data()
    private var eof = false
    private var retired = false
    private static let readChunkBytes = 16_384
    private let maxBytes = 1 << 20

    init(_ executable: URL, _ arguments: [String], codexNetwork: [String: String] = [:],
         launch: ((Process) throws -> Void)? = nil) throws {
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
        process.terminationHandler = { [exited] _ in exited.signal() }
        if let launch {
            try launch(process)
        } else {
            do { try process.run() } catch { throw BridgeError.unavailable }
        }
        let fd = input.fileHandleForWriting.fileDescriptor
        let reader = output.fileHandleForReading.fileDescriptor
        let readFlags = fcntl(reader, F_GETFL)
        let writeFlags = fcntl(fd, F_GETFL)
        guard readFlags >= 0, writeFlags >= 0, fcntl(fd, F_SETNOSIGPIPE, 1) != -1,
              fcntl(fd, F_SETFL, writeFlags | O_NONBLOCK) != -1,
              fcntl(reader, F_SETFL, readFlags | O_NONBLOCK) != -1 else {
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
            let grace = DispatchTime.now() + .milliseconds(50)
            // Cancellation can leave one signal pending. Never extend the grace period.
            while process.isRunning && exited.wait(timeout: grace) == .success {}
            if process.isRunning { _ = kill(process.processIdentifier, SIGKILL) }
        }
    }

    func write(_ data: Data, until deadline: Deadline) throws {
        let fd = input.fileHandleForWriting.fileDescriptor
        try data.withUnsafeBytes { bytes in
            var sent = 0
            while sent < bytes.count {
                try deadline.check()
                let n = Darwin.write(fd, bytes.baseAddress!.advanced(by: sent), bytes.count - sent)
                if n > 0 { sent += n; continue }
                if n < 0 && errno == EINTR { continue }
                guard n < 0 && errno == EAGAIN else { throw BridgeError.disconnected }
                try deadline.wait(fd, POLLOUT)
            }
        }
    }

    @discardableResult
    private func fill(until deadline: Deadline, wait: Bool = true) throws -> Bool {
        guard !eof else { throw BridgeError.disconnected }
        let fd = output.fileHandleForReading.fileDescriptor
        // Leave the next frame in the pipe at the buffer limit. A full
        // one-shot response still needs one byte of space to probe for EOF.
        let remaining = maxBytes - buffer.count
        var data = [UInt8](repeating: 0, count: min(Self.readChunkBytes, max(1, remaining)))
        while true {
            try deadline.check()
            let count = Darwin.read(fd, &data, data.count)
            if count == 0 { eof = true; return true }
            if count > 0 {
                guard buffer.count + count <= maxBytes else { throw BridgeError.invalidSnapshot }
                buffer.append(data, count: count)
                return true
            }
            if errno == EINTR { continue }
            guard errno == EAGAIN else { throw BridgeError.disconnected }
            guard wait else { return false }
            try deadline.wait(fd, POLLIN)
        }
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
        return Self.takePrefix(count, from: &buffer)
    }

    /// Data.removeFirst advances a slice. Appending to it can retain every
    /// consumed frame, even after the slice becomes empty. Release a drained
    /// buffer or copy a partial tail only after consuming at least as much.
    static func takePrefix(_ count: Int, from buffer: inout Data) -> Data {
        let field = Data(buffer.prefix(count))
        if count == buffer.count {
            buffer = Data()
        } else {
            buffer.removeFirst(count)
            if buffer.startIndex >= readChunkBytes && buffer.startIndex >= buffer.count {
                buffer = buffer.withUnsafeBytes { (bytes: UnsafeRawBufferPointer) in Data(bytes) }
            }
        }
        return field
    }

    /// Used for the documented one-shot commands only. Bounded stdout is decoded
    /// locally. Never return provider diagnostics, the command line or its input.
    static func run(_ executable: URL, _ args: [String], until deadline: Deadline,
                    launch: ((Process) throws -> Void)? = nil) throws -> Data {
        try deadline.check()
        let child = try ClientProcess(executable, args, launch: launch)
        defer { child.close() }
        try child.input.fileHandleForWriting.close()
        while !child.eof { try child.fill(until: deadline) }
        if child.isRunning { try deadline.waitForExit(child.exited) }
        try deadline.check()
        guard !child.isRunning else { throw BridgeError.disconnected }
        guard child.process.terminationStatus == 0 else { throw BridgeError.unavailable }
        return child.buffer
    }
}
