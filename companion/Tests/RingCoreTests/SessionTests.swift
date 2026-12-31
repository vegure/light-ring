@testable import AgentProviders
import Foundation
import RingCore
import Testing

private let now = Date(timeIntervalSince1970: 1780000000)
private let examples = Examples.sessions(now: now)

@Test func virtualButtonSeparatesClickDoubleClickAndSpeech() {
    var b = CenterKey()
    b.down(0)
    #expect(b.up(0.05) == nil)
    #expect(b.tick(0.25) == nil)
    #expect(b.tick(0.36) == .next)
    b.down(1)
    #expect(b.up(1.05) == nil)
    b.down(1.16)
    #expect(b.up(1.22) == .quota)
    #expect(b.tick(1.5) == nil)
    b.down(2)
    #expect(b.tick(2.49) == nil)
    #expect(b.tick(2.51) == .begin)
    #expect(b.up(3.2) == .end)
    b.down(4)
    #expect(b.tick(4.51) == .begin)
    #expect(b.tick(12.01) == .cancel)
    #expect(b.up(12.3) == nil)
}

@Test func selectionNeverFollowsAnotherThread() throws {
    var shelf = SessionShelf()
    var a = examples[0], b = examples[1]
    a.id = "one-shared"
    b.id = "two-shared"
    b.label = a.label
    #expect(a.key.suffix == b.key.suffix && a.key != b.key)
    a.canSend = true
    shelf.replace([a, b])
    #expect(shelf.selection == nil)
    shelf.select(a.key)
    let ticket = try #require(Draft("Explain the build", shelf: shelf, now: now))
    #expect(ticket.target(in: shelf, now: now)?.key == a.key)
    #expect(ticket.target(in: shelf, now: now.addingTimeInterval(46)) == nil)
    shelf.replace([b, a])
    #expect(shelf.selection == a.key)
    shelf.next()
    #expect(shelf.selection == b.key)
    shelf.next()
    #expect(ticket.target(in: shelf, now: now) == nil)
    let renewed = try #require(Draft("Bound message", shelf: shelf, now: now))
    a.binding = UUID()
    shelf.replace([a,b])
    #expect(shelf.selection == nil)
    #expect(renewed.target(in: shelf, now: now) == nil)
    shelf.select(a.key)
    a.phase = .approval
    shelf.replace([a, b])
    #expect(Draft("Allow", shelf: shelf, now: now) == nil)
    #expect(Draft("Review diff", shelf: shelf, now: now) == nil)
    shelf.replace([b])
    #expect(shelf.selection == nil)
    shelf.replace([b,b])
    #expect(shelf.sessions.isEmpty)
}

@Test func selectionSurvivesOrdinaryRefreshButNotFeedReplacement() throws {
    var shelf = SessionShelf()
    var row = examples[0]
    row.phase = .idle
    row.canSend = true
    row.binding = UUID()
    row.feedGeneration = UUID()
    shelf.replace([row])
    shelf.select(row.key)
    let draft = try #require(Draft("Check the build", shelf: shelf, now: now))
    let revision = shelf.revision
    row.updatedAt = row.updatedAt.addingTimeInterval(1)
    shelf.replace([row])
    #expect(shelf.revision == revision && shelf.selection == row.key)
    row.feedGeneration = UUID()
    shelf.replace([row])
    #expect(shelf.selection == nil && shelf.revision != revision)
    shelf.select(row.key)
    #expect(draft.target(in: shelf, now: now) == nil)
}

@Test func quotaNeverInventsOrRevivesAWindow() throws {
    let q = try #require(examples.first?.quota)
    #expect(q.valid(at: now.addingTimeInterval(901)) == nil)
    #expect(q.valid(at: now.addingTimeInterval(-20)) == nil)
    var partial = q
    partial.short?.resetsAt = now
    partial.weekly?.remaining = 0
    #expect(partial.valid(at: now)?.short == nil)
    #expect(partial.valid(at: now)?.weekly?.remaining == 0)
    partial.weekly?.remaining = -1
    #expect(partial.valid(at: now) == nil)
}

@Test func explicitLocalVoiceGrammarAndBoundRetry() {
    #expect(Intent("How much of my plan is left?") == .quota)
    #expect(Intent("查询会员额度。") == .quota)
    #expect(Intent("Yes.") == .unsupported)
    #expect(Intent("!ls") == .unsupported)
    #expect(Intent("run\nmore") == .unsupported)
    #expect(Intent("Explain quota") == .draft("Explain quota"))
    var trial = DemoRun(for: examples[0].key, now: now)
    trial.update(at: now.addingTimeInterval(6))
    #expect(trial.phase == .waitingUser)
    #expect(trial.completed == 11)
    #expect(trial.retry(for: examples[1].key, at: now.addingTimeInterval(7)) == false)
    var old = trial
    #expect(old.retry(for: examples[0].key, at: now.addingTimeInterval(70)) == false)
    #expect(trial.retry(for: examples[0].key, at: now.addingTimeInterval(9)) == true)
    #expect(trial.retry(for: examples[0].key, at: now.addingTimeInterval(10)) == false)
    trial.update(at: now.addingTimeInterval(11))
    #expect(trial.completed == 12 && trial.phase == .success)
}
