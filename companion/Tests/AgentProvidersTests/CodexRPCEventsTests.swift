import Foundation
import Testing
@testable import AgentProviders

/// A local byte-stream fixture. There is no account, network listener or real CLI.
private let eventProxy = #"""
#!/usr/bin/python3 -I
import base64, hashlib, json, struct, sys
pipe = sys.stdin.buffer
fields = {}
assert pipe.readline().startswith(b'GET ')
while True:
    line = pipe.readline().strip()
    if not line:
        break
    k, v = line.split(b': ', 1)
    fields[k] = v

def output(data):
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()

key = fields[b'Sec-WebSocket-Key'] + b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
output(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nSec-WebSocket-Accept: '
       + base64.b64encode(hashlib.sha1(key).digest()) + b'\r\n\r\n')

def incoming(opcode=0x81):
    code, n = pipe.read(2)
    assert code == opcode and n & 128
    n &= 127
    if n == 126:
        n, = struct.unpack('!H', pipe.read(2))
    mask = pipe.read(4)
    body = bytes(v ^ mask[i % 4] for i, v in enumerate(pipe.read(n)))
    return json.loads(body) if opcode == 0x81 else body

def frame(data, opcode=0x81):
    n = len(data)
    return bytes([opcode]) + (bytes([n]) if n < 126 else b'\x7e' + struct.pack('!H', n)) + data

def packet(**args):
    return frame(json.dumps(args).encode())

sid = '11111111-2222-3333-4444-555555555555'
def status(kind, *flags):
    return packet(method='thread/status/changed',
                  params={'threadId':sid, 'status':{'type':kind,'activeFlags':flags}})

req = incoming()
assert req['method'] == 'initialize'
output(packet(id=req['id'], result={}))
assert incoming()['method'] == 'initialized'
if sys.argv[0].endswith('rearm'):
    repeated = status('active') * 2
    # A silent idle reply precedes a new active broadcast. Two further
    # requests echo the same event even though their result is still idle.
    for phase, head, tail in [
        ('active', repeated, b''),
        ('idle', b'', repeated),
        ('idle', repeated, b''),
        ('idle', repeated, b''),
        ('idle', b'', packet(method='account/updated', params={}) + repeated),
    ]:
        req = incoming()
        assert req['method'] == 'thread/read' and req['params']['includeTurns'] is False
        thread = {'id':sid, 'sessionId':sid, 'status':{'type':phase, 'activeFlags':[]}}
        output(head + packet(id=req['id'], result={'thread':thread}) + tail)
    sys.exit(0)
req = incoming()
assert req['method'] == 'thread/loaded/list'
busy = status('active')
pending = status('active', 'waitingOnApproval')
output(packet(id=97, method='item/commandExecution/requestApproval', params={'threadId':sid})
       + packet(method='account/updated', params={'reason':'workspaceRoutingReady'})
       + busy + busy + packet(id=req['id'], result={'data':[sid]}) + pending + pending
       + frame(b'ack', 0x89))
# Without draining the tail, neither this pong nor the next state can arrive.
assert incoming(0x8a) == b'ack'
message = json.dumps({'method':'thread/closed','params':{'threadId':sid}}).encode()
last = frame(message[3:], 0x80)
output(status('idle') + frame(message[:3], 0x01) + last[:1])
# Leave a fragment and half a header outstanding across a client request.
req = incoming()
assert req['method'] == 'thread/loaded/list'
output(last[1:] + packet(method='account/updated', params={})
       + packet(id=req['id'], result={'data':[]}))
