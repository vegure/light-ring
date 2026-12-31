import CryptoKit
import Darwin
import Foundation

typealias Object = [String: Any]
enum RPCFailure: Error {
    case unsupportedParameters, directory, endpoint, upgrade
    var diagnostic: String {
        switch self {
        case .unsupportedParameters: return "请求参数不受支持"
        case .directory: return "套接字目录校验失败"
        case .endpoint: return "套接字类型或权限不匹配"
        case .upgrade: return "共享服务握手失败"
        }
    }
}

/// A single, read-only JSON-RPC connection. `proxy` is a raw byte tunnel to
/// the daemon's local WebSocket, whereas --stdio speaks JSON Lines directly.
/// No TCP listener, bearer tokens, chat history requests, thread resume or approvals.
final class CodexRPC {
    private let child: ClientProcess
    let shared: Bool
    private var requestID = 0
    private(set) var newLimits: Object?
    private(set) var accountRevision = 0
    private var activity = Set<String>()
    private struct Observation {
        let source: DispatchSourceRead
        let queue: DispatchQueue
        let changed: @Sendable () -> Void
        let disconnected: @Sendable () -> Void
    }
    private var observation: Observation?
    private struct PhaseSignal {
        let phase: AgentPhase?
        var echo: AgentPhase? = nil
        var duringRead = false
    }
    private var phases = [String: PhaseSignal]()
    private var sampling = false
    private var pendingHeader: Data?
    private var pendingSize: Int?
    private var fragments: Data?

    /// Foundation may shorten /private/tmp to /tmp, so compare canonical
    /// POSIX paths and check permissions on the actual directories.
    static func socketPath(_ url: URL) throws -> String {
        func resolved(_ path: String) throws -> String {
            guard let p = realpath(path, nil) else { throw RPCFailure.endpoint }
            defer { free(p) }
            return String(cString: p)
        }
        func checkParent(_ path: String) throws {
            let dir = try resolved((path as NSString).deletingLastPathComponent)
            var info = stat()
            guard lstat(dir, &info) == 0, info.st_mode & S_IFMT == S_IFDIR,
                  info.st_uid == getuid(), info.st_mode & 0o077 == 0 else { throw RPCFailure.directory }
        }
        guard url.isFileURL, url.path.hasPrefix("/"), !url.path.utf8.contains(0) else { throw RPCFailure.endpoint }
        try checkParent(url.path)
        let target = try resolved(url.path)
        try checkParent(target)
        var file = stat()
        guard lstat(target, &file) == 0, file.st_uid == getuid(),
              file.st_mode & S_IFMT == S_IFSOCK, file.st_mode & 0o077 == 0 else { throw RPCFailure.endpoint }
        return target
    }

    init(executable: URL, shared: Bool, deadline: Deadline, network: [String: String] = [:],
         socket: URL? = nil) throws {
        self.shared = shared
        var args = ["app-server", shared ? "proxy" : "--stdio"]
        if let socket {
            // The optional integration test uses a private, per-run local server.
            // Never silently fall back to a different server or to TCP.
            // The official launcher publishes a symlink to a per-instance socket.
            // Check both directories and pass the resolved endpoint to the proxy.
            guard shared else { throw RPCFailure.endpoint }
            args += ["--sock", try Self.socketPath(socket)]
        }
        // A preceding local settings lookup may have used up this request's budget.
        try deadline.check()
        child = try ClientProcess(executable, args, codexNetwork: network)
        if shared { try upgrade(deadline) }
        _ = try request("initialize", ["clientInfo": [
            "name": "light_ring_companion", "title": "Light Ring Companion", "version": "0.7.0"
        ]], deadline)
        try send(["method": "initialized"], deadline)
    }
    var running: Bool { child.isRunning }
    deinit { observation?.source.cancel() }

    func close() {
        observation?.source.cancel()
        observation = nil
        child.close()
    }

    /// The request reader and idle drain are serialized on the same queue.
    /// A read source is only a wake-up signal, never a second consumer.
    func observe(on queue: DispatchQueue, changed: @escaping @Sendable () -> Void,
                 disconnected: @escaping @Sendable () -> Void) throws {
        dispatchPrecondition(condition: .onQueue(queue))
        guard shared, observation == nil else { throw BridgeError.unavailable }
        let fd = try child.duplicateForReadSource()
        let source = DispatchSource.makeReadSource(fileDescriptor: fd, queue: queue)
        source.setCancelHandler { Darwin.close(fd) }
        source.setEventHandler { [weak self] in self?.drain() }
        observation = Observation(source: source, queue: queue, changed: changed, disconnected: disconnected)
        source.activate()
        scheduleBufferedTail()
    }

    // A single read can contain both the reply and later notifications.
    // Dispatch won't signal again for bytes already in our userspace buffer.
    private func scheduleBufferedTail() {
        guard child.hasBufferedOutput else { return }
        observation?.queue.async { [weak self] in self?.drain() }
    }

