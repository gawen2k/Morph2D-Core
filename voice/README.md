# Korean voice for the talking portraits

The Korean page makes its voice in the browser with [PulipTTS](https://github.com/heavyrain39/PulipTTS) v1.0.0. These files are loaded only after the visitor turns the voice on (about 10 MB, kept by the browser for the next visit). The text never leaves the device.

| File | From | License |
|---|---|---|
| `model.int8.onnx.gz`, `korean-g2p.js` | PulipTTS v1.0.0, unmodified | Apache-2.0 (`PulipTTS-LICENSE.txt`, `PulipTTS-NOTICE.txt`) |
| `ort.wasm.min.mjs`, `ort-wasm-simd-threaded.mjs`, `ort-wasm-simd-threaded.wasm.gz` | ONNX Runtime Web 1.20.1, unmodified (the wasm file is gzipped) | MIT (`onnxruntime-LICENSE.txt`, `onnxruntime-ThirdPartyNotices.txt`) |
| `worker.js` | this demo | same as Morph2D-Core |

The PulipTTS character illustrations are not covered by its license and are not used here. The three voices were designed from text descriptions; no recordings of real people were used. PulipTTS asks that the voices not be used for impersonation, phishing or disinformation.
