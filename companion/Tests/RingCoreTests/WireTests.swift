import AgentProviders
import Foundation
import RingCore
import RingEngine
import Testing

private let token: UInt32 = 0x87654321
private let date = Date(timeIntervalSince1970: 1780000000)
private let demo = Examples.sessions(now: date)[0]
private func event(_ code: UInt8, _ seq: UInt16, _ gesture: UInt16 = 0) -> Data {
    var b = [UInt8](repeating: 0, count: 20)
    precondition(lr_agent_event(&b, code, token, seq, gesture))
    return Data(b)
}

@Test func providerByteTracksSelectionAcrossThreeCodexExamples() {
    let rows = Examples.sessions(now: date)
    #expect(rows.count == 3 && Set(rows.map(\.key)).count == 3)
    #expect(RingSnapshot(session: nil, token: token).packet[1] == 0)
    for row in rows {
        #expect(row.provider == .codex)
        #expect(RingSnapshot(session: row, token: token, demo: true, now: date).packet[1] == 1)
    }
}

@Test func swiftEncodesCFirmwareDecodes() {
    let snap = RingSnapshot(session: demo, token: token, sequence: 65534,
                            progress: WorkProgress(11, of: 12), quota: true, demo: true, now: date)
    #expect(snap.packet == [1,1,2,9,0x21,0x43,0x65,0x87,254,255,11,0,12,0,75,50,0,0,0,0])
    for cap: UInt32 in [0,15,20,30,100] {
        let rgb = RingRenderer.rgb(snap, milliseconds: 790, cap: cap)
        func lit(_ start: Int, _ count: Int) -> Int {
            (start..<(start+count)).filter { i in rgb[(i*3)...(i*3+2)].contains(where: { $0 > 0 }) }.count
        }
        #expect(lit(0,36) == (cap == 0 ? 0 : 27))
        #expect(lit(36,24) == (cap == 0 ? 0 : 12))
        #expect(lit(60,16) == 0)
        #expect(rgb.reduce(0) { $0 + Int($1) } * 12 <= Int(cap) * 255)
    }
    #expect(RingRenderer.positions.count == 76)
    #expect(WorkProgress(-1, of: 12) == nil)
    #expect(WorkProgress(1, of: 0) == nil)
    #expect(WorkProgress(34, of: 33) == nil)
}

@Test func cEventsBoundToOneGestureAndSelection() {
    var decoder = EventFilter()
    func read(_ b: Data, _ armed: Bool = true) -> RingEvent.Action? {
        decoder.accept(b, token: token, armed: armed)?.action
    }
    #expect(read(event(1,65533)) == .next)
    #expect(read(event(3,65534,42)) == .begin)
    #expect(read(event(3,65534,42)) == nil)
    #expect(read(event(4,65535,43)) == nil)
    #expect(read(event(4,0,42)) == .end)
    #expect(read(event(4,1,42)) == nil)
    #expect(read(event(3,2,43),false) == nil)
    #expect(read(event(3,3,43)) == .begin)
    #expect(read(event(5,4,43)) == .cancel)
    #expect(read(event(1,3)) == nil)
    #expect(read(event(2,5)) == .quota)
    #expect(decoder.accept(event(1,6), token: token+1, armed: true) == nil)
    var bad = event(2,6)
    bad[19] = 7
    #expect(read(bad) == nil)
    #expect(read(bad.dropFirst()) == nil)
}

@Test func backpressureKeepsOnlyNewestState() {
    var link = Outbox()
    let a = RingSnapshot(session: demo, token: token, now: date)
    let b = RingSnapshot(session: demo, token: token, quota: true, now: date)
    let c = RingSnapshot(session: nil, token: token+1)
    #expect(link.offer(a, at: 0) == a.numbered(1))
    #expect(link.offer(b, at: 1) == nil)
    #expect(link.offer(c, at: 2) == nil)
    #expect(link.acknowledge(at: 2.1) == c.numbered(2))
    #expect(!link.expired(at: 4))
    #expect(link.expired(at: 6.2))
}

@Test func visualPriorityAndAllStatesHaveSafeBudgets() {
    var s = demo
    s.phase = .approval
    let blocked = RingSnapshot(session: s, token: token, quota: true, microphone: 100, armed: true)
    #expect(blocked.packet[3] == 0)
    for i: UInt8 in 0...8 {
        s.phase = AgentPhase(rawValue: i)!
        for overlay in 0...2 {
            let snap = RingSnapshot(session: s, token: token, progress: WorkProgress(11, of: 12),
                                    quota: overlay == 1, microphone: overlay == 2 ? 75 : nil, now: date)
            for ms: UInt32 in stride(from: 0, to: 6010, by: 51) {
                let rgb = RingRenderer.rgb(snap, milliseconds: ms, cap: 15)
                #expect(rgb.reduce(0) { $0 + Int($1) } * 12 <= 15 * 255)
            }
        }
    }
}
