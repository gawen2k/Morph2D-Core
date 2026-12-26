// Drives the player page in Chromium: node tests/page.cjs PAGE.html OUT_DIR MOTION.motion FIGURE.m2c
// Names behind them run only those parts: layouts, pictures and controls for a page with figures, empty for one without. Leaves pictures with the axis values they were drawn from in OUT_DIR.
const fs = require('fs'), path = require('path'), zlib = require('zlib');
const { chromium } = require(process.env.MORPH2D_PLAYWRIGHT || 'playwright');
const [page, out, motion, figure] = process.argv.slice(2, 6).map(p => path.resolve(p)), wanted = process.argv.slice(6);
const failures = [], check = (ok, what) => { if (!ok) failures.push(what); };
const wav = seconds => { const n = Math.round(8000 * seconds), b = Buffer.alloc(44 + 2 * n); b.write('RIFF'); b.writeUInt32LE(36 + 2 * n, 4); b.write('WAVEfmt ', 8); b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22); b.writeUInt32LE(8000, 24); b.writeUInt32LE(16000, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34); b.write('data', 36); b.writeUInt32LE(2 * n, 40); for (let i = 0; i < n; i++) b.writeInt16LE(Math.round(3000 * Math.sin(i / 3)), 44 + 2 * i); return b; };
// The same package with some files replaced: enough of a zip writer for a page that reads it.
function repack(package_, changes) {
  const files = [], out = [], index = [];
  let end = package_.length - 22, at, offset = 0;
  while (package_.readUInt32LE(end) !== 0x06054b50) end--;
  at = package_.readUInt32LE(end + 16);
  for (let n = package_.readUInt16LE(end + 10); n > 0; n--) {
    const name = package_.toString('utf8', at + 46, at + 46 + package_.readUInt16LE(at + 28)), local = package_.readUInt32LE(at + 42);
    const start = local + 30 + package_.readUInt16LE(local + 26) + package_.readUInt16LE(local + 28), data = package_.subarray(start, start + package_.readUInt32LE(at + 20));
    files.push([name, package_.readUInt16LE(at + 10) ? zlib.inflateRawSync(data) : data]);
    at += 46 + package_.readUInt16LE(at + 28) + package_.readUInt16LE(at + 30) + package_.readUInt16LE(at + 32);
  }
  for (const [name, data] of files) {
    const body = changes[name] ? Buffer.from(changes[name](data.toString())) : data, title = Buffer.from(name), local = Buffer.alloc(30), entry = Buffer.alloc(46);
    local.writeUInt32LE(0x04034b50); entry.writeUInt32LE(0x02014b50);
    for (const [head, base] of [[local, 18], [entry, 20]]) { head.writeUInt32LE(body.length, base); head.writeUInt32LE(body.length, base + 4); head.writeUInt16LE(title.length, base + 8); }
    entry.writeUInt32LE(offset, 42);
    out.push(local, title, body); index.push(entry, title); offset += 30 + title.length + body.length;
  }
  const table = Buffer.concat(index), tail = Buffer.alloc(22);
  tail.writeUInt32LE(0x06054b50); tail.writeUInt16LE(files.length, 10); tail.writeUInt32LE(table.length, 12); tail.writeUInt32LE(offset, 16);
  return Buffer.concat([...out, table, tail]);
}

async function open(browser, name, size, options = {}) {
  const context = await browser.newContext({ viewport: { width: size[0], height: size[1] }, locale: 'ko-KR', ...options }), p = await context.newPage();
  p.on('console', m => check(!['error', 'warning'].includes(m.type()), `${name}: ${m.text().slice(0, 200)}`));
  p.on('pageerror', e => failures.push(`${name}: ${e.message}`));
  p.on('request', r => check(/^(file|data|blob):/.test(r.url()), `${name}: asked for ${r.url()}`));
  await p.goto('file://' + page);
  await p.waitForFunction(() => document.documentElement.dataset.ready, null, { timeout: 60000 });
  check(await p.evaluate(() => document.documentElement.dataset.ready) === 'yes', `${name}: did not open`);
  await p.evaluate(() => morph2d.pause());
  return p;
}

