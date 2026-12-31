import Foundation
import AgentProviders
import RingCore
import AppKit
import SwiftUI

/// Explicit read-only acceptance test. It exercises the same Console, Dashboard
/// and LED renderer as the app. No screenshots, labels, IDs, account details or
/// percentage values leave memory. Idle and turn checks never request quota.
@MainActor
enum LiveCheck {
    enum Mode: String, CaseIterable {
        case codex, shared, hooks, turns, idle
        var needsSocket: Bool { self == .shared || self == .turns || self == .idle }
    }

    struct Request {
        let mode: Mode
        let socket: URL?

        init?(_ args: [String]) {
            guard let raw = args.first, let mode = Mode(rawValue: raw),
                  args.count == (mode.needsSocket ? 2 : 1),
                  !mode.needsSocket || args[1].hasPrefix("/") else { return nil }
            self.mode = mode
            socket = mode.needsSocket ? URL(fileURLWithPath: args[1]) : nil
        }
    }

    static func log(_ line: String) {
        print("LightRing · " + line)
        fflush(stdout)
    }

    static func validPixels(_ state: RingSnapshot, quota: Quota, cap: UInt32) -> Bool {
        let leds = RingRenderer.rgb(state, milliseconds: 150, cap: cap)
        guard leds.count == 228, state.packet[3] == 1 else { return false }
        func count(_ start: Int, _ n: Int) -> Int {
            (start..<start+n).filter { i in leds[(3*i)...(3*i+2)].contains { $0 != 0 } }.count
        }
        for (offset, size, slot, window) in [(0, 36, 14, quota.short), (36, 24, 15, quota.weekly)] {
            let percentage = window?.remaining ?? 255
            guard Int(state.packet[slot]) == percentage else { return false }
            let expected = percentage == 0 || percentage == 255 ? 0 : max(1, (percentage * size + 50) / 100)
            guard count(offset, size) == expected else { return false }
            let marker = 3 * (offset == 0 ? 64 : 72)
            if percentage == 255 {
                guard leds[marker] > 0 && leds[marker+1] > 0 else { return false }
            } else if percentage == 0 {
                guard leds[marker] > 0 && leds[marker+1] == 0 else { return false }
            } else if leds[marker] != 0 { return false }
        }
        return true
    }

    // Use an unattached view, never a window or the desktop. Keep all pixels local.
    private static func render(_ model: Console) -> Bool {
        let screen = NSHostingView(rootView: Dashboard(model: model, pausedAt: 150)
                .environment(\.colorScheme, .dark).frame(width: 1030, height: 710))
        screen.frame = NSRect(x: 0, y: 0, width: 1030, height: 710)
        screen.appearance = NSAppearance(named: .darkAqua)
        screen.layoutSubtreeIfNeeded()
        guard let rep = screen.bitmapImageRepForCachingDisplay(in: screen.bounds) else { return false }
        screen.cacheDisplay(in: screen.bounds, to: rep)
        return rep.pixelsWide >= 1030 && rep.pixelsHigh >= 710 && rep.bitmapData != nil
    }

    static func stage(_ m: Console, _ row: AgentSession) -> Bool {
        guard m.monitorOnly && m.live, !m.onAir, !m.sending, m.draft == nil,
              m.selected?.key == row.key, m.selected?.canSend == false,
              m.selected?.phase == row.phase, m.frame.packet[2] == row.phase.rawValue,
              m.frame.packet[1] == 1, m.frame.packet[3] == 0
        else { return false }
        let pixels = RingRenderer.rgb(m.frame, milliseconds: 150, cap: m.cap)
        return pixels.count == 228 && pixels.contains { $0 != 0 } && render(m)
    }

