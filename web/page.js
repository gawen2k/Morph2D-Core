// The page around one figure: opens character files, draws them with WebGL and passes the controls on.
const $ = id => document.getElementById(id), clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const calm = matchMedia('(prefers-reduced-motion:reduce)').matches;

// ---- words and icons ----
const WORDS = {
  ko: { open: '인물·동작 파일 열기', drop: '여기에 놓기', empty: '인물 파일(.m2c)을 끌어다 놓거나 열어 주세요. 파일은 이 화면 안에서만 쓰입니다.', language: 'English', idle: '대기 동작', home: '처음 자세', adjust: '조절', expression: '표정', gesture: '동작', speech: '말하기', line: '할 말을 쓰세요. {기쁨}처럼 표정을 넣을 수 있어요', speak: '말하기', hush: '그만 말하기', record: '녹음 파일 붙이기', unrecord: '녹음 파일 떼기: ', cursor: '시선: 커서와 손가락', viewer: '시선: 보는 사람', free: '시선: 직접 조절', voice: '기기 목소리', noVoice: '이 기기에서는 목소리를 쓸 수 없어 입만 움직입니다', yaw: '고개 좌우', pitch: '고개 상하', tilt: '고개 기울임', gaze_x: '눈 좌우', gaze_y: '눈 상하', wind: '바람', strength: '동작 세기', added: '추가한 동작: ', skipped: '이 인물에 없는 움직임은 빠집니다: ', failed: '열지 못했습니다: ', kind: '열 수 있는 파일은 .m2c, .motion과 녹음 파일입니다', figure: '인물', sample: '{smile}안녕하세요. {joy}만나서 정말 반가워요! {calm}오늘은 어떻게 지내셨어요?', lost: '그래픽 장치가 초기화되어 다시 여는 중입니다' },
  en: { open: 'Open character or motion files', drop: 'Drop here', empty: 'Drop or open a character file (.m2c). It stays inside this page.', language: '한국어', idle: 'Idle motion', home: 'Back to rest', adjust: 'Adjust', expression: 'Expressions', gesture: 'Gestures', speech: 'Speech', line: 'Type a line. {Joy} changes the expression', speak: 'Speak', hush: 'Stop speaking', record: 'Attach a recording', unrecord: 'Detach the recording: ', cursor: 'Gaze: pointer', viewer: 'Gaze: at you', free: 'Gaze: by hand', voice: 'Voice of this device', noVoice: 'No voice on this device, so only the mouth moves', yaw: 'Head turn', pitch: 'Head up and down', tilt: 'Head tilt', gaze_x: 'Eyes sideways', gaze_y: 'Eyes up and down', wind: 'Wind', strength: 'Strength', added: 'Added: ', skipped: 'Left out, this figure cannot do it: ', failed: 'Could not open: ', kind: 'This page opens .m2c, .motion and audio files', figure: 'Figure', sample: "{smile}Hello there. {joy}It's so good to see you! {calm}How has your day been?", lost: 'The graphics device was reset, opening again' },
};
const face = (brow, mouth, eyes = '<path d="M8.6 10.6v.9M15.4 10.6v.9"/>') => `<circle cx="12" cy="12" r="9"/>${eyes}<path d="${brow}"/><path d="${mouth}"/>`;
const ICONS = {
  open: '<path d="M4 19V6h6l2 2.5h8V19zM12 16v-5M9.8 13L12 10.8l2.2 2.2"/>', add: '<path d="M12 5v14M5 12h14"/>', home: '<path d="M5 12a7 7 0 1 0 2.2-5.1M5 4v4h4"/>',
  idle: '<path d="M3 9c3-4 6 4 9 0s6 4 9 0M3 15c3-4 6 4 9 0s6 4 9 0"/>', adjust: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  speak: '<path d="M8 5l11 7-11 7z"/>', hush: '<path d="M7 7h10v10H7z"/>', record: '<path d="M12 4a2.5 2.5 0 0 1 2.5 2.5v5a2.5 2.5 0 0 1-5 0v-5A2.5 2.5 0 0 1 12 4zM6.5 11.5a5.5 5.5 0 0 0 11 0M12 17v3"/>', speech: '<path d="M4 5h16v11h-9l-4 3.5V16H4z"/><path d="M8 10.5h.01M12 10.5h.01M16 10.5h.01"/>',
  voice: '<path d="M4 9.5v5h3.5L12 18V6L7.5 9.5zM15.5 9a4 4 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11"/>', mute: '<path d="M4 9.5v5h3.5L12 18V6L7.5 9.5zM16 9.5l5 5M21 9.5l-5 5"/>',
  cursor: '<path d="M6 4l12 7-5.5 1.5L10 18z"/>', viewer: '<path d="M2.5 12c4-7 15-7 19 0-4 7-15 7-19 0z"/><circle cx="12" cy="12" r="2.8"/>', free: '<circle cx="12" cy="12" r="2"/><path d="M12 3v4M12 17v4M3 12h4M17 12h4M10.5 4.5L12 3l1.5 1.5M10.5 19.5L12 21l1.5-1.5M4.5 10.5L3 12l1.5 1.5M19.5 10.5L21 12l-1.5 1.5"/>',
  yaw: '<path d="M3 12h18M6 9l-3 3 3 3M18 9l3 3-3 3"/>', pitch: '<path d="M12 3v18M9 6l3-3 3 3M9 18l3 3 3-3"/>', tilt: '<path d="M4 14a8.5 8.5 0 0 1 16 0M4 9.5V14h4.5M20 9.5V14h-4.5"/><path d="M12 14v5"/>',
  gaze_x: '<path d="M2.5 12c4-6 15-6 19 0-4 6-15 6-19 0z"/><path d="M9 12h6M10.5 10.5L9 12l1.5 1.5M13.5 10.5L15 12l-1.5 1.5"/>', gaze_y: '<path d="M2.5 12c4-7 15-7 19 0-4 7-15 7-19 0z"/><path d="M12 9v6M10.5 10.5L12 9l1.5 1.5M10.5 13.5L12 15l1.5-1.5"/>',
  wind: '<path d="M3 9h11a2.5 2.5 0 1 0-2.5-2.5M3 13h15a2.5 2.5 0 1 1-2.5 2.5M3 17h7"/>', strength: '<path d="M4 18h3v-4H4zM10.5 18h3V10h-3zM17 18h3V6h-3z"/>', action: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16v4M17 18h4"/>',
  calm: face('M7 8h2.6M14.4 8H17', 'M9 16h6'), smile: face('M7 8q1.3-1 2.6 0M14.4 8q1.3-1 2.6 0', 'M8 14.5q4 4 8 0'), joy: face('', 'M7.5 13.8h9q-.8 4.4-4.5 4.4t-4.5-4.4z', '<path d="M6.8 10.8q1.6-2.4 3.2 0M14 10.8q1.6-2.4 3.2 0"/>'), fake_smile: face('M7 7.2q1.3-1.3 2.6 0M14.4 7.2q1.3-1.3 2.6 0', 'M7.6 14h8.8q-.7 3.2-4.4 3.2T7.6 14zM8.2 15.5h7.6'), surprise: face('M7 7.2q1.3-1.3 2.6 0M14.4 7.2q1.3-1.3 2.6 0', 'M12 14.2a1.7 2 0 1 0 .01 0z'), worry: face('M7 8.8l2.6-1.5M17 8.8l-2.6-1.5', 'M8.8 16.6q3.2-2.8 6.4 0'), angry: face('M7 7.2l2.8 1.6M17 7.2l-2.8 1.6', 'M9 16.4q3-1.8 6 0'),
  sad: face('M7 9l2.6-1.8M17 9l-2.6-1.8', 'M9 16.8q3-2.4 6 0', '<path d="M7.4 11.2h2.4M14.2 11.2h2.4M16 13.4c-1 1.4-1 2.2 0 2.2s1-.8 0-2.2z"/>'), shy: face('M7 8.2l2.6-.8M17 8.2l-2.6-.8', 'M10 15.8q2 1.2 4 0', '<path d="M7.4 10.8q1.2 1 2.4 0M14.2 10.8q1.2 1 2.4 0M6.6 13.6l.8-1M8.4 13.6l.8-1M14.8 13.6l.8-1M16.6 13.6l.8-1"/>'),
  nod: '<circle cx="10" cy="11" r="6"/><path d="M10 17v3M19.5 6v11M17.3 14.8l2.2 2.2 2.2-2.2"/>', shake: '<circle cx="12" cy="9.5" r="5.5"/><path d="M12 15v2M4 20h16M6.2 17.8L4 20l2.2 2.2M17.8 17.8L20 20l-2.2 2.2"/>', head_tilt: '<ellipse cx="11" cy="11" rx="5" ry="6.5" transform="rotate(24 11 11)"/><path d="M8.5 17l-1.5 3.5M17 5.5a9 9 0 0 1 2.6 6M17.5 10l2.1 1.7 1.8-2"/>',
  wink: face('M7 8q1.3-1 2.6 0M14.4 7.4q1.3-1 2.6 0', 'M8.5 14.8q3.5 3.4 7 0', '<path d="M8.6 10.6v.9M14 11h3"/>'), sigh: face('M7 8.6l2.6-1M17 8.6l-2.6-1', 'M9.6 16.2q1.4-1 2.8 0', '<path d="M7.4 11h2.4M14.2 11h2.4M15 17.5h3.6M16 19.6h2"/>'), doze: '<path d="M4.5 13q2.2 2 4.4 0M12 13q2.2 2 4.4 0M8.6 18.4h3.6M15 4h5l-5 5h5M10.5 3.5h2.6l-2.6 3h2.6"/>', glance: '<path d="M2.5 12c4-6.5 15-6.5 19 0-4 6.5-15 6.5-19 0z"/><circle cx="8" cy="12" r="2.4"/><path d="M14 12h4M16.4 10.4L18 12l-1.6 1.6"/>',
};
const icon = name => `<svg viewBox="0 0 24 24" aria-hidden="true">${Object.hasOwn(ICONS, name) ? ICONS[name] : ICONS.action}</svg>`;
const query = new URLSearchParams(location.search).get('lang');
let lang = Object.hasOwn(WORDS, query) ? query : /^ko/i.test(navigator.language || '') ? 'ko' : 'en';
const label = (element, text) => { element.title = text; element.setAttribute('aria-label', text); };
let noteTimer;
const note = (text, seconds = 5) => { $('note').textContent = text; $('note').hidden = false; clearTimeout(noteTimer); noteTimer = setTimeout(() => $('note').hidden = true, seconds * 1000); };