async function layouts(browser) {
  for (const [name, size, options] of [['phone', [390, 844], { deviceScaleFactor: 2, hasTouch: true, isMobile: true }], ['narrow', [320, 568]], ['wide', [1280, 800]], ['flat', [844, 390], { locale: 'en-US' }]]) {
    const p = await open(browser, name, size, options);
    for (const adjust of [false, true]) {
      const seen = await p.evaluate(adjust => {
        if (document.getElementById('sliders').hidden === adjust) document.getElementById('t_adjust').click();
        const outside = [], bar = document.getElementById('bar').getBoundingClientRect(), view = document.getElementById('view').getBoundingClientRect();
        for (const e of document.querySelectorAll('#bar *,#top *,#view')) { const b = e.getBoundingClientRect(); if (b.width && (b.left < -1 || b.right > innerWidth + 1)) outside.push(e.id || e.tagName); }
        return { outside, scrolls: document.documentElement.scrollHeight > innerHeight, view: [view.width, view.height], over: view.bottom > bar.top + 1 && view.right > bar.left + 1, unnamed: [...document.querySelectorAll('button')].filter(b => b.offsetParent && !b.getAttribute('aria-label')).length, broken: /undefined|NaN/.test(document.body.innerText), lang: document.documentElement.lang };
      }, adjust);
      check(!seen.outside.length && !seen.scrolls && !seen.over && !seen.unnamed && !seen.broken && Math.min(...seen.view) >= 90, `${name}: layout ${JSON.stringify(seen)}`);
      check(seen.lang === (name === 'flat' ? 'en' : 'ko'), `${name}: language ${seen.lang}`);
    }
    await p.evaluate(() => { document.getElementById('t_adjust').click(); morph2d.step(.1); });
    await p.screenshot({ path: path.join(out, `layout-${name}.png`) });
    await p.context().close();
  }
}

async function pictures(browser) {
  const p = await open(browser, 'pictures', [500, 700]);
  await p.mouse.move(250, 690);
  await p.evaluate(() => morph2d.set({ look: 'free', idle: false, wind: 0 }));
  const poses = [];
  for (const [name, values] of Object.entries({ rest: {}, left: { yaw: -15, pitch: 10, tilt: -16 }, right: { yaw: 15, pitch: -10, tilt: 16 }, joy: { expression: 'joy', gaze_x: 1 }, angry: { expression: 'angry', gaze_x: -1, gaze_y: 1 } })) {
    const made = await p.evaluate(values => { morph2d.home(); morph2d.set({ wind: 0, ...values }); morph2d.step(2.5); return { picture: morph2d.picture(morph2d.size()[0]), axes: morph2d.state().axes }; }, values);
    fs.writeFileSync(path.join(out, `pose-${name}.png`), Buffer.from(made.picture.split(',')[1], 'base64'));
    poses.push({ name, axes: made.axes });
  }
  fs.writeFileSync(path.join(out, 'poses.json'), JSON.stringify(poses));
  check(new Set(poses.map(q => q.axes.join())).size === poses.length, 'poses: some are alike');
  await p.context().close();
}