"""#

private final class EventLog: @unchecked Sendable {
    let queue = SerialCLI(.codex).ioQueue
    let advanced = DispatchSemaphore(value: 0)
    // Accessed exclusively on queue.
    var entries: [String] = []
    func append(_ value: String) {
        dispatchPrecondition(condition: .onQueue(queue))
        entries.append(value)
        advanced.signal()
    }
    func awaitThreeSignals() throws {
        for _ in 0..<3 {
            try #require(advanced.wait(timeout: .now() + 4) == .success)
        }
    }
}

@Suite("Codex shared event transport")
struct CodexRPCEventsTests {
    @Test func silentIdleSnapshotRearmsTheNextRunningNotification() throws {
        let files = FileManager.default
        let dir = files.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try files.createDirectory(at: dir, withIntermediateDirectories: false)
        defer { try? files.removeItem(at: dir) }
        let proxy = dir.appendingPathComponent("rearm")
        try Data(eventProxy.utf8).write(to: proxy)
        try files.setAttributes([.posixPermissions: 0o700], ofItemAtPath: proxy.path)
        let log = EventLog()
        let rpc = try log.queue.sync { try CodexRPC(executable: proxy, shared: true, deadline: Deadline(4)) }
        defer { log.queue.sync { rpc.close() } }
        try log.queue.sync {
            try rpc.observe(on: log.queue, changed: { log.append("changed") },
                            disconnected: { log.append("closed") })
        }
        func sample() throws {
            let id = "11111111-2222-3333-4444-555555555555"
            let revision = rpc.accountRevision
            rpc.beginSnapshot()
            let reply = try rpc.request("thread/read", ["threadId": id, "includeTurns": false], Deadline(3))
            let raw = try #require(reply["thread"] as? Object)
            let row = try #require(Snapshot.codex(raw, now: Date(), shared: true))
            rpc.confirmSnapshot([id: row], revision: revision)
        }
        try log.queue.sync {
            try sample()
            #expect(log.entries == ["changed"])
            try sample()
        }
        for _ in 0..<2 { try #require(log.advanced.wait(timeout: .now() + 4) == .success) }
        try log.queue.sync {
            #expect(log.entries == ["changed", "changed"])
            try sample()
            try sample()
            #expect(log.entries == ["changed", "changed"])
            try sample()
        }
        try log.awaitThreeSignals()
        log.queue.sync {
            #expect(log.entries == ["changed", "changed", "changed", "changed", "closed"])
            #expect(rpc.accountRevision == 1)
        }
    }

    @Test(arguments: [false, true])
    func simultaneousReplyTailAndIdleTraffic(cancel: Bool) throws {
        let files = FileManager.default
        let dir = files.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try files.createDirectory(at: dir, withIntermediateDirectories: false)
        defer { try? files.removeItem(at: dir) }
        let proxy = dir.appendingPathComponent("fixture")
        try Data(eventProxy.utf8).write(to: proxy)
        try files.setAttributes([.posixPermissions: 0o700], ofItemAtPath: proxy.path)
        let log = EventLog()
        let rpc = try log.queue.sync { try CodexRPC(executable: proxy, shared: true, deadline: Deadline(4)) }
        defer { log.queue.sync { rpc.close() } }
        try log.queue.sync {
            try rpc.observe(on: log.queue, changed: { log.append("changed") },
                            disconnected: { log.append("closed") })
            _ = try rpc.request("thread/loaded/list", ["limit": 32], Deadline(3))
        }
        try log.awaitThreeSignals()
        try log.queue.sync {
            #expect(log.entries == ["changed", "changed", "changed"])
            #expect(rpc.accountRevision == 0)
            #expect(rpc.takeActivity() == ["11111111-2222-3333-4444-555555555555"])
            if cancel {
                rpc.close()
            } else {
                let response = try rpc.request("thread/loaded/list", ["limit": 32], Deadline(3))
                #expect((response["data"] as? [String]) == [])
            }
        }
        if !cancel { try log.awaitThreeSignals() }
        log.queue.sync {
            #expect(rpc.accountRevision == (cancel ? 0 : 1))
            #expect(!rpc.running)
            #expect(log.entries == (cancel ? ["changed", "changed", "changed"] :
                                    ["changed", "changed", "changed", "changed", "changed", "closed"]))
        }
    }
}
