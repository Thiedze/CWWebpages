// Image helper for the 42volt build (macOS Core Image, no extra software).
//
//   imgtool info  <in>                                       -> "width height"
//   imgtool fit   <in> <out.png> <maxWidth> <enhance 0|1>
//   imgtool cover <in> <out.png> <width> <height> <fx> <fy> <enhance 0|1>
//   imgtool sheet <out.jpg> <cols> <tile> <label=path> ...
//
// Orientation from EXIF is applied, so the output is always upright.
// "enhance" applies Apple's automatic adjustments (exposure, contrast,
// vibrance, white balance on faces), the same as "Enhance" in Photos.
// fx/fy (0...1, from top left) is the point the cover crop keeps in view.

import CoreImage
import CoreText
import Foundation
import ImageIO
import UniformTypeIdentifiers

let srgb = CGColorSpace(name: CGColorSpace.sRGB)!
let ctx = CIContext(options: [.workingColorSpace: srgb, .outputColorSpace: srgb])

func fail(_ msg: String) -> Never {
    FileHandle.standardError.write((msg + "\n").data(using: .utf8)!)
    exit(1)
}

func load(_ path: String) -> CIImage {
    guard let img = CIImage(contentsOf: URL(fileURLWithPath: path), options: [.applyOrientationProperty: true]) else {
        fail("cannot read \(path)")
    }
    return normalized(img)
}

func normalized(_ img: CIImage) -> CIImage {
    img.transformed(by: CGAffineTransform(translationX: -img.extent.origin.x, y: -img.extent.origin.y))
}

func enhance(_ img: CIImage) -> CIImage {
    var out = img
    for f in img.autoAdjustmentFilters(options: [.redEye: false]) {
        f.setValue(out, forKey: kCIInputImageKey)
        if let o = f.outputImage { out = o }
    }
    return normalized(out.cropped(to: img.extent))
}

func scaled(_ img: CIImage, width: CGFloat) -> CIImage {
    let s = width / img.extent.width
    if s >= 1 { return img }
    let f = CIFilter(name: "CILanczosScaleTransform")!
    f.setValue(img, forKey: kCIInputImageKey)
    f.setValue(s, forKey: kCIInputScaleKey)
    f.setValue(1.0, forKey: kCIInputAspectRatioKey)
    let out = f.outputImage!
    // Lanczos can produce a fractional extent; snap to whole pixels
    let r = CGRect(x: 0, y: 0, width: floor(out.extent.width), height: floor(out.extent.height))
    return normalized(out).cropped(to: r)
}

func writePNG(_ img: CIImage, _ path: String) {
    do {
        try ctx.writePNGRepresentation(of: img, to: URL(fileURLWithPath: path), format: .RGBA8, colorSpace: srgb)
    } catch { fail("cannot write \(path): \(error)") }
}

let args = CommandLine.arguments
guard args.count >= 2 else { fail("usage: imgtool info|fit|cover|sheet ...") }