async function controls(browser) {
  const p = await open(browser, 'controls', [500, 760]), axis = (id) => p.evaluate(id => morph2d.axis(id), id), step = s => p.evaluate(s => morph2d.step(s), s);
  // The eyes and the head follow the pointer, a drag turns the head and a double click takes it back.
  const box = await p.locator('#view').boundingBox();
  await p.evaluate(() => morph2d.set({ idle: false }));
  await p.mouse.move(box.x + box.width, box.y + box.height / 3); await step(1);
  const right = await axis('gaze_x');
  await p.mouse.move(box.x + 1, box.y + box.height / 3); await step(1);
  check(right > .3 && await axis('gaze_x') < -.3, 'the eyes do not follow the pointer');
  await p.evaluate(() => morph2d.set({ look: 'free', gaze_x: 1 })); await step(1);
  check(right > .95 * await axis('gaze_x'), 'the eyes do not go all the way with the pointer');
  await p.evaluate(() => morph2d.set({ look: 'cursor', gaze_x: 0 }));
  await p.click('#t_look'); await step(1);
  check(Math.abs(await axis('gaze_x')) < .05, 'the eyes do not come back');
  await p.mouse.move(box.x + 100, box.y + 100); await p.mouse.down(); await p.mouse.move(box.x + 200, box.y + 100, { steps: 4 }); await p.mouse.up(); await step(1);
  check(await axis('yaw') > 5, 'a drag does not turn the head');
  await p.mouse.dblclick(box.x + 100, box.y + 100); await step(1);
  check(Math.abs(await axis('yaw')) < .5, 'a double click does not turn the head back');
  // Every button does something.
  for (const id of await p.evaluate(() => [...document.querySelectorAll('[data-action]')].map(b => b.dataset.action))) {
    await p.evaluate(() => morph2d.home());
    await p.click(`[data-action="${id}"]`);
    check(await p.evaluate(id => { morph2d.step(.3); return morph2d.state().playing.includes(id); }, id), `${id} does not play`);
    check(await p.getAttribute(`[data-action="${id}"]`, 'aria-pressed') === 'true', `the button of ${id} is not pressed`);
  }
  await p.evaluate(() => morph2d.home());
  // A line moves the mouth, shows what is said, plays its marks and ends.
  await p.fill('#line', '{기쁨}안녕하세요. {없는것}반가워요!'); await p.click('#speak');
  check(await p.locator('#caption').isVisible(), 'no caption');
  const spoken = await p.evaluate(() => { const seen = [], marks = new Set(); let n = 0; while (!document.getElementById('caption').hidden && n++ < 400) { morph2d.step(1 / 30); seen.push(morph2d.axis('mouth_b')); for (const a of morph2d.state().playing) marks.add(a); } return { low: Math.min(...seen), high: Math.max(...seen), n, marks: [...marks], caption: document.getElementById('caption').textContent }; });
  check(spoken.high - spoken.low > 3 && spoken.n < 200 && spoken.marks.includes('joy') && spoken.caption === '안녕하세요. 반가워요!', `speech ${JSON.stringify(spoken)}`);
  // A recording sets how long the line lasts. A second press ends it early.
  await p.setInputFiles('#files', { name: 'voice.wav', mimeType: 'audio/wav', buffer: wav(1.2) });
  await p.waitForFunction(() => document.getElementById('record').getAttribute('aria-pressed') === 'true');
  await p.click('#speak'); await p.waitForFunction(() => !document.getElementById('caption').hidden);
  const time = await p.evaluate(async () => { const from = performance.now(); while (!document.getElementById('caption').hidden && performance.now() - from < 6000) { morph2d.step(1 / 60); await new Promise(r => setTimeout(r, 16)); } return (performance.now() - from) / 1000; });
  check(time > .7 && time < 2.5, `a recording of 1.2 s took ${time} s`);
  await p.click('#speak'); await p.waitForFunction(() => !document.getElementById('caption').hidden); await p.click('#speak');
  check(await p.locator('#caption').isHidden(), 'a second press does not stop the line');
  await p.click('#record');
  // Files added while the page is open. A bad one leaves the figure as it is.
  const before = await p.evaluate(() => morph2d.actions().length);
  await p.setInputFiles('#files', motion);
  const id = /^id (\S+)/m.exec(fs.readFileSync(motion, 'utf8'))[1];
  await p.waitForSelector(`[data-action="${id}"]`);
  await p.click(`[data-action="${id}"]`);
  check(await p.evaluate(id => { morph2d.step(.2); return morph2d.state().playing.includes(id); }, id) && await p.evaluate(() => morph2d.actions().length) === before + 1, 'an added motion does not play');
  const whole = fs.readFileSync(figure), edit = (name, change) => repack(whole, { [name]: change });
  const manifest = change => edit('character.json', text => { const info = JSON.parse(text); change(info); return JSON.stringify(info); });
  const shown = () => p.evaluate(() => { morph2d.home(); morph2d.set({ wind: 0, idle: false, look: 'viewer' }); morph2d.step(3); return morph2d.picture(200); }), kept = await shown();
  const cast = await p.evaluate(() => morph2d.cast().length);
  for (const [name, buffer] of [['cut.m2c', whole.subarray(0, whole.length >> 1)], ['none.m2c', Buffer.from('nothing')], ['bad.motion', Buffer.from('morph2d_motion 1\nid bad\nkey 0 1\n')], ['picture.gif', Buffer.from('GIF89a')],
    ['rig.m2c', edit('rig.m2d', text => text.slice(0, -400))], ['motion.m2c', edit('motions/nod.motion', () => 'morph2d_motion 1\nid nod\n')], ['version.m2c', manifest(info => { info.version = 9; })],
    ['textures.m2c', manifest(info => { info.textures.pop(); })], ['size.m2c', manifest(info => { info.textures[1].size = [1e6, 1e6]; })]]) {
    await p.evaluate(() => { document.getElementById('note').hidden = true; });
    await p.setInputFiles('#files', { name, mimeType: 'application/octet-stream', buffer });
    await p.waitForFunction(() => !document.getElementById('note').hidden && morph2d.values().figure === 0, null, { timeout: 20000 });
    check(await p.evaluate(() => morph2d.cast().length) === cast, `${name}: stays in the cast`);
    check((await p.textContent('#note')).includes(name), `${name}: the note does not name it`);
  }
  check(await shown() === kept, 'a bad file changes the figure');
  const count = await p.evaluate(() => { morph2d.step(.1); return morph2d.cast().length; });
  await p.setInputFiles('#files', figure);
  await p.waitForFunction(n => morph2d.cast().length === n + 1 && morph2d.values().figure === n, count, { timeout: 30000 });
  check(await p.locator(`[data-action="${id}"]`).count() === 1, 'an added motion is lost with another figure');
  await p.evaluate(() => { const b = document.querySelectorAll('#cast button'); b[0].click(); });
  await p.waitForFunction(() => morph2d.values().figure === 0, null, { timeout: 30000 });
  // The other language, and a graphics device that goes away.
  await p.click('#page button:last-child');
  check(await p.evaluate(() => document.documentElement.lang) === 'en' && (await p.textContent('[data-action=joy]')) === 'Joy', 'the language does not change');
  const same = await p.evaluate(async () => {
    morph2d.set({ idle: false, wind: 0, look: 'viewer' }); morph2d.step(2);
    const a = morph2d.picture(300), gl = document.getElementById('view').getContext('webgl2'), lose = gl.getExtension('WEBGL_lose_context');
    lose.loseContext(); await new Promise(r => setTimeout(r, 200)); morph2d.step(.02); lose.restoreContext(); await new Promise(r => setTimeout(r, 800));
    return { same: a === morph2d.picture(300), error: gl.getError() };
  });
  check(same.same && !same.error, `after a lost device ${JSON.stringify(same)}`);
  await p.context().close();
}

async function empty(browser) {
  const p = await open(browser, 'empty', [390, 700]);
  check(await p.locator('#empty button').isVisible() && await p.locator('#bar').isHidden(), 'an empty page does not ask for a file');
  await p.setInputFiles('#files', motion);
  await p.waitForFunction(() => !document.getElementById('note').hidden);
  await p.setInputFiles('#files', figure);
  await p.waitForFunction(() => morph2d.values().figure === 0, null, { timeout: 30000 });
  check(await p.locator('#empty').isHidden() && await p.locator('#bar').isVisible() && await p.locator('#view').isVisible(), 'the first figure does not show');
  await p.context().close();
}

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'] });
  try {
    await Promise.all([layouts, pictures, controls, empty].filter(part => wanted.length ? wanted.includes(part.name) : part !== empty).map(part => part(browser).catch(e => failures.push(`${part.name}: ${e.message}`))));
  } finally { await browser.close(); }
  console.log(failures.length ? failures.join('\n') : 'ok');
  process.exit(failures.length ? 1 : 0);
})();
