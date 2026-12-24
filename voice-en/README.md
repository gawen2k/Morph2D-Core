# English voices for the talking portraits

The English page makes its voices in the browser with [mesm-tts](https://huggingface.co/mesmertech/mesm-tts) (revision `40a3b2aa`). These files are loaded only after the visitor turns the voice on: about 5 MB for the first speaker and about 5 MB for each of the other three, kept by the browser for the next visit. The text never leaves the device.

| File | From | License |
|---|---|---|
| `everly.pdn.gz`, `maeve.pdn.gz`, `hadley.pdn.gz`, `bryony.pdn.gz` | mesm-tts voices for A, B, C and D, unmodified (gzipped) | Apache-2.0 (`mesm-tts-LICENSE.txt`, `mesm-tts-NOTICE.txt`) |
| `pdn.wasm.gz` | mesm-tts engine, unmodified (gzipped) | Apache-2.0 (same files) |
| `worker.js` | this demo; the loading steps follow `pdn.mjs` of mesm-tts | Apache-2.0 (same files) |

The lines are fixed, so their phonemes were made ahead of time with the [misaki](https://github.com/hexgrad/misaki) (Apache-2.0) front end that comes with mesm-tts and are kept in the page. No dictionary and no eSpeak NG is included.

The worker sets the pitch curve of the model for each expression, and the page adds pauses, loudness and brightness. The voices are synthetic. mesm-tts asks that they not be used to impersonate a real person or to mislead listeners about who is speaking.
