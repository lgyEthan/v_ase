import AppKit

// Finder places the real installer at (204, 152). Both resolutions must
// have the same point size, including on external, non-Retina displays.
let size = NSSize(width: 408, height: 328)
let reps = [1, 2].map { scale -> NSBitmapImageRep in
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 408*scale, pixelsHigh: 328*scale,
                               bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                               colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    rep.size = size
    NSGraphicsContext.saveGraphicsState()
    defer { NSGraphicsContext.restoreGraphicsState() }
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let bounds = NSRect(origin: .zero, size: size)
    NSGradient(starting: NSColor(srgbRed: 0.93, green: 0.95, blue: 0.98, alpha: 1),
               ending: NSColor.white)!.draw(in: bounds, angle: 90)
    func line(_ text: String, y: CGFloat, font: NSFont, color: NSColor) {
        let attrs: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: color]
        let dim = text.size(withAttributes: attrs)
        text.draw(at: NSPoint(x: round((size.width-dim.width)/2), y: size.height-y-dim.height),
                  withAttributes: attrs)
    }
    let ink = NSColor(srgbRed: 0.13, green: 0.18, blue: 0.27, alpha: 1)
    let muted = NSColor(srgbRed: 0.26, green: 0.34, blue: 0.45, alpha: 1)
    line("Double-click to install", y: 21, font: .systemFont(ofSize: 22, weight: .semibold), color: ink)
    line("아래 아이콘을 두 번 클릭하세요", y: 52, font: .systemFont(ofSize: 14), color: muted)
    line("The installer puts v_ase in Applications.", y: 265, font: .systemFont(ofSize: 13), color: ink)
    line("응용 프로그램 폴더에 v_ase를 설치합니다.", y: 286, font: .systemFont(ofSize: 13), color: muted)
    return rep
}
let data = NSBitmapImageRep.representationOfImageReps(in: reps, using: .tiff, properties: [:])!
try data.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
