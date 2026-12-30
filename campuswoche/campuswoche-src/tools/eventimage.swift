// Event image for Eventfrog (1920 x 1080): the logo, recoloured light, on a dark background with teal and pink glows
// in the style of the 2027 flyer.
//   eventimage <logo.png with alpha> <out.jpg>
import CoreImage
import Foundation
import ImageIO
import UniformTypeIdentifiers

let W: CGFloat = 1920, H: CGFloat = 1080
let srgb = CGColorSpace(name: CGColorSpace.sRGB)!
let ctx = CIContext(options: [.workingColorSpace: srgb, .outputColorSpace: srgb])
let a = CommandLine.arguments
guard a.count >= 3, let src = CIImage(contentsOf: URL(fileURLWithPath: a[1])) else {
    FileHandle.standardError.write("usage: eventimage <logo.png> <out.jpg>\n".data(using: .utf8)!); exit(1)
}
let frame = CGRect(x: 0, y: 0, width: W, height: H)
func color(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat, _ al: CGFloat = 1) -> CIColor { CIColor(red: r, green: g, blue: b, alpha: al, colorSpace: srgb)! }
func glow(_ x: CGFloat, _ y: CGFloat, _ radius: CGFloat, _ c: CIColor) -> CIImage {
    CIFilter(name: "CIRadialGradient", parameters: [
        "inputCenter": CIVector(x: x, y: y), "inputRadius0": 0, "inputRadius1": radius,
        "inputColor0": c, "inputColor1": color(c.red, c.green, c.blue, 0)])!.outputImage!.cropped(to: frame)
}

// background: near black navy plus two soft glows (teal left, pink right)
var bg = CIImage(color: color(0.035, 0.035, 0.075)).cropped(to: frame)
bg = glow(W * 0.18, H * 0.30, 900, color(0.06, 0.62, 0.62, 0.55)).composited(over: bg)
bg = glow(W * 0.85, H * 0.75, 900, color(0.86, 0.12, 0.62, 0.45)).composited(over: bg)

// logo: keep the shape (alpha), paint it light mint like the flyer lettering
let logo = src.transformed(by: CGAffineTransform(translationX: -src.extent.minX, y: -src.extent.minY))
let tint = CIImage(color: color(0.80, 1.0, 0.95)).cropped(to: logo.extent)
let mask = logo.applyingFilter("CIColorMatrix", parameters: [
    "inputRVector": CIVector(x: 0, y: 0, z: 0, w: 0), "inputGVector": CIVector(x: 0, y: 0, z: 0, w: 0),
    "inputBVector": CIVector(x: 0, y: 0, z: 0, w: 0), "inputAVector": CIVector(x: 0, y: 0, z: 0, w: 1),
    "inputBiasVector": CIVector(x: 1, y: 1, z: 1, w: 0)])
let light = tint.applyingFilter("CIBlendWithAlphaMask", parameters: [kCIInputBackgroundImageKey: CIImage.empty(), kCIInputMaskImageKey: mask])
let scale = W * 0.66 / logo.extent.width
var placed = light.transformed(by: CGAffineTransform(scaleX: scale, y: scale))
placed = placed.transformed(by: CGAffineTransform(translationX: (W - placed.extent.width) / 2, y: (H - placed.extent.height) / 2))
let halo = placed.clampedToExtent().cropped(to: placed.extent.insetBy(dx: -80, dy: -80)).applyingGaussianBlur(sigma: 18)
    .applyingFilter("CIColorMatrix", parameters: ["inputAVector": CIVector(x: 0, y: 0, z: 0, w: 0.55)])

let out = placed.composited(over: halo.composited(over: bg)).cropped(to: frame)
let cg = ctx.createCGImage(out, from: frame, format: .RGBA8, colorSpace: srgb)!
let dest = CGImageDestinationCreateWithURL(URL(fileURLWithPath: a[2]) as CFURL, UTType.jpeg.identifier as CFString, 1, nil)!
CGImageDestinationAddImage(dest, cg, [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
CGImageDestinationFinalize(dest)
print("logo \(Int(logo.extent.width))x\(Int(logo.extent.height)) -> \(cg.width)x\(cg.height)")