// ---- character files ----
const LIMIT = 256 * 1024 * 1024; // unpacked bytes of one file
async function unzip(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength), bad = () => { throw Error('zip'); };
  let end = bytes.length - 22;
  const last = Math.max(0, end - 65535);
  while (end >= last && view.getUint32(end, true) !== 0x06054b50) end--;
  if (end < last || end < 0) bad();
  const entries = new Map();
  let at = view.getUint32(end + 16, true), total = 0;
  for (let n = view.getUint16(end + 10, true); n > 0; n--) {
    if (at + 46 > bytes.length || view.getUint32(at, true) !== 0x02014b50) bad();
    const method = view.getUint16(at + 10, true), packed = view.getUint32(at + 20, true), size = view.getUint32(at + 24, true);
    const name = view.getUint16(at + 28, true), more = view.getUint16(at + 30, true) + view.getUint16(at + 32, true), start = view.getUint32(at + 42, true);
    if (start + 30 > bytes.length || (total += size) > LIMIT) bad();
    const data = start + 30 + view.getUint16(start + 26, true) + view.getUint16(start + 28, true);
    if (data + packed > bytes.length || method !== 0 && method !== 8) bad();
    entries.set(new TextDecoder().decode(bytes.subarray(at + 46, at + 46 + name)), { method, size, data: bytes.subarray(data, data + packed) });
    at += 46 + name + more;
  }
  return async name => {
    const entry = entries.get(name);
    if (!entry) throw Error(name);
    if (!entry.method) return entry.data;
    // Reading stops at the size the file states, so a small file cannot unfold without end.
    const reader = new Blob([entry.data]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader(), out = new Uint8Array(entry.size);
    let filled = 0;
    for (let part; !(part = await reader.read()).done; filled += part.value.length) { if (filled + part.value.length > entry.size) throw Error(name); out.set(part.value, filled); }
    if (filled !== entry.size) throw Error(name);
    return out;
  };
}
async function unpack(bytes) {
  const take = await unzip(bytes), read = async name => new TextDecoder().decode(await take(name)), info = JSON.parse(await read('character.json'));
  if (info.format !== 'morph2d.character' || info.version !== 1) throw Error('character.json');
  const largest = gl.getParameter(gl.MAX_TEXTURE_SIZE);
  if (!info.textures.every(({ size }) => size.every(n => Number.isInteger(n) && n > 0 && n <= largest))) throw Error('size');
  const images = await Promise.all(info.textures.map(async ({ file, size }) => {
    const image = new Image(), url = URL.createObjectURL(new Blob([await take(file)], { type: 'image/png' }));
    try { image.src = url; await image.decode(); } catch { throw Error(file); } finally { URL.revokeObjectURL(url); }
    if (image.naturalWidth !== size[0] || image.naturalHeight !== size[1]) throw Error(file);
    return image;
  }));
  return { info, images, model: await take(info.model), setup: await take(info.setup), motions: await Promise.all(info.motions.map(take)) };
}

