import CryptoKit
import Foundation

typealias Object = [String: Any]
enum RPCFailure: Error { case unsupportedParameters }

/// A single, read-only JSON-RPC connection. `proxy` is a raw byte tunnel to
/// the daemon's local WebSocket, whereas --stdio speaks JSON Lines directly.
/// No TCP listener, bearer tokens, chat history requests, thread resume or approvals.
final class CodexRPC {
    private let child: ClientProcess
    let shared: Bool
    private var requestID = 0
    private(set) var newLimits: Object?
    private(set) var accountRevision = 0

    init(executable: URL, shared: Bool, deadline: Deadline) throws {
        self.shared = shared
        child = try ClientProcess(executable, ["app-server", shared ? "proxy" : "--stdio"])
        if shared { try upgrade(deadline) }
        _ = try request("initialize", ["clientInfo": [
            "name": "light_ring_companion", "title": "Light Ring Companion", "version": "0.7.0"
        ]], deadline)
        try send(["method": "initialized"], deadline)
    }
    var running: Bool { child.isRunning }
    func close() { child.close() }
    func takeLimits() -> Object? {
        defer { newLimits = nil }
        return newLimits
    }

    func request(_ method: String, _ params: Object?, _ deadline: Deadline) throws -> Object {
        requestID += 1
        var msg: Object = ["id": requestID, "method": method]
        msg["params"] = params
        try send(msg, deadline)
        for _ in 0..<256 {
            try deadline.check()
            let data = try shared ? frame(deadline) : child.next(through: Data([10]), until: deadline)
            if data.isEmpty { continue }
            guard let object = (try? JSONSerialization.jsonObject(with: data)) as? Object else {
                throw BridgeError.invalidSnapshot
            }
            if let event = object["method"] as? String {
                // Do not answer server requests for other clients or handle authorization.
                if event == "account/rateLimits/updated", let params = object["params"] as? Object,
                   let limits = params["rateLimits"] as? Object, limits["limitId"] as? String == "codex" {
                    newLimits = params
                } else if event == "account/updated" {
                    newLimits = nil
                    accountRevision += 1
                }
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
              headers["sec-websocket-accept"] == expected else { throw BridgeError.unavailable }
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

    private func frame(_ deadline: Deadline) throws -> Data {
        var body = Data()
        var fragmented = false
        while true {
            try deadline.check()
            let header = Array(try child.next(count: 2, until: deadline))
            let opcode = header[0] & 15, final = header[0] & 128 != 0
            guard header[0] & 112 == 0, header[1] & 128 == 0 else { throw BridgeError.invalidSnapshot }
            var size = Int(header[1])
            if size >= 126 {
                let length = try child.next(count: size == 126 ? 2 : 8, until: deadline)
                let n = length.reduce(UInt64(0)) { ($0 << 8) | UInt64($1) }
                guard n <= 1 << 20 else { throw BridgeError.invalidSnapshot }
                size = Int(n)
            }
            guard body.count + size <= 1 << 20,
                  opcode < 8 || (size <= 125 && final) else { throw BridgeError.invalidSnapshot }
            let payload = try child.next(count: size, until: deadline)
            switch opcode {
            case 8: throw BridgeError.disconnected
            case 9: try writeFrame(payload, opcode: 10, deadline)
            case 10: continue
            case 0, 1:
                guard fragmented == (opcode == 0) else { throw BridgeError.invalidSnapshot }
                body.append(payload)
                if final { return body }
                fragmented = true
            default: throw BridgeError.invalidSnapshot
            }
        }
    }
}
