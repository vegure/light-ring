import AgentProviders
import AppKit
import CoreGraphics
import QuartzCore
import RingCore
import SwiftUI

/// A complete cycle of the firmware *and* the preview sampling grid. A blue
/// orbit lasts 1.4 s, so at 24 Hz five orbits take exactly 168 samples.
struct RingLoop: Equatable {
    let clock: RingTimeline
    let frame: RingSnapshot
    let cap: UInt32
    let duration: TimeInterval

    init?(_ clock: RingTimeline, frame: RingSnapshot, cap: UInt32) {
        guard !clock.reduced else { return nil }
        switch clock.phase {
        case .running: duration = 7
        case .waitingService: duration = 2.5
        case .waitingUser: duration = 2
        case .idle: duration = 6
        default: return nil
        }
        self.clock = clock
        self.frame = frame
        self.cap = cap
    }

    struct Step: Equatable {
        let fraction: Double
        let light: RingLight
    }

    func tracks() -> [[Step]] {
        var lamps = Array(repeating: [Step](), count: RingRenderer.positions.count)
        let fps = Double(clock.fps)
        for i in 0..<Int(duration * fps) {
            let t = Double(i) / fps
            let ms = UInt32((t * 1000).rounded())
            // Exactly 1.2 s ends the pulse, including the fractional frame.
            let dark = clock.phase == .idle && ms >= 1200
            let bytes = RingRenderer.rgb(frame, milliseconds: dark ? 1200 : ms, cap: cap)
            let offset = (dark ? 1.2 : t) / duration
            for j in lamps.indices {
                // The shared current limiter may also change the progress LEDs.
                let light = RingLight(bytes, index: j)
                if lamps[j].last?.light != light {
                    lamps[j].append(Step(fraction: offset, light: light))
                }
            }
            if dark { break }
        }
        return lamps
    }
}

private enum RingBitmapPass: EnvironmentKey {
    static let defaultValue = false
}

private extension EnvironmentValues {
    var ringBitmapPass: Bool {
        get { self[RingBitmapPass.self] }
        set { self[RingBitmapPass.self] = newValue }
    }
}

/// One transparent tile per distinct RGB, shared by all 76 LEDs. The border
/// protects the outer edge of the 8.5-unit glow from texture filtering.
struct RingLight: Hashable {
    let r: UInt8, g: UInt8, b: UInt8
    init(_ rgb: [UInt8], index: Int) {
        let i = 3 * index
        r = rgb[i]
        g = rgb[i + 1]
        b = rgb[i + 2]
    }

    func draw(in context: inout GraphicsContext, at p: CGPoint, unit: CGFloat) {
        func circle(_ radius: CGFloat) -> Path {
            let s = radius * unit
            return Path(ellipseIn: CGRect(x: p.x - s, y: p.y - s, width: 2 * s, height: 2 * s))
        }
        let peak = max(r, g, b)
        guard peak > 0 else {
            context.fill(circle(1.1), with: .color(Color.white.opacity(0.048)))
            return
        }
        let intensity = min(1, 0.4 + sqrt(Double(peak) / 46))
        func gamma(_ n: UInt8) -> Double { pow(Double(n) / Double(peak), 0.68) }
        let color = Color(red: gamma(r), green: gamma(g), blue: gamma(b))
        // Only the CPU bitmap interpolates RGB through the transparent stop.
        // Native snapshots and the allocation fallback retain the original Canvas.
        let transparent = context.environment.ringBitmapPass ? color.opacity(0) : .clear
        context.drawLayer { glow in
            glow.blendMode = .plusLighter
            glow.fill(circle(8.5), with: .radialGradient(
                Gradient(colors: [color.opacity(0.62 * intensity), color.opacity(0.18 * intensity), transparent]),
                center: p, startRadius: 0, endRadius: unit * 8.5))
            glow.fill(circle(3.7), with: .radialGradient(
                Gradient(colors: [color.opacity(intensity), transparent]),
                center: p, startRadius: unit, endRadius: 3.7 * unit))
        }
        context.fill(circle(1.26), with: .color(color.opacity(intensity)))
        context.fill(circle(0.86), with: .color(.white.opacity(0.48 * intensity)))
    }
}

