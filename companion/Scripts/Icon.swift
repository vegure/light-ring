import AppKit

let folder = URL(fileURLWithPath: CommandLine.arguments[1])
for points in [16,32,128,256,512] {
    for ratio in [1, 2] {
        let n = points * ratio
        let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: n, pixelsHigh: n,
            bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
            colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        let ctx = NSGraphicsContext(bitmapImageRep: bitmap)!.cgContext
        ctx.scaleBy(x: CGFloat(n)/1024, y: CGFloat(n)/1024)
        ctx.addPath(CGPath(roundedRect: CGRect(x: 82,y: 82,width: 860,height: 860),
                           cornerWidth: 188, cornerHeight: 188, transform: nil))
        ctx.clip()
        let top = CGColor(red: 0.17, green: 0.20, blue: 0.25, alpha: 1)
        let bottom = CGColor(red: 0.035, green: 0.045, blue: 0.06, alpha: 1)
        ctx.drawLinearGradient(CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(),
            colors: [top,bottom] as CFArray, locations: [0,1])!,
            start: CGPoint(x: 512, y: 942), end: CGPoint(x: 512, y: 82), options: [])
        ctx.setLineCap(.round)
        let colors = [CGColor(red: 0.30, green: 0.99, blue: 0.81, alpha: 1),
                      CGColor(red: 0.38, green: 0.73, blue: 1, alpha: 1),
                      CGColor(red: 0.77, green: 0.61, blue: 1, alpha: 1)]
        for i in 0...2 {
            let sector = CGFloat(i) * 2.1 + 0.3
            ctx.setShadow(offset: .zero, blur: CGFloat(n) / 28, color: colors[i].copy(alpha: 0.48))
            ctx.setStrokeColor(colors[i])
            ctx.setLineWidth(points < 32 ? 62 : 44)
            ctx.addArc(center: CGPoint(x: 512, y: 512), radius: 304-CGFloat(i)*96,
                       startAngle: sector, endAngle: sector+5.32, clockwise: false)
            ctx.strokePath()
        }
        let name = "icon_\(points)x\(points)" + (ratio == 2 ? "@2x.png" : ".png")
        try bitmap.representation(using: .png, properties: [:])!.write(to: folder.appendingPathComponent(name))
    }
}
