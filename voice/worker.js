// PulipTTS in a worker: Korean text -> 24 kHz sound plus the real time of every syllable.
// The page sends where the files are (addresses, or the bytes themselves) and then the sentences.
let session, ort, queue = Promise.resolve();
const HOP = 256 / 24000, STORE = 'morph2d-pulip-1.0.0';
const link = (bytes, type = 'text/javascript') => URL.createObjectURL(new Blob([bytes], { type }));

async function load(files) {
  const names = Object.keys(files), got = {}, tell = () => postMessage({ got: Object.values(got).reduce((a, b) => a + b, 0) });
  const store = await self.caches?.open(STORE).catch(() => null);
  const one = async (name) => {
    const at = files[name];
    if (typeof at !== 'string') return at;
    const kept = await store?.match(at).catch(() => null);
    if (kept) return new Uint8Array(await kept.arrayBuffer());
    const res = await fetch(at);
    if (!res.ok) throw Error(`${name}: HTTP ${res.status}`);
    const parts = []; let n = 0, said = 0;
    for (const reader = res.body.getReader(); ;) {
      const { done, value } = await reader.read();
      if (done) break;
      parts.push(value); n += value.length; got[name] = n;
      if (n - said > 1e5) { said = n; tell(); }
    }
    const bytes = new Uint8Array(await new Blob(parts).arrayBuffer());
    await store?.put(at, new Response(bytes)).catch(() => {});
    return bytes;
  };
  return Object.fromEntries(await Promise.all(names.map(async (n) => [n, await one(n)])));
}

// some servers unpack .gz on the way, so the first two bytes decide
const unpack = async (a) => a[0] !== 0x1f || a[1] !== 0x8b ? a
  : new Uint8Array(await new Response(new Blob([a]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());

async function init(files) {
  const f = await load(files);
  await import(link(f.g2p));
  ort = await import(link(f.ort));
  const [wasm, model] = await Promise.all([unpack(f.wasm), unpack(f.model)]);
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.wasmPaths = { mjs: link(f.glue), wasm: link(wasm, 'application/wasm') };
  session = await ort.InferenceSession.create(model, { executionProviders: ['wasm'], graphOptimizationLevel: 'all' });
}

const i64 = (a) => new ort.Tensor('int64', BigInt64Array.from(a, BigInt), [1, a.length]);
const f32 = (v) => new ort.Tensor('float32', Float32Array.of(v), [1]);

async function speak({ text, voice, speed, pitch, range }) {
  const p = PulipG2P.phonemize(text);
  if (p.ids.length < 3) throw Error('nothing to read');
  const r = await session.run({
    tokens: i64(p.ids), stress: i64(p.stress), voice: new ort.Tensor('int64', BigInt64Array.of(BigInt(voice)), [1]),
    speed: f32(speed), pitch_shift: f32(pitch * .057762265), pitch_range: f32(range),
  });
  const x = r.audio.data, d = Array.from(r.durations.data, Number), total = d.reduce((a, b) => a + b, 0) * 256;
  if (total !== x.length) throw Error(`length ${total}/${x.length}`);
  // cut the silence at both ends
  let a = 0, b = x.length - 1;
  while (a < b && Math.abs(x[a]) < .008) a++;
  while (b > a && Math.abs(x[b]) < .008) b--;
  const from = Math.max(0, a - 600), pcm = x.slice(from, Math.min(x.length, b + 1320));
  for (let i = 0, n = Math.min(192, pcm.length); i < n; i++) pcm[pcm.length - 1 - i] *= i / n;
  // walk the tokens in the order phonemize() wrote them: onset (unless silent), vowel, coda
  let c = d[0] * HOP - from / 24000, k = 1;
  const next = () => { c += d[k++] * HOP; }, syl = [], rest = [];
  for (const ch of p.spokenText) {
    const u = ch.charCodeAt(0) - 0xAC00;
    if (ch === ' ') { if (p.ids[k] === 3) next(); continue; }
    if (u < 0 || u > 11171) { const t = c; next(); if (c - t > .09) rest.push(t); continue; }
    const s = { on: u / 588 | 0, vo: (u % 588) / 28 | 0, co: u % 28, t: c };
    if (s.on !== 11) next();
    s.v = c; next(); s.j = c; if (s.co) next(); s.e = c; syl.push(s);
  }
  if (k !== p.ids.length - 1) throw Error('token count');
  return { pcm, syl, rest, end: (b - from) / 24000 };
}

onmessage = ({ data: m }) => {
  queue = queue.then(async () => {
    try {
      if (m.init) { await init(m.init); postMessage({ id: m.id }); return; }
      const out = [];
      for (const p of m.parts) out.push(await speak(p));
      postMessage({ id: m.id, out }, out.map((o) => o.pcm.buffer));
    } catch (e) { postMessage({ id: m.id, err: String(e?.message || e) }); }
  });
};