    private func drain() {
        guard let observation else { return }
        do {
            let deadline = Deadline(1)
            // Yield under a burst so a send, snapshot or shutdown can proceed.
            for _ in 0..<64 {
                guard let data = try frame(deadline, wait: false) else { return }
                if data.isEmpty { continue }
                guard let object = (try? JSONSerialization.jsonObject(with: data)) as? Object else {
                    throw BridgeError.invalidSnapshot
                }
                notification(object)
            }
            scheduleBufferedTail()
        } catch {
            close()
            observation.disconnected()
        }
    }

    func takeLimits() -> Object? {
        defer { newLimits = nil }
        return newLimits
    }

    // A short turn can start and return to idle between metadata snapshots.
    // A broadcast witnesses activity only. It cannot prove how the turn ended.
    func takeActivity() -> Set<String> {
        defer { activity.removeAll() }
        return activity
    }

    func beginSnapshot() { sampling = shared }

    /// A quiet snapshot can reveal a transition whose broadcast never arrived.
    /// Re-arm from actual shared rows before applying any transient Hook state.
    func confirmSnapshot(_ rows: [String: AgentSession], revision: Int) {
        guard sampling else { return }
        sampling = false
        guard revision == accountRevision else { return }
        var confirmed = [String: PhaseSignal]()
        for (id, row) in rows where row.source == .shared {
            confirmed[id] = PhaseSignal(phase: row.phase)
        }
        // A notification during a read already queued a follow-up. Suppress
        // its echo only in the next read, never on the idle event stream.
        for (id, signal) in phases where signal.duringRead && signal.phase != confirmed[id]?.phase {
            confirmed[id, default: PhaseSignal(phase: nil)].echo = signal.phase
        }
        phases = confirmed
    }

    func requireCurrentThread(_ id: String, _ deadline: Deadline) throws {
        let result = try request("thread/list", [
            "includedThreadIds": [id], "limit": 1, "currentAccountOnly": true,
            "useStateDbOnly": true, "sortKey": "updated_at"
        ], deadline)
        guard let rows = result["data"] as? [Object], rows.count == 1,
              Snapshot.uuid(rows[0]["id"]) == id else { throw BridgeError.expired }
    }

    func limits(_ deadline: Deadline) throws -> Quota? {
        let result: Object
        do {
            result = try request("account/rateLimits/read", ["excludeResetCreditDetails": true], deadline)
        } catch RPCFailure.unsupportedParameters {
            // Older official protocol. A timeout never triggers another request.
            result = try request("account/rateLimits/read", nil, deadline)
        }
        _ = takeLimits()
        let date = Date()
        return Snapshot.quota(result, provider: .codex, observed: date, now: date)
    }

    func request(_ method: String, _ params: Object?, _ deadline: Deadline) throws -> Object {
        defer { scheduleBufferedTail() }
        requestID += 1
        var msg: Object = ["id": requestID, "method": method]
        msg["params"] = params
        try send(msg, deadline)
        for _ in 0..<256 {
            try deadline.check()
            let packet = try shared ? frame(deadline) : child.next(through: Data([10]), until: deadline)
            guard let data = packet, !data.isEmpty else { continue }
            guard let object = (try? JSONSerialization.jsonObject(with: data)) as? Object else {
                throw BridgeError.invalidSnapshot
            }
            if object["method"] != nil {
                notification(object)
                continue
            }
            guard object["id"] as? Int == requestID else { continue }
            if let error = object["error"] as? Object {
                if error["code"] as? Int == -32602 { throw RPCFailure.unsupportedParameters }
                throw BridgeError.unavailable
            }
            guard let result = object["result"] as? Object else { throw BridgeError.invalidSnapshot }
            return result
        }
        throw BridgeError.invalidSnapshot
    }

    /// Ignore server requests (including approvals) and message/tool contents.
    /// The wake-up only invalidates the snapshot, never supplies a target.
    private func notification(_ object: Object) {
        guard object["id"] == nil, let event = object["method"] as? String else { return }
        let params = object["params"] as? Object
        switch event {
        case "thread/status/changed":
            guard shared, let id = Snapshot.uuid(params?["threadId"]),
                  let status = params?["status"] as? Object else { return }
            if status["type"] as? String == "active", activity.count < 64 { activity.insert(id) }
            // A repeated notification inside a refresh must not trigger another
            // request indefinitely. Keep bounded phase metadata only.
            let phase = Snapshot.codexPhase(status)
            let prior = phases[id]
            if phases.count >= 64, prior == nil { phases.removeAll() }
            phases[id] = PhaseSignal(phase: phase, duringRead: sampling)
            guard prior?.phase != phase, !sampling || prior?.echo != phase else { return }
        case "thread/started", "thread/closed", "thread/archived", "thread/unarchived":
            let thread = params?["thread"] as? Object
            guard shared, let id = Snapshot.uuid(params?["threadId"] ?? thread?["id"]) else { return }
            phases[id] = nil
        case "account/rateLimits/updated":
            if let params, let limits = params["rateLimits"] as? Object, limits["limitId"] as? String == "codex" {
                newLimits = params
            }
            return
        case "account/updated":
            // AccountUpdatedNotification guarantees that workspaceRoutingReady
            // is initial discovery for the same authenticated owner.
            guard params?["reason"] as? String != "workspaceRoutingReady" else { return }
            newLimits = nil
            activity.removeAll()
            phases.removeAll()
            accountRevision += 1
        default: return
        }
        observation?.changed()
    }