// ---- engine ----
const engine = await createEngine();
const text = new TextEncoder(), answer = pointer => { const heap = engine.HEAPU8, end = heap.indexOf(0, pointer), reply = JSON.parse(new TextDecoder().decode(heap.subarray(pointer, end))); if (reply.error) throw Object.assign(Error(Object.values(reply.error).filter(Boolean).join(' · ')), reply.error); return reply; };
// Numbers go over as they are, texts and files as an address, with the length behind a file.
function call(name, ...values) {
  const held = [], list = values.flatMap(v => {
    if (typeof v === 'number') return [v];
    const bytes = typeof v === 'string' ? text.encode(v + '\0') : v, at = engine._malloc(bytes.length || 1);
    held.push(at); engine.HEAPU8.set(bytes, at);
    return typeof v === 'string' ? [at] : [at, bytes.length];
  });
  try { return answer(engine['_m2d_' + name](...list)); } finally { held.forEach(engine._free); }
}
const floats = ([at, count]) => new Float32Array(engine.HEAPU8.buffer, at, count);

// ---- drawing ----
const view = $('view'), gl = view.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false });
let gpu = null;
function prepare() {
  const shader = (type, source) => { const s = gl.createShader(type); gl.shaderSource(s, source); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) throw Error(gl.getShaderInfoLog(s)); return s; };
  const program = gl.createProgram();
  gl.attachShader(program, shader(gl.VERTEX_SHADER, `#version 300 es
in vec2 p,t;uniform vec2 canvas;out vec2 uv;
void main(){uv=t;gl_Position=vec4(p.x/canvas.x*2.-1.,1.-p.y/canvas.y*2.,0,1);}`));
  gl.attachShader(program, shader(gl.FRAGMENT_SHADER, `#version 300 es
precision highp float;in vec2 uv;uniform sampler2D image,clip;uniform float opacity;uniform bool clipped;out vec4 color;
void main(){color=texture(image,uv,-.5)*opacity;if(clipped)color*=texelFetch(clip,ivec2(gl_FragCoord.xy),0).a;}`));
  gl.bindAttribLocation(program, 0, 'p'); gl.bindAttribLocation(program, 1, 't');
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS) && !gl.isContextLost()) throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  const at = Object.fromEntries(['canvas', 'image', 'clip', 'opacity', 'clipped'].map(n => [n, gl.getUniformLocation(program, n)]));
  gl.uniform1i(at.image, 0); gl.uniform1i(at.clip, 1);
  gpu = { at, clip: gl.createTexture(), target: gl.createFramebuffer(), size: [0, 0], textures: [], buffers: [] };
}
function upload(figure) {
  for (const t of gpu.textures) gl.deleteTexture(t);
  for (const b of gpu.buffers) gl.deleteBuffer(b);
  gl.activeTexture(gl.TEXTURE0);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
  gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
  gpu.textures = figure.images.map(image => {
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return t;
  });
  const { rig } = figure, [moving, fixed, corners] = gpu.buffers = [gl.createBuffer(), gl.createBuffer(), gl.createBuffer()];
  gl.bindBuffer(gl.ARRAY_BUFFER, fixed); gl.bufferData(gl.ARRAY_BUFFER, floats(rig.uv), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 2, gl.FLOAT, false, 0, 0);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, corners); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(engine.HEAPU8.buffer, ...rig.triangles), gl.STATIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER, moving); gl.bufferData(gl.ARRAY_BUFFER, rig.positions[1] * 4, gl.DYNAMIC_DRAW);
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  gl.uniform2f(gpu.at.canvas, rig.width, rig.height);
}
function draw(figure, count) {
  const { width, height } = view, { rig } = figure, list = floats([rig.commands[0], count * 6]), { at } = gpu;
  if (gpu.size[0] !== width || gpu.size[1] !== height) {
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, gpu.clip);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, width, height, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.bindFramebuffer(gl.FRAMEBUFFER, gpu.target); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, gpu.clip, 0);
    gpu.size = [width, height];
  }
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, floats(rig.positions));
  gl.viewport(0, 0, width, height); gl.clearColor(0, 0, 0, 0);
  const part = (index, texture, opacity) => {
    if (opacity <= 0) return;
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, gpu.textures[texture]);
    gl.uniform1f(at.opacity, opacity);
    gl.drawElements(gl.TRIANGLES, rig.parts[index][1], gl.UNSIGNED_INT, rig.parts[index][0] * 4);
  };
  gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.clear(gl.COLOR_BUFFER_BIT);
  for (let i = 0, ready = -1; i < count; i++) {
    const [index, texture, opacity, mask, shape, cover] = list.subarray(i * 6, i * 6 + 6);
    if (mask >= 0 && mask !== ready) {
      // The clip texture must not stay bound while it is the target.
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, null);
      gl.bindFramebuffer(gl.FRAMEBUFFER, gpu.target); gl.clear(gl.COLOR_BUFFER_BIT); gl.uniform1i(at.clipped, 0);
      part(mask, shape, cover);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, gpu.clip);
      ready = mask;
    }
    gl.uniform1i(at.clipped, mask >= 0 ? 1 : 0);
    part(index, texture, opacity);
  }
}

