// Crop white or transparent margins from logos (macOS Core Image, no extra software).
//   trimwhite <in> <out.png> [padPercent]
import CoreImage
import Foundation
import ImageIO
import UniformTypeIdentifiers

let srgb = CGColorSpace(name: CGColorSpace.sRGB)!
let ctx = CIContext(options: [.workingColorSpace: srgb, .outputColorSpace: srgb])
let a = CommandLine.arguments
guard a.count >= 3, let img = CIImage(contentsOf: URL(fileURLWithPath: a[1]), options: [.applyOrientationProperty: true]) else {
    FileHandle.standardError.write("usage: trimwhite <in> <out.png> [padPercent]\n".data(using: .utf8)!); exit(1)
}
let pad = a.count > 3 ? Double(a[3]) ?? 4 : 4
let base = img.transformed(by: CGAffineTransform(translationX: -img.extent.minX, y: -img.extent.minY))
let W = Int(base.extent.width), H = Int(base.extent.height)
var px = [UInt8](repeating: 0, count: W * H * 4)
ctx.render(base, toBitmap: &px, rowBytes: W * 4, bounds: base.extent, format: .RGBA8, colorSpace: srgb)
func ink(_ x: Int, _ y: Int) -> Bool {
    let i = (y * W + x) * 4
    if px[i + 3] < 16 { return false }                         // transparent
    return !(px[i] > 238 && px[i + 1] > 238 && px[i + 2] > 238)  // near white
}
var top = 0, bottom = H - 1, left = 0, right = W - 1
func rowEmpty(_ y: Int) -> Bool { !(0..<W).contains { ink($0, y) } }
func colEmpty(_ x: Int) -> Bool { !(top...bottom).contains { ink(x, $0) } }
while top < bottom && rowEmpty(top) { top += 1 }
while bottom > top && rowEmpty(bottom) { bottom -= 1 }
while left < right && colEmpty(left) { left += 1 }
while right > left && colEmpty(right) { right -= 1 }
let p = Int(Double(max(right - left, bottom - top)) * pad / 100)
let x0 = max(0, left - p), x1 = min(W - 1, right + p), y0 = max(0, top - p), y1 = min(H - 1, bottom + p)
let rect = CGRect(x: x0, y: H - 1 - y1, width: x1 - x0 + 1, height: y1 - y0 + 1)   // Core Image y runs bottom up
let out = base.cropped(to: rect)
let cg = ctx.createCGImage(out, from: out.extent, format: .RGBA8, colorSpace: srgb)!
let dest = CGImageDestinationCreateWithURL(URL(fileURLWithPath: a[2]) as CFURL, UTType.png.identifier as CFString, 1, nil)!
CGImageDestinationAddImage(dest, cg, nil)
CGImageDestinationFinalize(dest)
print("\(W)x\(H) -> \(cg.width)x\(cg.height)")
