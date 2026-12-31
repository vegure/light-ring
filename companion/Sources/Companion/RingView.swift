import SwiftUI
import AgentProviders
import RingCore

enum Ink {
    static let ground = Color(red: 0.054, green: 0.064, blue: 0.080)
    static let paper = Color(red: 0.083, green: 0.096, blue: 0.118)
    static let layer = Color.white.opacity(0.047)
    static let line = Color.white.opacity(0.095)
    static let dim = Color(red: 0.635, green: 0.682, blue: 0.748)
    static let mint = Color(red: 0.41, green: 0.928, blue: 0.788)
    static let violet = Color(red: 0.738, green: 0.594, blue: 1.0)
    static let blue = Color(red: 0.37, green: 0.74, blue: 1)
    static let amber = Color(red: 1.0, green: 0.737, blue: 0.34)
    static func color(_ state: AgentPhase) -> Color {
        switch state {
        case .running: return blue
        case .waitingUser: return amber
        case .approval: return .orange
        case .waitingService: return violet
        case .success: return mint
        case .failed: return .red
        default: return dim
        }
    }
}

struct RingMark: View {
    var body: some View {
        ZStack {
            ForEach(0..<3) { i in
                Circle().trim(from: 0.03, to: 0.86)
                    .stroke(i == 1 ? Ink.blue : Ink.mint, style: StrokeStyle(lineWidth: 2.1, lineCap: .round))
                    .padding(CGFloat(i) * 4.8)
                    .rotationEffect(.degrees(Double(i) * 120 - 90))
            }
        }.frame(width: 30, height: 30)
    }
}

/// Wire-accurate RGB and CAD positions. Gamma and bloom here approximate how a
/// dim emitter looks on a display; they never change the transmitted packet.
struct RingFace: View {
    let snapshot: RingSnapshot
    let ms: UInt32
    let cap: UInt32
    let held: Bool
    enum Part { case complete, housing, controls }
    var part: Part = .complete

    var body: some View {
        Canvas { context, size in
            let unit = min(size.width, size.height) / 90
            let center = CGPoint(x: size.width/2, y: size.height/2)
            func circle(_ radius: CGFloat, _ p: CGPoint? = nil) -> Path {
                let pos = p ?? center
                let r = radius * unit
                return Path(ellipseIn: CGRect(x: pos.x-r, y: pos.y-r, width: 2*r, height: 2*r))
            }
            func face(_ radius: CGFloat, _ top: Double, _ bottom: Double) {
                context.fill(circle(radius), with: .linearGradient(
                    Gradient(colors: [Color(white: top),Color(white: bottom)]),
                    startPoint: CGPoint(x: size.width/3, y: 0), endPoint: CGPoint(x: size.width*0.7, y: size.height)))
            }
            if part != .controls {
                context.fill(circle(45), with: .radialGradient(Gradient(colors: [.black.opacity(0.85),.clear]),
                    center: center, startRadius: 33*unit, endRadius: 45*unit))
                face(42, 0.37, 0.085)
                face(41.55, 0.17, 0.045)
                face(40.4, 0.037, 0.13)
                face(40, 0.113, 0.055)
                for radius: CGFloat in [34,24,15] {
                    context.stroke(circle(radius), with: .color(.black.opacity(0.56)), lineWidth: 3.7*unit)
                    context.stroke(circle(radius), with: .color(Color(white: 0.13)), lineWidth: 3.2*unit)
                    context.stroke(circle(radius+1.63), with: .color(Color.white.opacity(0.11)), lineWidth: 0.16*unit)
                }
            }
            guard part != .housing else { return }
            if part == .complete {
                let bytes = RingRenderer.rgb(snapshot, milliseconds: ms, cap: cap)
                for (index, xy) in RingRenderer.positions.enumerated() {
                    let p = CGPoint(x: center.x + xy.x * unit, y: center.y - xy.y * unit)
                    RingLight(bytes, index: index).draw(in: &context, at: p, unit: unit)
                }
            }
            face(8.75, 0.025, 0.25)
            face(8.3, held ? 0.12 : 0.24, held ? 0.07 : 0.09)
            context.stroke(circle(7.45), with: .color(.white.opacity(0.08)), lineWidth: 0.15*unit)
            let jack = CGRect(x: center.x - 3.8*unit, y: center.y + 40.55*unit, width: 7.6*unit, height: 1.42*unit)
            context.fill(Path(roundedRect: jack, cornerRadius: 0.7*unit), with: .color(.black.opacity(0.87)))
        }
    }
}

struct PushToTalk: View {
    @ObservedObject var model: Console
    @GestureState private var dragStarted = false