// ---- figures ----
const cast = [], extra = new Map(); // opened files, and motions added in this page, for every figure
let now = null, sequence = 0;
function learn(bytes) {
  const action = call('add', bytes);
  sent.delete('play' + action.id);
  now.actions = now.actions.filter(a => a.id !== action.id).concat(action);
  return action;
}
async function show(index) {
  const turn = ++sequence, file = cast[index], figure = await unpack(file.bytes);
  if (turn !== sequence) return;
  const before = now?.index;
  hush();
  try { install(figure, file, index); } catch (error) {
    // The engine holds one figure, so the one before is opened again.
    now = null;
    if (before !== undefined && before !== index) await show(before);
    throw error;
  }
}
function install(figure, file, index) {
  figure.rig = call('open', figure.model, figure.setup, crypto.getRandomValues(new Uint32Array(1))[0]);
  if (figure.images.length !== figure.rig.textures.length) throw Error('textures');
  figure.index = index; figure.actions = [];
  figure.axes = new Map(figure.rig.axes.map(([id, low, rest, high]) => [id, [low, rest, high]]));
  now = figure;
  for (const motion of [...figure.motions, ...extra.values()]) learn(motion);
  upload(figure);
  figure.model = null; file.name = figure.info.name || file.name;
  $('empty').hidden = true; view.hidden = $('bar').hidden = false;
  values.expression = figure.actions.some(a => a.id === 'calm') ? 'calm' : '';
  sent.clear(); build(); fit(); apply(); call('settle'); render(0);
  changed();
}
async function open(bytes, name) {
  const lower = name.toLowerCase();
  if (lower.endsWith('.motion')) {
    if (!now) throw Error(WORDS[lang].empty);
    const action = learn(bytes);
    extra.set(action.id, bytes); build(); apply(); changed();
    note(WORDS[lang].added + title(action) + (action.missing.length ? '\n' + WORDS[lang].skipped + action.missing.join(', ') : ''));
  } else if (lower.endsWith('.m2c')) {
    cast.push({ bytes, name: name.replace(/\.m2c$/i, '') });
    try { await show(cast.length - 1); } catch (error) { cast.pop(); if (now) build(); throw error; }
  } else if (/\.(wav|mp3|m4a|ogg|opus|flac|webm|aac)$/.test(lower)) {
    recording = { name, sound: await decode(bytes) }; build();
  } else throw Error(WORDS[lang].kind);
}
async function openAll(files) {
  for (const file of files) try { await open(new Uint8Array(await file.arrayBuffer()), file.name); } catch (error) { note(WORDS[lang].failed + file.name + '\n' + error.message, 8); }
}