    private static func exercise(_ m: Console, mode: Mode) async -> Bool {
        let end = ProcessInfo.processInfo.systemUptime + 55
        var targets: [AgentSession] = []
        var lastNote: String?
        repeat {
            try? await Task.sleep(for: .milliseconds(150))
            let rows = m.shelf.sessions
            if let note = m.diagnostics.first, note != lastNote {
                log(note)
                lastNote = note
                if mode.needsSocket, note.contains("套接字") || note.contains("握手失败") { return false }
            }
            guard !rows.contains(where: { $0.canSend || $0.source == .example }) else { return false }
            let codex = rows.filter { row in
                guard row.phase != .approval else { return false }
                if mode == .hooks { return row.source == .hook && row.phase != .unknown }
                if mode == .shared { return row.source == .shared && row.phase == .idle }
                return row.binding != nil
            }
            let required = mode == .shared ? 2 : 1
            if codex.count >= required,
               mode != .hooks || rows.contains(where: { $0.binding != nil && $0.phase != .approval }) {
                targets = Array(codex.prefix(required))
                break
            }
        } while ProcessInfo.processInfo.systemUptime < end
        if targets.isEmpty {
            let tally = Dictionary(grouping: m.shelf.sessions, by: \.source).map { "\($0.key.rawValue)=\($0.value.count)" }
            log("waiting expired · " + tally.sorted().joined(separator: " "))
            return false
        }
        let count = m.shelf.sessions.count
        m.select(targets[0].key)
        guard stage(m, targets[0]) else { log("phase render failed"); return false }
        var transitions = 0
        if targets.count > 1 {
            for row in Array(targets.dropFirst()) + [targets[0]] {
                let old = m.shelf.token
                for _ in 0..<count {
                    m.next()
                    if m.selected?.key == row.key { break }
                }
                guard m.shelf.token != old, stage(m, row) else { log("switch failed"); return false }
                transitions += 1
            }
        }
        log("live views=" + targets.map { $0.source.rawValue }.joined(separator: ",") + " switches=\(transitions)")
        if mode == .hooks && m.selected?.binding == nil {
            // A fresh session without an account index is for status only.
            guard let verified = m.shelf.sessions.first(where: { $0.binding != nil && $0.phase != .approval }) else {
                log("no verified Codex quota binding")
                return false
            }
            m.select(verified.key)
            log("quota source=separate indexed Codex session")
        }
        let request = ProcessInfo.processInfo.systemUptime
        m.query()
        while m.requesting && ProcessInfo.processInfo.systemUptime - request < 18 {
            try? await Task.sleep(for: .milliseconds(60))
        }
        guard m.showingQuota, let q = m.selected?.quota?.valid(at: Date()) else {
            let timeout = m.quotaIssue?.contains("超时") == true
            log("quota unavailable · overlay=\(m.showingQuota) pending=\(m.requesting) timeout=\(timeout)")
            if let issue = m.quotaIssue { log(issue) }
            return false
        }
        guard validPixels(m.frame, quota: q, cap: m.cap) else { log("quota LED mismatch"); return false }
        guard render(m) else { log("quota display failed"); return false }
        let elapsed = Int((ProcessInfo.processInfo.systemUptime - request) * 1000)
        log("Codex quota ms=\(elapsed) short=\(q.short != nil) weekly=\(q.weekly != nil) LED match=true")
        m.restore()
        guard !m.showingQuota, m.frame.packet[3] == 0, m.draft == nil, !m.sending else { return false }
        return true
    }

    static func run(_ request: Request) async -> Int32 {
        let mode = request.mode, url = request.socket
        // Keep target identifiers off the command line. The controller owns
        // both turns. This process only reads state and renders local frames.
        let targets: TurnCheck.Targets?
        if mode == .turns {
            guard let pair = TurnCheck.Targets.readFromPipe() else {
                log("turns requires two distinct target IDs on standard input")
                return 64
            }
            targets = pair
        } else { targets = nil }
        let bridge: AgentBridge
        if let targets, let url {
            bridge = AgentBridge.monitorTurns(socket: url, first: targets.a, second: targets.b)
        } else {
            bridge = AgentBridge.monitor(codexSocket: url)
        }
        guard await bridge.beginObservation() else {
            log("observer heartbeat unavailable")
            await bridge.shutdown()
            return 2
        }
        let model = Console(automate: targets != nil, pinnedSocket: url) { bridge }
        model.connect(monitor: true)
        log("observer ready")
        let completed: Bool
        if let targets {
            completed = await TurnCheck.run(model, targets: targets)
            let counts = await bridge.observationCounts()
            log("turns events service=\(counts.serviceEvents) files=\(counts.fileEvents) reads=\(counts.codexReads)" +
                " maintenance=\(counts.maintenanceReads) presence=\(counts.pulses)")
        } else if mode == .idle {
            // A single bounded wait leaves the ordinary event subscription and
            // its heartbeat running without adding a sampler or polling UI.
            try? await Task.sleep(for: .seconds(75))
            let counts = await bridge.observationCounts()
            completed = !Task.isCancelled && model.live && model.monitorOnly &&
                !model.requesting && !model.showingQuota && !model.sending && model.draft == nil &&
                counts.codexReads > 0 && counts.pulses > 0 && !model.shelf.sessions.isEmpty &&
                model.shelf.sessions.allSatisfy { $0.source == .shared && $0.phase == .idle && !$0.canSend }
            log("idle reads=\(counts.codexReads) presence=\(counts.pulses)")
        } else {
            completed = await exercise(model, mode: mode)
        }
        let ownsPulse = await bridge.ownsObservation()
        if !ownsPulse { log("observer heartbeat unavailable") }
        let result = completed && ownsPulse
        await bridge.shutdown()
        model.stop()
        log(result ? "PASS · read-only virtual ring" : "INCOMPLETE · read-only virtual ring")
        return result ? 0 : 2
    }
}