    var body: some View {
        Image(systemName: model.receivingAudio ? "waveform" : "mic.fill")
            .font(.system(size: 21, weight: .medium))
            .foregroundStyle(model.receivingAudio ? Ink.mint : model.onAir ? Ink.dim : Color.white.opacity(model.ready ? 0.95 : 0.52))
            .frame(width: 58, height: 58)
            .contentShape(Circle())
            .gesture(DragGesture(minimumDistance: 0)
                .updating($dragStarted) { _, started, _ in
                    model.buttonDown(dragStarted: &started)
                }
                .onEnded { _ in model.buttonUp() })
            .onChange(of: dragStarted) { _, active in
                if !active { model.dragReset() }
            }
            .onDisappear { model.cancelCenter() }
            .help("单击切会话，双击查额度，按住半秒说话。")
            .accessibilityLabel("按键说话")
            .accessibilityAddTraits(.isButton)
            .accessibilityAction(named: "切换会话") { model.next() }
            .accessibilityAction(named: "查询额度") { model.query() }
            .accessibilityAction {
                if model.listening == .screen { model.release(.screen) } else { model.startSpeech(.screen) }
            }
    }
}

struct DisplayModeLabel: View {
    @ObservedObject var power: DisplayPower
    var body: some View {
        Text("虚拟环 · \(power.mode.title)")
            .help("窗口可见时接电使用标准模式，电池供电或系统低电量时省电。窗口不可见时停止绘制，继续同步状态。")
    }
}

/// Only live display surfaces are rasterized. Paused renders continue to use
/// the vector RingFace directly, as does the fallback on allocation failure.
private struct BitmapFace: View, Equatable {
    let face: RingFace
    let size: CGSize
    let scale: CGFloat

    nonisolated static func == (lhs: Self, rhs: Self) -> Bool {
        guard lhs.size == rhs.size, lhs.scale == rhs.scale else { return false }
        let a = lhs.face, b = rhs.face
        switch (a.part, b.part) {
        case (.housing, .housing): return true
        case (.controls, .controls): return a.held == b.held
        case (.complete, .complete):
            return a.held == b.held && a.snapshot == b.snapshot && a.ms == b.ms && a.cap == b.cap
        default: return false
        }
    }

    var body: some View {
        if size.width <= 0 || size.height <= 0 {
            Color.clear
        } else if let image = RingBitmap.render(face, size: size, scale: scale) {
            Image(decorative: image, scale: scale).resizable()
        } else {
            face
        }
    }
}

private struct LiveRing: View {
    @ObservedObject var power: DisplayPower
    private final class Fallback: ObservableObject {
        @Published var failedLoop: RingLoop?
    }
    @StateObject private var fallback = Fallback()
    @Environment(\.accessibilityReduceMotion) private var reduced
    @Environment(\.displayScale) private var scale
    let frame: RingSnapshot
    let began: Date
    let cap: UInt32
    let held: Bool

    private func bitmap(_ part: RingFace.Part = .complete, ms: UInt32 = 0) -> some View {
        let face = RingFace(snapshot: frame, ms: ms, cap: cap, held: held, part: part)
        return GeometryReader { proxy in
            BitmapFace(face: face, size: proxy.size, scale: scale).equatable()
        }
    }

    var body: some View {
        if power.mode == .background {
            Color.clear
        } else if let clock = RingTimeline(frame: frame, began: began, cap: cap,
                                           reduced: reduced, display: power.mode) {
            if let loop = RingLoop(clock, frame: frame, cap: cap), fallback.failedLoop != loop {
                ZStack {
                    bitmap(.housing)
                    RingAnimation(loop: loop) { fallback.failedLoop = $0 }
                        .allowsHitTesting(false).accessibilityHidden(true)
                    bitmap(.controls)
                }
            } else {
                TimelineView(clock) { tick in
                    let time = clock.previewTime(clock.milliseconds(at: tick.date))
                    bitmap(ms: time)
                }
                .id(clock)
            }
        } else {
            bitmap()
        }
    }
}

struct VirtualRing: View {
    @ObservedObject var model: Console
    var pausedAt: UInt32?
    var body: some View {
        ZStack {
            if let pausedAt {
                RingFace(snapshot: model.frame, ms: pausedAt, cap: model.cap, held: model.receivingAudio)
            } else {
                LiveRing(power: model.displayPower, frame: model.frame, began: model.began,
                         cap: model.cap, held: model.receivingAudio)
            }
            PushToTalk(model: model)
        }
        .aspectRatio(1, contentMode: .fit)
        .overlay(alignment: .topLeading) {
            if pausedAt == nil {
                DisplayModeLabel(power: model.displayPower).font(.caption).foregroundStyle(Ink.dim)
            }
        }
    }
}
