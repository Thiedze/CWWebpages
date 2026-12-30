// Link preview image (1200 x 630) from a portrait poster: the poster centred on a blurred, darkened copy of itself.
//   ogimage <in> <out.jpg>
import CoreImage
import Foundation
import ImageIO
import UniformTypeIdentifiers

let W: CGFloat = 1200, H: CGFloat = 630, pad: CGFloat = 24
let srgb = CGColorSpace(name: CGColorSpace.sRGB)!
let ctx = CIContext(options: [.workingColorSpace: srgb, .outputColorSpace: srgb])
let a = CommandLine.arguments
guard a.count >= 3, let src = CIImage(contentsOf: URL(fileURLWithPath: a[1]), options: [.applyOrientationProperty: true]) else {
    FileHandle.standardError.write("usage: ogimage <in> <out.jpg>\n".data(using: .utf8)!); exit(1)
}
let img = src.transformed(by: CGAffineTransform(translationX: -src.extent.minX, y: -src.extent.minY))
let iw = img.extent.width, ih = img.extent.height

// background: cover the whole frame, blur, darken
let cover = max(W / iw, H / ih) * 1.1
var bg = img.transformed(by: CGAffineTransform(scaleX: cover, y: cover))
bg = bg.transformed(by: CGAffineTransform(translationX: (W - bg.extent.width) / 2, y: (H - bg.extent.height) / 2))
bg = bg.clampedToExtent().applyingGaussianBlur(sigma: 28)
bg = bg.applyingFilter("CIColorControls", parameters: [kCIInputBrightnessKey: -0.25, kCIInputSaturationKey: 1.1])

// foreground: fit the height, centred
let fit = (H - 2 * pad) / ih
var fg = img.transformed(by: CGAffineTransform(scaleX: fit, y: fit))
fg = fg.transformed(by: CGAffineTransform(translationX: (W - fg.extent.width) / 2, y: pad))

let out = fg.composited(over: bg).cropped(to: CGRect(x: 0, y: 0, width: W, height: H))
let cg = ctx.createCGImage(out, from: out.extent, format: .RGBA8, colorSpace: srgb)!
let dest = CGImageDestinationCreateWithURL(URL(fileURLWithPath: a[2]) as CFURL, UTType.jpeg.identifier as CFString, 1, nil)!
CGImageDestinationAddImage(dest, cg, [kCGImageDestinationLossyCompressionQuality: 0.86] as CFDictionary)
CGImageDestinationFinalize(dest)
print("\(Int(iw))x\(Int(ih)) -> \(cg.width)x\(cg.height)")