    private func send(_ obj: Object, _ deadline: Deadline) throws {
        var data = try JSONSerialization.data(withJSONObject: obj)
        if shared { try writeFrame(data, opcode: 1, deadline) }
        else {
            data.append(10)
            try child.write(data, until: deadline)
        }
    }

    // RFC 6455 §4. The SHA-1 here is solely the protocol's public handshake check.
    private func upgrade(_ deadline: Deadline) throws {
        let key = Data((0..<16).map { _ in UInt8.random(in: 0...255) }).base64EncodedString()
        let request = [
            "GET / HTTP/1.1", "Host: localhost", "Upgrade: websocket", "Connection: Upgrade",
            "Sec-WebSocket-Key: \(key)", "Sec-WebSocket-Version: 13", "", ""
        ].joined(separator: "\r\n")
        try child.write(Data(request.utf8), until: deadline)
        let bytes = try child.next(through: Data("\r\n\r\n".utf8), until: deadline)
        let expected = Data(Insecure.SHA1.hash(data: Data((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").utf8)))
            .base64EncodedString()
        let lines = String(decoding: bytes, as: UTF8.self).components(separatedBy: "\r\n")
        var headers: [String: String] = [:]
        for line in lines.dropFirst() {
            let parts = line.split(separator: ":", maxSplits: 1)
            if parts.count == 2 { headers[parts[0].lowercased()] = parts[1].trimmingCharacters(in: .whitespaces) }
        }
        guard lines.first?.hasPrefix("HTTP/1.1 101 ") == true,
              headers["upgrade"]?.lowercased() == "websocket",
              headers["sec-websocket-accept"] == expected else { throw RPCFailure.upgrade }
    }

    private func writeFrame(_ body: Data, opcode: UInt8, _ deadline: Deadline) throws {
        guard body.count <= 65535 else { throw BridgeError.invalidSnapshot }
        var message = Data([128 | opcode])
        if body.count < 126 { message.append(128 | UInt8(body.count)) }
        else {
            message.append(contentsOf: [254, UInt8(body.count >> 8), UInt8(body.count & 255)])
        }
        let mask = (0..<4).map { _ in UInt8.random(in: 0...255) }
        message.append(contentsOf: mask)
        for (i, byte) in body.enumerated() { message.append(byte ^ mask[i % 4]) }
        try child.write(message, until: deadline)
    }

    /// Both the idle reader and the synchronous request path continue the same
    /// decoder. A partial packet never waits on the idle queue, even after a ping.
    private func frame(_ deadline: Deadline, wait: Bool = true) throws -> Data? {
        try deadline.check()
        if pendingHeader == nil {
            pendingHeader = try child.next(count: 2, until: deadline, wait: wait)
        }
        guard let header = pendingHeader else { return nil }
        let control = header[header.startIndex], lengthCode = header[header.startIndex + 1]
        let opcode = control & 15, final = control & 128 != 0
        guard control & 112 == 0, lengthCode & 128 == 0 else { throw BridgeError.invalidSnapshot }
        if pendingSize == nil {
            var size = Int(lengthCode)
            if size >= 126 {
                guard let length = try child.next(count: size == 126 ? 2 : 8, until: deadline, wait: wait)
                else { return nil }
                let n = length.reduce(UInt64(0)) { ($0 << 8) | UInt64($1) }
                guard n <= 1 << 20 else { throw BridgeError.invalidSnapshot }
                size = Int(n)
            }
            guard opcode < 8 ? (fragments?.count ?? 0) + size <= 1 << 20 : (size <= 125 && final)
            else { throw BridgeError.invalidSnapshot }
            pendingSize = size
        }
        guard let size = pendingSize,
              let payload = try child.next(count: size, until: deadline, wait: wait) else { return nil }
        pendingHeader = nil
        pendingSize = nil
        switch opcode {
        case 8: throw BridgeError.disconnected
        case 9: try writeFrame(payload, opcode: 10, deadline)
        case 10: break
        case 0, 1:
            guard (fragments != nil) == (opcode == 0) else { throw BridgeError.invalidSnapshot }
            if opcode == 1 {
                if final { return payload }
                fragments = payload
            } else {
                fragments?.append(payload)
                if final {
                    defer { fragments = nil }
                    return fragments
                }
            }
        default: throw BridgeError.invalidSnapshot
        }
        return Data()
    }
}