/// Keep the original Canvas drawing commands on an explicit, transparent
/// bitmap. The live face uses the display scale and the atlas uses pixel units.
@MainActor
enum RingBitmap {
    static func render<Content: View>(_ content: Content, size: CGSize, scale: CGFloat = 1) -> CGImage? {
        let width = ceil(size.width * scale), height = ceil(size.height * scale)
        // Validate floating-point values before conversion. Cap each surface at 64 MiB.
        guard scale.isFinite, scale > 0, width > 0, width <= 4096, height > 0, height <= 4096,
              let space = CGColorSpace(name: CGColorSpace.sRGB),
              let bitmap = CGContext(data: nil, width: Int(width), height: Int(height),
                                     bitsPerComponent: 8, bytesPerRow: 0, space: space,
                                     bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return nil }
        bitmap.clear(CGRect(x: 0, y: 0, width: width, height: height))
        bitmap.scaleBy(x: scale, y: scale)
        let renderer = ImageRenderer(content: content.environment(\.ringBitmapPass, true)
            .frame(width: size.width, height: size.height))
        renderer.scale = scale
        renderer.render(rasterizationScale: scale) { _, draw in draw(bitmap) }
        return bitmap.makeImage()
    }
}

struct RingAnimation: NSViewRepresentable {
    let loop: RingLoop
    let onFailure: (RingLoop) -> Void

    func makeNSView(context: Context) -> Lights { Lights() }
    func updateNSView(_ view: Lights, context: Context) {
        guard !view.install(loop) else { return }
        view.clear()
        // A failed allocation must never leave the previous session visible.
        DispatchQueue.main.async { onFailure(loop) }
    }
    static func dismantleNSView(_ view: Lights, coordinator: ()) { view.clear() }

    final class Lights: NSView {
        private var current: RingLoop?
        private var lamps = [CALayer]()
        override var isFlipped: Bool { true }
        override func hitTest(_ point: NSPoint) -> NSView? { nil }

        func clear() {
            current = nil
            for lamp in lamps {
                lamp.removeAllAnimations()
                lamp.removeFromSuperlayer()
            }
            lamps.removeAll()
        }

        override func layout() {
            super.layout()
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            let unit = min(bounds.width, bounds.height) / 90
            for (lamp, xy) in zip(lamps, RingRenderer.positions) {
                lamp.bounds = CGRect(x: 0, y: 0, width: 18 * unit, height: 18 * unit)
                lamp.position = CGPoint(x: bounds.midX + xy.x * unit, y: bounds.midY - xy.y * unit)
            }
            CATransaction.commit()
        }

        func install(_ loop: RingLoop) -> Bool {
            guard current != loop else { return true }
            wantsLayer = true
            guard let root = layer else { return false }
            let tracks = loop.tracks()
            let palette = Array(Set(tracks.joined().map(\.light)))
            let columns = Int(ceil(sqrt(Double(palette.count))))
            // The dashboard caps the ring at 440 pt. 10 px/unit covers 2x.
            let edge = CGFloat(columns * 180)
            let canvas = Canvas { ctx, _ in
                for (index, light) in palette.enumerated() {
                    let center = CGPoint(x: index % columns * 180 + 90, y: index / columns * 180 + 90)
                    light.draw(in: &ctx, at: center, unit: 10)
                }
            }
            guard let atlas = RingBitmap.render(canvas, size: CGSize(width: edge, height: edge)) else { return false }
            let side = 1 / CGFloat(columns)
            let tile = Dictionary(uniqueKeysWithValues: palette.enumerated().map { i, light in
                (light, CGRect(x: CGFloat(i % columns) * side, y: CGFloat(i / columns) * side,
                               width: side, height: side))
            })
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            defer { CATransaction.commit() }
            clear()
            current = loop
            let elapsed = max(0, Date().timeIntervalSince(loop.clock.began))
            let offset = elapsed.truncatingRemainder(dividingBy: loop.duration)
            let started = root.convertTime(CACurrentMediaTime() - offset, from: nil)
            for track in tracks {
                let lamp = CALayer()
                lamp.contents = atlas
                lamp.contentsRect = tile[track[0].light]!
                lamps.append(lamp)
                root.addSublayer(lamp)
                guard track.count > 1 else { continue }
                let animation = CAKeyframeAnimation(keyPath: "contentsRect")
                animation.calculationMode = .discrete
                animation.values = track.map { NSValue(rect: tile[$0.light]!) }
                // Discrete animations require one more key time than values.
                animation.keyTimes = track.map { NSNumber(value: $0.fraction) } + [1]
                animation.duration = loop.duration
                animation.repeatCount = .infinity
                animation.beginTime = started
                lamp.add(animation, forKey: "light")
            }
            needsLayout = true
            return true
        }
    }
}