// ---- values ----
// Controls people set: lowest, highest, rest, step and unit. What the model cannot do has no slider.
const CONTROLS = { yaw: [-15, 15, 0, 1, '°'], pitch: [-10, 10, 0, 1, '°'], tilt: [-16, 16, 0, 1, '°'], gaze_x: [-1, 1, 0, .01, '%'], gaze_y: [-1, 1, 0, .01, '%'], wind: [0, 2, 1, .05, '%'], strength: [0, 1.5, 1, .05, '%'] };
const LOOKS = ['cursor', 'viewer', 'free'];
const values = { ...Object.fromEntries(Object.entries(CONTROLS).map(([k, c]) => [k, c[2]])), look: 'cursor', idle: !calm, voice: false, expression: 'calm' };
const sent = new Map(), has = id => now?.actions.some(a => a.id === id), usable = k => k === 'strength' || (k === 'wind' ? has('breeze') : now?.axes.has(k));
const title = a => a.titles[lang] || a.titles.en || a.id;
const tell = (name, ...rest) => { const key = name + rest[0], value = rest.slice(1).join(); if (sent.get(key) === value) return; sent.set(key, value); call(name, ...rest); };
const put = (axis, value) => { if (now.axes.has(axis)) tell('set', axis, value); };
function apply() {
  if (!now) return;
  for (const a of now.actions) if (a.start === 'always') {
    const strength = a.id === 'breeze' ? values.wind : values.idle ? 1 : 0;
    if (strength > 0) tell('play', a.id, strength, 1); else if (sent.get('play' + a.id) !== 'off') { sent.set('play' + a.id, 'off'); call('stop', a.id); }
  }
  if (values.expression && has(values.expression)) tell('play', values.expression, values.strength, 1);
  put('pitch', values.pitch); put('tilt', values.tilt);
}
function set(next, quiet) {
  for (const [k, v] of Object.entries(next)) {
    if (Object.hasOwn(CONTROLS, k)) { if (Number.isFinite(+v)) values[k] = clamp(+v, CONTROLS[k][0], CONTROLS[k][1]); }
    else if (k === 'look') { if (LOOKS.includes(v)) values.look = v; }
    else if (k === 'expression') { if (has(v)) { sent.delete('play' + v); values.expression = v; } }
    else if (k === 'lang') { if (Object.hasOwn(WORDS, v) && v !== lang) { lang = v; if (now) build(); else words(); } }
    else if (k === 'idle' || k === 'voice') values[k] = !!v;
  }
  apply(); sync();
  if (!quiet) changed();
}
const changed = () => player.onchange?.();

