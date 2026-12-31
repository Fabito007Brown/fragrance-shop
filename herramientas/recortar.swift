import Foundation
import Vision
import CoreImage
import AppKit
// cut in out in out ... : recorta el sujeto con Vision (local) y guarda PNG con transparencia
let a = Array(CommandLine.arguments.dropFirst()); let ctx = CIContext()
var i = 0
while i + 1 < a.count {
  let (src, dst) = (a[i], a[i+1]); i += 2
  autoreleasepool {
    guard let ci = CIImage(contentsOf: URL(fileURLWithPath: src)) else { print("NOLEE", src); return }
    let h = VNImageRequestHandler(ciImage: ci); let r = VNGenerateForegroundInstanceMaskRequest()
    do { try h.perform([r])
      guard let o = r.results?.first else { print("SINSUJETO", src); return }
      let m = try o.generateScaledMaskForImage(forInstances: o.allInstances, from: h)
      let mi = CIImage(cvPixelBuffer: m)
      try ctx.writePNGRepresentation(of: mi, to: URL(fileURLWithPath: dst), format: .L8, colorSpace: CGColorSpace(name: CGColorSpace.linearGray)!)
    } catch { print("ERROR", src, error) }
  }
}
