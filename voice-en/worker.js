// mesm-tts in a worker: phoneme ids -> 24 kHz sound plus the real length of every phoneme.
// The page sends where the files are (addresses, or the bytes themselves), then the sentences. A voice is loaded when it first speaks.
// The loading steps follow pdn.mjs of mesm-tts (Apache-2.0, see mesm-tts-LICENSE.txt and mesm-tts-NOTICE.txt).
const STORE = 'morph2d-mesm-1', FRAME = 300;   // samples in one step of the length and pitch curves
const voices = {};
let files, wasm, store, queue = Promise.resolve();

const unpack = async (a) => a[0] !== 0x1f || a[1] !== 0x8b ? a
  : new Uint8Array(await new Response(new Blob([a]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());

async function load(name, tell) {
  const at = files[name];
  if (typeof at !== 'string') return unpack(at);
  const kept = await store?.match(at).catch(() => null);
  if (kept) return unpack(new Uint8Array(await kept.arrayBuffer()));
  const res = await fetch(at);
  if (!res.ok) throw Error(`${name}: HTTP ${res.status}`);
  const parts = []; let n = 0, said = 0;
  for (const reader = res.body.getReader(); ;) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value); n += value.length;
    if (tell && n - said > 1e5) { said = n; postMessage({ got: n }); }
  }
  const bytes = new Uint8Array(await new Blob(parts).arrayBuffer());
  await store?.put(at, new Response(bytes)).catch(() => {});
  return unpack(bytes);
}

// one engine for each voice: the settings and weights of a .pdn file go into the memory of its own copy of the program
async function start(name) {
  const [code, pdn] = await Promise.all([wasm, load(name, true)]);
  const ex = (await WebAssembly.instantiate(code, {})).exports;
  if (String.fromCharCode(...pdn.subarray(0, 4)) !== 'PDN1') throw Error(`${name}: not a voice file`);
  const n = new DataView(pdn.buffer, pdn.byteOffset).getUint32(4, true);
  const { cfg, tensors } = JSON.parse(new TextDecoder().decode(pdn.subarray(8, 8 + n)));
  const put = (a) => { const p = ex.pdn_alloc(a.byteLength); new Uint8Array(ex.memory.buffer).set(new Uint8Array(a.buffer, a.byteOffset, a.byteLength), p); return p; };
  const type = { f32: 0, f16: 1, q8: 2, q4: 3, i32: 4, q6: 5 }, list = new Uint8Array(64 * tensors.length), view = new DataView(list.buffer);
  tensors.forEach((t, i) => {
    list.set(new TextEncoder().encode(t.name).subarray(0, 23), 64 * i);
    const size = t.shape ? t.shape.reduce((a, b) => a * b, 1) : t.rows * t.cols, [rows, cols] = t.rows ? [t.rows, t.cols] : [1, size];
    [type[t.dtype], rows, cols, t.off, t.bits || 0, t.group || 0, t.ngroups || 0, t.soff || 0, size].forEach((v, k) => view.setInt32(64 * i + 24 + 4 * k, v, true));
  });
  const weights = put(pdn.subarray(8 + n)), table = put(list), whole = put(Int32Array.from([...cfg.icfg, 0, 0, 0, 0, 0, 0, 0, 0])), real = put(Float32Array.from(cfg.fcfg));
  const input = ex.pdn_alloc(4 * cfg.text.max_pos);
  if (ex.pdn_init(weights, table, tensors.length, whole, real)) throw Error(`${name}: weights are missing`);
  return { ex, input, max: cfg.text.max_pos };
}
const voice = (name) => voices[name] ??= start(name).catch((e) => { delete voices[name]; throw e; });

async function speak({ ids, voice: name, speed, pitch, range, gain }) {
  const { ex, input, max } = await voice(name);
  if (ids.length > max) throw Error('sentence too long');
  new Int32Array(ex.memory.buffer).set(ids, input >> 2);
  ex.pdn_noise_mode(0, 1);
  const steps = 2 * ex.pdn_text(input, ids.length, speed), d = Array.from(new Int32Array(ex.memory.buffer, ex.pdn_durs(), ids.length));
  if (Math.abs(d.reduce((a, b) => a + b, 0) - steps) > 2) throw Error('phoneme lengths do not fit the sound');
  // bend the pitch curve (Hz, 0 or very low where there is no voice) before the sound is made from it
  const f0 = new Float32Array(ex.memory.buffer, ex.pdn_dbg(1), steps), on = f0.filter((v) => v > 60);
  const mean = Math.exp(on.reduce((a, v) => a + Math.log(v), 0) / Math.max(1, on.length)), up = 2 ** (pitch / 12);
  if (pitch || range !== 1) for (let i = 0; i < steps; i++) if (f0[i] > 60) f0[i] = Math.min(420, Math.max(75, mean * up * (f0[i] / mean) ** range));
  const count = ex.pdn_decode(), x = new Float32Array(ex.memory.buffer, ex.pdn_wave(), count).slice();
  // cut the silence at both ends
  let a = 0, b = count - 1;
  while (a < b && Math.abs(x[a]) < .006) a++;
  while (b > a && Math.abs(x[b]) < .006) b--;
  const from = Math.max(0, a - 600), pcm = x.slice(from, Math.min(count, b + 1320));
  for (let i = 0; i < pcm.length; i++) pcm[i] *= gain;
  for (let i = 0, n = Math.min(192, pcm.length); i < n; i++) pcm[pcm.length - 1 - i] *= i / n;
  let at = -from; const t = d.map((v) => { const s = at / 24000; at += v * FRAME; return s; });
  return { pcm, t, end: (b - from) / 24000, f0: Math.round(mean) };
}

onmessage = ({ data: m }) => {
  queue = queue.then(async () => {
    try {
      if (m.init) {
        files = m.init; store = await self.caches?.open(STORE).catch(() => null);
        wasm ??= load('wasm').then((b) => WebAssembly.compile(b)); wasm.catch(() => { wasm = null; });
        await voice(m.first); postMessage({ id: m.id }); return;
      }
      const out = [];
      for (const p of m.parts) out.push(await speak(p));
      postMessage({ id: m.id, out }, out.map((o) => o.pcm.buffer));
    } catch (e) { postMessage({ id: m.id, err: String(e?.message || e) }); }
  });
};