// ---- speech ----
let recording = null, line = null, sound = null, context = null;
const decode = async bytes => (context ??= new AudioContext()).decodeAudioData(bytes.slice().buffer);
function hush() {
  line = null; $('caption').hidden = true;
  if (sound) { sound.onended = null; try { sound.stop(); } catch { /* not started */ } sound = null; }
  if (window.speechSynthesis?.speaking || window.speechSynthesis?.pending) speechSynthesis.cancel();
  if (now) engine._m2d_hush();
}
// The clock of what is heard leads the mouth. Without a voice the figure keeps its own time.
async function say(written) {
  if (!now) return;
  hush();
  // An expression may be written by the name people see.
  const wanted = written.replace(/\{([^{}]*)\}|[{}]/g, (all, name = '') => { const a = now.actions.find(x => [x.id, ...Object.values(x.titles)].some(t => t.toLowerCase() === name.trim().toLowerCase())); return a ? `{${a.id}}` : ''; });
  const marks = Object.assign([], { at: 0 }), plain = wanted.replace(/\{([\w-]+)\}|[^{}]+/g, (all, id) => { if (!id) { marks.at += [...all].length; return all; } marks.push([marks.at, id]); return ''; });
  const mine = line = { starts: [], characters: [...plain], clock: null };
  const begin = seconds => { const s = call('say', text.encode(wanted), seconds); Object.assign(mine, s, { characters: [...s.text], shown: -1 }); $('caption').hidden = false; sync(); };
  sync();
  try {
    const spoken = recording || (values.voice && player.voice ? await player.voice(plain, lang, { marks, expression: values.expression, figure: cast[now.index].name }) : null), heard = spoken?.sound;
    if (line !== mine) return;
    if (heard) {
      context ??= new AudioContext(); await context.resume();
      if (line !== mine) return;
      sound = context.createBufferSource(); sound.buffer = heard; sound.connect(context.destination);
      begin(heard.duration);
      const from = context.currentTime + .03; sound.start(from);
      const clock = pace(spoken.starts, mine.starts, heard.duration, mine.length);
      mine.clock = () => clock(context.currentTime - from - (context.outputLatency || context.baseLatency || 0));
    } else if (values.voice && window.speechSynthesis && speechSynthesis.getVoices().some(v => v.lang.toLowerCase().startsWith(lang))) speakAloud(mine, plain, begin);
    else { if (values.voice) note(WORDS[lang].noVoice); begin(0); }
  } catch (error) { if (line === mine) { hush(); sync(); } note(error.message); }
}
// The mouth is timed by letters. When the voice tells when it says each letter, time runs between the two.
function pace(heard, timed, duration, length) {
  if (heard?.length !== timed.length || !heard.length) return t => t;
  const knots = [];
  heard.forEach((t, i) => { if (Number.isFinite(t) && t >= 0 && t < duration && (!knots.length || t > knots.at(-1)[0] && timed[i] > knots.at(-1)[1])) knots.push([t, timed[i]]); });
  knots.push([duration, length]);
  if (knots[0][0] > 0) knots.unshift([0, 0]);
  return t => {
    let i = 1;
    while (i < knots.length - 1 && knots[i][0] <= t) i++;
    const [a, b] = [knots[i - 1], knots[i]];
    return a[1] + (t - a[0]) / (b[0] - a[0]) * (b[1] - a[1]);
  };
}
function speakAloud(mine, plain, begin) {
  const u = new SpeechSynthesisUtterance(plain), voices = speechSynthesis.getVoices().filter(v => v.lang.toLowerCase().startsWith(lang));
  u.voice = voices.find(v => v.localService) || voices[0]; u.lang = u.voice.lang;
  let base = 0, from = 0;
  const silent = setTimeout(() => { if (line === mine && !from) { speechSynthesis.cancel(); note(WORDS[lang].noVoice); begin(0); } }, 2500);
  u.onstart = () => { clearTimeout(silent); if (line !== mine || mine.length) return; begin(0); from = performance.now(); mine.clock = () => base + (performance.now() - from) / 1000; };
  // The voice says which letter it is at: keep the mouth there.
  u.onboundary = e => { const t = mine.starts[[...plain.slice(0, e.charIndex)].length]; if (line === mine && from && t !== undefined) { base = t; from = performance.now(); } };
  u.onend = () => { if (line === mine) { mine.clock = null; engine._m2d_keep_to(mine.length); } };
  u.onerror = () => { clearTimeout(silent); if (line === mine && !from) { note(WORDS[lang].noVoice); begin(0); } };
  speechSynthesis.speak(u);
}
function caption() {
  if (!line?.length) return;
  if (line.clock) engine._m2d_keep_to(clamp(line.clock(), 0, line.length));
  if (!engine._m2d_speaking()) { line = null; $('caption').hidden = true; sync(); changed(); return; }
  const t = engine._m2d_speech_time() + .02;
  let n = 0;
  while (n < line.starts.length && line.starts[n] <= t) n++;
  if (n === line.shown) return;
  line.shown = n;
  $('caption').firstChild.textContent = line.characters.slice(0, n).join('');
  $('caption').lastChild.textContent = line.characters.slice(n).join('');
}

