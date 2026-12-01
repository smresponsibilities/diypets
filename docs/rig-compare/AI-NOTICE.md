# Optional AI Photo Cutout (u2netp)
The deterministic import, palette quantizer, halo-removal option, and mask editor are independent of the AI mode.

The AI button explicitly downloads the small U²-Net model and ONNX Runtime Web in the isolated worker. No image or inference tensor is sent to a server. This is local inference, not a bundled offline model: first use requires internet access; the runtime and model require additional memory. CORS, WASM support, and actual inference have not been verified in a browser in this environment.

- Upstream model/code: https://github.com/xuebinqin/U-2-Net — Apache-2.0, Qin et al., U²-Net: Going Deeper with Nested U-Structure for Salient Object Detection, Pattern Recognition 106 (2020), 107404.
- ONNX distribution: https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx (rembg is MIT; model license is upstream Apache-2.0).
- Browser-accessible mirror pinned to commit cd3a3d6767a7859efea31ef0f2f373582cf06d82: https://huggingface.co/tomjackson2023/rembg/resolve/cd3a3d6767a7859efea31ef0f2f373582cf06d82/u2netp.onnx
- Expected model length: 4,574,861 bytes. SHA-256: 309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8. Download must match both before inference; no fallback to a different model.
- Reference model card and checksum: https://huggingface.co/nfa04/u2netp-onnx
- Runtime: https://github.com/microsoft/onnxruntime — MIT, onnxruntime-web@1.20.1 via version-pinned jsDelivr, one WASM thread; actual CDN and model download are not certified here.
- The 1px halo option removes bright, low-saturation pixels on the foreground perimeter; it is a heuristic that can remove genuine white outlines. Use the Restore brush if needed.