switch args[1] {
case "info":
    let img = load(args[2])
    print(Int(img.extent.width), Int(img.extent.height))

case "fit":
    var img = load(args[2])
    if args[5] == "1" { img = enhance(img) }
    writePNG(scaled(img, width: CGFloat(Double(args[4])!)), args[3])

case "cover":
    var img = load(args[2])
    if args[8] == "1" { img = enhance(img) }
    let tw = CGFloat(Double(args[4])!), th = CGFloat(Double(args[5])!)
    let fx = CGFloat(Double(args[6])!), fy = CGFloat(Double(args[7])!)
    let W = img.extent.width, H = img.extent.height
    let aspect = tw / th
    var cw = W, ch = W / aspect
    if ch > H { ch = H; cw = H * aspect }
    let x = min(max(fx * W - cw / 2, 0), W - cw)
    let yTop = min(max(fy * H - ch / 2, 0), H - ch)
    let crop = CGRect(x: x, y: H - yTop - ch, width: cw, height: ch).integral
    writePNG(scaled(normalized(img.cropped(to: crop)), width: tw), args[3])

case "trim":
    // remove black letterbox/pillarbox bars (video posters)
    let img = load(args[2])
    let W = Int(img.extent.width), H = Int(img.extent.height)
    var px = [UInt8](repeating: 0, count: W * H * 4)
    ctx.render(img, toBitmap: &px, rowBytes: W * 4, bounds: img.extent, format: .RGBA8, colorSpace: srgb)
    func bright(_ x: Int, _ y: Int) -> Int { let i = (y * W + x) * 4; return Int(px[i]) + Int(px[i + 1]) + Int(px[i + 2]) }
    func rowDark(_ y: Int) -> Bool { (0..<W).filter { bright($0, y) > 60 }.count < W / 50 }
    func colDark(_ x: Int) -> Bool { (0..<H).filter { bright(x, $0) > 60 }.count < H / 50 }
    var top = 0, bottom = H - 1, left = 0, right = W - 1
    while top < H / 3 && rowDark(top) { top += 1 }
    while bottom > H * 2 / 3 && rowDark(bottom) { bottom -= 1 }
    while left < W / 3 && colDark(left) { left += 1 }
    while right > W * 2 / 3 && colDark(right) { right -= 1 }
    // bitmap rows run top to bottom, Core Image y runs bottom to top
    let r = CGRect(x: left, y: H - 1 - bottom, width: right - left + 1, height: bottom - top + 1)
    writePNG(normalized(img.cropped(to: r)), args[3])

case "sheet":
    let cols = Int(args[3])!, tile = CGFloat(Double(args[4])!)
    let items = args.dropFirst(5).map { a -> (String, String) in
        let i = a.firstIndex(of: "=")!
        return (String(a[..<i]), String(a[a.index(after: i)...]))
    }
    let labelH: CGFloat = 30, pad: CGFloat = 10
    let rows = (items.count + cols - 1) / cols
    let W = Int(CGFloat(cols) * (tile + pad) + pad)
    let H = Int(CGFloat(rows) * (tile + labelH + pad) + pad)
    let cg = CGContext(data: nil, width: W, height: H, bitsPerComponent: 8, bytesPerRow: 0, space: srgb,
                       bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    cg.setFillColor(CGColor(gray: 0.15, alpha: 1))
    cg.fill(CGRect(x: 0, y: 0, width: W, height: H))
    let font = CTFontCreateWithName("Helvetica-Bold" as CFString, 20, nil)
    for (i, item) in items.enumerated() {
        let col = i % cols, row = i / cols
        let x0 = pad + CGFloat(col) * (tile + pad)
        let yTop = pad + CGFloat(row) * (tile + labelH + pad)
        let img = load(item.1)
        let s = min(tile / img.extent.width, tile / img.extent.height)
        let w = img.extent.width * s, h = img.extent.height * s
        if let cgimg = ctx.createCGImage(scaled(img, width: w), from: CGRect(x: 0, y: 0, width: floor(w), height: floor(h))) {
            let rect = CGRect(x: x0 + (tile - w) / 2, y: CGFloat(H) - yTop - tile + (tile - h) / 2, width: w, height: h)
            cg.draw(cgimg, in: rect)
        }
        let attr = NSAttributedString(string: item.0, attributes: [
            NSAttributedString.Key(kCTFontAttributeName as String): font,
            NSAttributedString.Key(kCTForegroundColorAttributeName as String): CGColor(red: 1, green: 0.6, blue: 0.2, alpha: 1),
        ])
        let line = CTLineCreateWithAttributedString(attr)
        cg.textPosition = CGPoint(x: x0, y: CGFloat(H) - yTop - tile - 22)
        CTLineDraw(line, cg)
    }
    let out = cg.makeImage()!
    let dest = CGImageDestinationCreateWithURL(URL(fileURLWithPath: args[2]) as CFURL, UTType.jpeg.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(dest, out, [kCGImageDestinationLossyCompressionQuality: 0.85] as CFDictionary)
    CGImageDestinationFinalize(dest)

default:
    fail("unknown command \(args[1])")
}