// ---- controls ----
function button(parent, name, words, press, small) {
  const b = document.createElement('button');
  b.type = 'button'; b.innerHTML = name ? icon(name) : '';
  if (small) { const s = document.createElement('span'); s.textContent = words; b.append(s); }
  label(b, words); b.onclick = press; parent.append(b);
  return b;
}
function words() {
  const w = WORDS[lang];
  document.documentElement.lang = lang;
  for (const h of document.querySelectorAll('[data-t]')) h.textContent = w[h.dataset.t];
  $('empty').firstChild.textContent = w.empty; $('empty').lastChild.textContent = w.open; $('empty').lastChild.onclick = () => $('files').click();
  $('drop').textContent = w.drop; $('line').placeholder = w.line; label($('line'), w.speech);
  $('page').replaceChildren(); $('cast').replaceChildren();
  button($('page'), 'open', w.open, () => $('files').click());
  const l = button($('page'), '', w.language, () => set({ lang: lang === 'ko' ? 'en' : 'ko' })); l.append(lang === 'ko' ? 'EN' : '한');
  if (cast.length > 1) cast.forEach((c, i) => { const b = button($('cast'), '', `${w.figure} ${c.name}`, () => show(i).catch(e => note(w.failed + e.message)), false), s = document.createElement('span'); s.textContent = c.name; b.append(s); b.setAttribute('aria-pressed', i === now?.index); });
}
let written = false; // people changed the line, so a change of language leaves it
function build() {
  const w = WORDS[lang];
  words(); label(view, `${w.figure} ${cast[now.index].name}`); view.title = '';
  for (const id of ['tools', 'expression', 'gesture', 'sliders']) $(id).replaceChildren();
  const tool = (id, name, words, press) => { button($('tools'), name, words, press).id = id; };
  tool('t_look', values.look, w[values.look], () => set({ look: LOOKS[(LOOKS.indexOf(values.look) + 1) % LOOKS.length] }));
  tool('t_idle', 'idle', w.idle, () => set({ idle: !values.idle }));
  tool('t_voice', 'mute', w.voice, () => set({ voice: !values.voice }));
  tool('t_home', 'home', w.home, home);
  tool('t_adjust', 'adjust', w.adjust, () => { $('sliders').hidden = !$('sliders').hidden; sync(); fit(); });
  const rank = a => { const i = ORDER.indexOf(a.id); return i < 0 ? ORDER.length : i; };
  for (const a of now.actions.filter(a => a.start === 'manual').sort((a, b) => rank(a) - rank(b))) {
    const lasting = a.group === 'expression';
    const b = button($(lasting ? 'expression' : 'gesture'), a.id, title(a), () => {
      if (lasting) return set({ expression: a.id });
      if (a.play !== 'once' && playing().includes(a.id)) call('stop', a.id); else call('play', a.id, values.strength, 1);
      sync();
    }, true);
    b.dataset.action = a.id;
  }
  for (const [k, [low, high, , step]] of Object.entries(CONTROLS)) {
    if (!usable(k)) continue;
    const l = document.createElement('label');
    l.title = w[k]; l.innerHTML = `${icon(k)}<span>${w[k]}</span><input type="range" id="s_${k}" min="${low}" max="${high}" step="${step}"><output id="o_${k}"></output>`;
    const slider = l.querySelector('input');
    slider.setAttribute('aria-label', w[k]);
    slider.oninput = e => set({ [k]: e.target.value, ...(k.startsWith('gaze') ? { look: 'free' } : {}) });
    $('sliders').append(l);
  }
  if (!written) $('line').value = w.sample.replace(/\{(\w+)\}/g, (all, id) => { const a = now.actions.find(x => x.id === id); return a ? `{${title(a)}}` : ''; });
  sync();
}
const ORDER = ['calm', 'smile', 'joy', 'fake_smile', 'shy', 'surprise', 'worry', 'sad', 'angry', 'nod', 'shake', 'head_tilt', 'wink', 'glance', 'sigh', 'doze'];
const playing = () => now ? call('state').playing : [];
function sync() {
  if (!now || !$('t_look')) return;
  const w = WORDS[lang], press = (id, on) => $(id).setAttribute('aria-pressed', on), active = playing();
  $('t_look').innerHTML = icon(values.look); label($('t_look'), w[values.look]);
  $('t_voice').innerHTML = icon(values.voice ? 'voice' : 'mute');
  press('t_idle', values.idle); press('t_voice', values.voice); press('t_adjust', !$('sliders').hidden);
  $('speak').innerHTML = icon(line ? 'hush' : 'speak'); label($('speak'), line ? w.hush : w.speak);
  $('record').innerHTML = icon('record'); label($('record'), recording ? w.unrecord + recording.name : w.record); press('record', !!recording);
  for (const b of document.querySelectorAll('[data-action]')) b.setAttribute('aria-pressed', b.parentNode.id === 'expression' ? b.dataset.action === values.expression : active.includes(b.dataset.action));
  for (const [k, c] of Object.entries(CONTROLS)) if (usable(k)) { $('s_' + k).value = values[k]; $('o_' + k).value = c[4] === '°' ? Math.round(values[k]) + '°' : Math.round(values[k] * 100) + '%'; }
}
function home() {
  hush();
  for (const a of now.actions) if (a.start === 'manual' && a.group !== 'expression') call('stop', a.id);
  set({ yaw: 0, pitch: 0, tilt: 0, gaze_x: 0, gaze_y: 0, wind: 1, strength: 1, expression: 'calm' });
}
$('say').onsubmit = e => { e.preventDefault(); if (line) { hush(); sync(); } else say($('line').value); };
$('line').oninput = () => written = true;
$('record').onclick = () => { if (recording) { recording = null; sync(); } else $('files').click(); };
$('files').accept = '.m2c,.motion,audio/*';
$('files').onchange = e => { openAll([...e.target.files]); e.target.value = ''; };
let dragging = 0;
addEventListener('dragenter', e => { if (e.dataTransfer?.types.includes('Files')) { dragging++; $('drop').hidden = false; } });
addEventListener('dragleave', () => { if (dragging && !--dragging) $('drop').hidden = true; });
addEventListener('dragover', e => e.preventDefault());
addEventListener('drop', e => { e.preventDefault(); dragging = 0; $('drop').hidden = true; openAll([...e.dataTransfer.files]); });

// Drag the figure to turn its head. It also looks at the pointer.
let grip = null, pointer = null, seen = 0;
view.onpointerdown = e => { view.setPointerCapture(e.pointerId); grip = [e.clientX, e.clientY]; };
view.onpointermove = e => { if (!grip) return; const w = view.clientWidth; set({ yaw: values.yaw + (e.clientX - grip[0]) / w * 48, pitch: values.pitch - (e.clientY - grip[1]) / w * 36 }); grip = [e.clientX, e.clientY]; };
view.onpointerup = view.onpointercancel = () => grip = null;
view.ondblclick = () => set({ yaw: 0, pitch: 0, tilt: 0 });
addEventListener('pointermove', e => { pointer = [e.clientX, e.clientY]; seen = performance.now(); });
addEventListener('pointerdown', e => { pointer = [e.clientX, e.clientY]; seen = performance.now(); });
document.documentElement.addEventListener('pointerleave', () => pointer = null);
function look() {
  let x = 0, y = 0, turn = 0;
  if (values.look === 'free') { // to the end of the axis whatever the head does, as the eyes turn back against it
    const far = (id, against) => { const v = values[id], [low, , high] = now.axes.get(id) || [-1, 0, 1]; put(id, (v < 0 ? -v * low : v * high) + Math.abs(v) * against); };
    far('gaze_x', .045 * values.yaw); far('gaze_y', -.06 * values.pitch); put('yaw', values.yaw); put('pitch', values.pitch); return;
  }
  if (values.look === 'cursor' && pointer && !grip && performance.now() - seen < 6000) {
    const box = view.getBoundingClientRect(), [ex, ey] = now.info.face?.eyes || [now.rig.width / 2, now.rig.height / 3], aim = (v, eye, size, all) => 1.15 * Math.tanh((v - (all.start + eye / size * all.length)) / box.width * 1.9);
    x = aim(pointer[0], ex, now.rig.width, { start: box.left, length: box.width }); y = aim(pointer[1], ey, now.rig.height, { start: box.top, length: box.height }); turn = 5;
  }
  // Near the face a glance, towards the edge of the view all the way to the corner of the eye, as by hand.
  const yaw = values.yaw + turn * x, pitch = values.pitch - turn * .6 * y;
  const follow = (id, v, against) => { const [low, , high] = now.axes.get(id) || [-1, 0, 1], u = clamp(Math.abs(v) / .75, 0, 1), end = v < 0 ? -low : high; put(id, Math.sign(v) * u * (1 + (end - 1) * u) + u * u * against); };
  follow('gaze_x', x, .045 * yaw); follow('gaze_y', y, -.06 * pitch); put('yaw', yaw); put('pitch', pitch);
}

// ---- frames ----
function fit() {
  if (!now) return;
  const stage = $('stage'), w = stage.clientWidth - 8, h = stage.clientHeight - 8, ratio = now.rig.width / now.rig.height, width = Math.max(40, Math.floor(Math.min(w, h * ratio)));
  view.style.width = width + 'px'; view.style.height = Math.round(width / ratio) + 'px';
  const pixels = Math.min(now.rig.width, Math.round(width * Math.min(2, devicePixelRatio || 1)));
  if (view.width !== pixels) { view.width = pixels; view.height = Math.round(pixels / ratio); if (drawn) render(0); }
}
let drawn = false, paused = false, before = 0;
function render(seconds, shown = true) {
  if (!now || gl.isContextLost()) return;
  look(); caption();
  const count = engine._m2d_frame(seconds);
  if (count < 0) throw Error('frame');
  if (shown) { draw(now, count); drawn = true; }
}
let checked = 0;
function tick(time) {
  requestAnimationFrame(tick);
  const seconds = (time - before) / 1000;
  if (seconds < .012) return;
  before = time;
  if (paused || !now) return;
  render(Math.min(.05, seconds));
  // One-off motions end by themselves: their buttons follow a few times a second.
  if (time - checked > 250) { checked = time; const active = playing(); for (const b of $('gesture').children) if (b.dataset.action) b.setAttribute('aria-pressed', active.includes(b.dataset.action)); }
}
view.addEventListener('webglcontextlost', e => { e.preventDefault(); note(WORDS[lang].lost); });
view.addEventListener('webglcontextrestored', () => { prepare(); if (now) { upload(now); render(0); } });
document.addEventListener('visibilitychange', () => { if (document.hidden && line) { hush(); sync(); } });
new ResizeObserver(fit).observe($('stage'));

// Other scripts drive the page through this. `voice` may be set to an async (text, language, {marks, expression, figure})
// that gives {sound: AudioBuffer, starts}: starts, when known, are the seconds each letter is said at.
const player = window.morph2d = {
  controls: CONTROLS, looks: LOOKS, onchange: null, voice: null, decode,
  values: () => ({ ...values, lang, figure: now?.index ?? -1 }), set, open, show, say, hush, home, note,
  cast: () => cast.map(c => c.name), actions: () => now ? now.actions.map(({ id, group, start }) => ({ id, group, start })) : [],
  play: (id, strength = 1, speed = 1) => call('play', id, strength, speed), stop: id => call('stop', id), state: () => call('state'),
  axis: id => call('state').axes[now.rig.axes.findIndex(a => a[0] === id)], size: () => [now.rig.width, now.rig.height],
  pause: () => { paused = true; if (line) { hush(); sync(); } }, resume: () => { paused = false; },
  // Moves on by hand while paused, for checks and pictures.
  step: seconds => { for (let left = seconds; left > 0; left -= 1 / 60) render(Math.min(left, 1 / 60), false); render(0); },
  picture: width => { const { width: w, height: h } = view; view.width = width; view.height = Math.round(width * now.rig.height / now.rig.width); render(0); const url = view.toDataURL(); view.width = w; view.height = h; render(0); return url; },
};
words();
if (!gl) { note('WebGL 2', 60); document.documentElement.dataset.ready = 'failed'; throw Error('WebGL 2'); }
prepare();
$('sliders').hidden = !matchMedia('(min-width:860px)').matches;
for (const { name, data } of BUNDLE) cast.push({ name, bytes: Uint8Array.from(atob(data), c => c.charCodeAt(0)) });
BUNDLE.length = 0;
try {
  if (cast.length) await show(0);
  document.documentElement.dataset.ready = 'yes';
} catch (error) { note(WORDS[lang].failed + error.message, 60); document.documentElement.dataset.ready = 'failed'; }
requestAnimationFrame(tick);
dispatchEvent(new Event('morph2d'));
