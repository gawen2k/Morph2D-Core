"""Bundle a trusted Emscripten SINGLE_FILE build and the example rigs for offline playback."""
import argparse
from base64 import b64encode
import html
import json
from pathlib import Path

from . import images
from .actors import knight, portrait
from .hierarchy import hierarchy
from .rigs import chain, button

_LAYERED_TEMPLATE = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
*{box-sizing:border-box}
:root{color-scheme:light;--paper:#f5f0e7;--panel:#fffaf0;--ink:#26312b;--muted:#5d6358;--line:#d8d5c8;--accent:#304a3d;--focus:#af6a47}
body{margin:0;background:var(--paper);color:var(--ink);font-family:system-ui,-apple-system,"Noto Sans KR",sans-serif;line-height:1.5}
main{width:min(1160px,100%);margin:0 auto;padding:22px clamp(12px,4vw,48px) 25px}
header{display:flex;align-items:flex-end;justify-content:space-between;gap:12px;margin-bottom:14px}
.brand{color:var(--accent);font-size:12px;font-weight:800;letter-spacing:.13em;margin:0 0 4px}
h1{font-size:clamp(22px,3.2vw,32px);line-height:1.2;margin:0;letter-spacing:-.03em}
button,input{color:inherit;font:inherit}
button{cursor:pointer;border:1px solid var(--line);background:var(--panel);border-radius:8px;font-weight:600;min-height:35px;padding:5px 11px}
button:hover{background:#eae7db}button[aria-pressed=true],#play{background:var(--accent);color:#fff8ed;border-color:var(--accent)}
button:focus-visible,input:focus-visible{outline:2px solid var(--focus);outline-offset:3px}
nav{display:flex;flex-wrap:wrap;gap:5px}
.stage{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:3px;border:1px solid var(--line);border-radius:14px;overflow:hidden;background:var(--line)}
.stage.single{grid-template-columns:1fr}
figure{position:relative;display:grid;place-items:center;margin:0;min-width:0;background:radial-gradient(ellipse at 49% 39%,#fff9ed 10%,#e5dfce 100%);height:clamp(360px,65vh,645px)}
figure[hidden],.controls[hidden],.layer-options[hidden]{display:none}
figure>div{height:100%;width:100%;position:relative;display:grid;place-items:center}
.sprite{position:absolute;width:100%;height:100%;inset:0;object-fit:contain}
figcaption{position:absolute;top:12px;left:14px;background:#fffaf0ea;border:1px solid #d8d5c8c7;padding:3px 9px;border-radius:6px;font-size:12px;font-weight:700;z-index:1}
.controls,.layer-options{margin-top:11px;background:var(--panel);border:1px solid var(--line);border-radius:11px;padding:10px 12px}
.controls{display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:12px}
.actions{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
#play{min-width:92px}#speed{min-width:57px}#timeline{width:100%;accent-color:var(--accent);cursor:pointer}
#counter{color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums;white-space:nowrap}
#caption{font-size:13px;color:var(--muted);margin:7px 1px 0;min-height:1.5em}
.layer-options{display:flex;gap:6px;flex-wrap:wrap}#isolated{opacity:.2}
@media(max-width:620px){
 main{padding-top:15px}header{display:block}header nav{margin-top:10px}
 figure{height:clamp(210px,49vw,395px)}.single figure{height:clamp(395px,60vh,570px)}
 figcaption{left:6px;top:7px;padding:3px 6px;font-size:11px}
 .controls{grid-template-columns:1fr auto;gap:7px}#timeline{grid-row:1;grid-column:1}#counter{grid-column:2;grid-row:1}.actions{grid-column:1/-1}
}
</style>
</head>
<body>
<main>
<header>
<div><p class="brand">MORPH2D</p><h1>__HEADING__</h1></div>
<nav aria-label="보기 모드">
<button data-mode="compare" aria-pressed="true">원화 비교</button>
<button data-mode="motion" aria-pressed="false">동작만</button>
<button data-mode="layers" aria-pressed="false">레이어 보기</button>
</nav>
</header>
<div class="stage" id="stage">
<figure id="original-panel"><div><img class="sprite" id="original" src="__ORIGINAL__" alt="원화"></div><figcaption>원화</figcaption></figure>
<figure id="motion-panel"><div><img class="sprite" id="motion" src="__FIRST__" alt="애니메이션"></div><figcaption>동작</figcaption></figure>
<figure id="layer-panel" hidden><div><img class="sprite" id="isolated" src="__ORIGINAL__" alt=""><img class="sprite" id="selected-layer" alt="선택한 레이어"></div><figcaption id="layer-label"></figcaption></figure>
</div>
<div class="controls" aria-label="재생 제어">
<div class="actions">
<button id="play">재생</button>
<button id="rewind">처음</button>
<button id="speed">1×</button>
<button id="loop" aria-pressed="__LOOP_ATTR__">반복</button>
</div>
<input id="timeline" aria-label="재생 위치" type="range" min="0" max="__MAX_FRAME__" value="0">
<output id="counter" for="timeline">0.00 / __DURATION__초</output>
</div>
<div class="layer-options" hidden aria-label="선택한 레이어만 표시"></div>
<p id="caption"></p>
</main>
<script>
const frames = __FRAMES__;
const layers = __LAYERS__;
const captions = __CAPTIONS__;
const fps = __FPS__, endFrame = frames.length - 1, duration = endFrame / fps;
const $ = s => document.querySelector(s);
const range = $('#timeline'), motion = $('#motion'), play = $('#play');
let mode = 'compare', layer = 0, time = 0, rate = 1, looping = __LOOP_JS__, playing = false, previous = 0, index = -1;
function showFrame(){
 const next = Math.min(endFrame, Math.floor(time*fps + 1e-6));
 if(next === index) return;
 index = next;
 motion.src = frames[next];
 range.value = next;
 $('#counter').value = (next/fps).toFixed(2) + ' / ' + duration.toFixed(2) + '초';
}
function pause(){ playing = false; play.textContent = time >= duration ? '다시 재생' : '재생'; }
function start(){ if(time >= duration){ time = 0; showFrame(); } playing = true; previous = performance.now(); play.textContent = '일시정지'; }
function tick(now){
 if(playing){
  const dt = Math.min(.12, (now - previous)/1000);
  time += Math.max(0, dt) * rate;
  if(time >= duration){ time = looping ? time % duration : duration; if(!looping) pause(); }
  showFrame();
 }
 previous = now;
 requestAnimationFrame(tick);
}
function choose(i){
 if(!layers[i]) return;
 layer = i;
 const [name, src] = layers[i];
 $('#selected-layer').src = src;
 $('#selected-layer').alt = name;
 $('#layer-label').textContent = name;
 document.querySelectorAll('.layer-options button').forEach((b,j)=>b.setAttribute('aria-pressed', String(i===j)));
}
function changeMode(next){
 mode = next;
 $('#stage').classList.toggle('single', mode !== 'compare');
 $('#original-panel').hidden = mode !== 'compare';
 $('#motion-panel').hidden = mode === 'layers';
 $('#layer-panel').hidden = mode !== 'layers';
 $('.controls').hidden = mode === 'layers';
 $('.layer-options').hidden = mode !== 'layers';
 $('#caption').textContent = captions[mode] || '';
 document.querySelectorAll('nav button').forEach(b=>b.setAttribute('aria-pressed', String(b.dataset.mode===mode)));
 if(mode === 'layers') pause();
}
layers.forEach(([name],i)=>{
 const b = document.createElement('button'); b.type='button'; b.textContent=name; b.onclick=()=>choose(i);
 $('.layer-options').append(b);
});
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>changeMode(b.dataset.mode));
range.oninput=()=>{ time = Number(range.value)/fps; pause(); showFrame(); };
play.onclick=()=>playing ? pause() : start();
$('#rewind').onclick=()=>{ time = 0; pause(); showFrame(); };
$('#speed').onclick=()=>{ rate = rate===1 ? .5 : rate===.5 ? .25 : 1; $('#speed').textContent = rate+'×'; };
$('#loop').onclick=()=>{ looping = !looping; $('#loop').setAttribute('aria-pressed', String(looping)); };
if(layers.length) choose(0);
changeMode('compare'); showFrame();
requestAnimationFrame(tick);
</script>
</body>
</html>
"""


def _data_uri(payload: bytes, mime: str) -> str:
    return f"data:{mime};base64," + b64encode(payload).decode("ascii")


def write_layered_viewer(target: Path | str, *, title: str, canvas: tuple[int, int],
                         original_rgba: bytes, frames_rgba: list[bytes] | tuple[bytes, ...] = (),
                         layers: list[tuple[str, bytes]] | tuple[tuple[str, bytes], ...] = (),
                         fps: int = 30, loop: bool = False,
                         captions: dict[str, str] | None = None,
                         encoded_frames: list[str] | tuple[str, ...] | None = None) -> Path:
    """Write a self-contained offline comparison and layer-inspection HTML viewer."""
    w, h = canvas
    if min(w, h) <= 0 or fps <= 0:
        raise ValueError("Invalid canvas or fps")
    frame_uris = (list(encoded_frames) if encoded_frames is not None
                  else [_data_uri(images.png(w, h, f), "image/png") for f in frames_rgba])
    if len(frame_uris) < 2:
        raise ValueError("Expected at least two animation frames")
    orig_uri = _data_uri(images.png(w, h, original_rgba), "image/png")
    layer_uris = [[label, _data_uri(images.png(w, h, rgba), "image/png")] for label, rgba in layers]
    default_captions = {
        "compare": "원화와 동작을 나란히 비교할 수 있습니다.",
        "motion": "느린 속도로 재생하며 각 부위의 움직임을 확인해 보세요.",
        "layers": "부위를 선택하면 원화 위에서 해당 레이어만 선명하게 표시됩니다.",
    }
    if captions:
        default_captions.update(captions)
    duration = (len(frame_uris) - 1) / fps
    escaped = html.escape(title)

    def safe_json(obj) -> str:
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    doc = (_LAYERED_TEMPLATE
           .replace("__TITLE__", f"Morph2D · {escaped}")
           .replace("__HEADING__", escaped)
           .replace("__ORIGINAL__", orig_uri)
           .replace("__FIRST__", frame_uris[0])
           .replace("__FRAMES__", safe_json(frame_uris))
           .replace("__LAYERS__", safe_json(layer_uris))
           .replace("__CAPTIONS__", safe_json(default_captions))
           .replace("__FPS__", str(fps))
           .replace("__MAX_FRAME__", str(len(frame_uris) - 1))
           .replace("__DURATION__", f"{duration:.2f}")
           .replace("__LOOP_ATTR__", "true" if loop else "false")
           .replace("__LOOP_JS__", "true" if loop else "false"))
    out = Path(target)
    out.write_text(doc, encoding="utf-8")
    return out


def write(engine, target, portrait_png):
    models = [knight(), portrait(), hierarchy(), chain(), button()]
    assets = [b64encode(m.encode()).decode() for m in models]
    script = engine.read_text()
    if "\0" in script or "</script" in script.lower():
        raise ValueError("Build with -sSINGLE_FILE_BINARY_ENCODE=0")
    template = Path(__file__).resolve().parents[1]/"examples/viewer.html"
    fallback = "data:image/png;base64," + b64encode(portrait_png.read_bytes()).decode()
    target.write_text(template.read_text().replace("__ASSETS__", json.dumps(assets))
                      .replace("__PORTRAIT__", fallback).replace("__ENGINE__", script))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("engine", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("portrait_png", type=Path)
    args = parser.parse_args()
    write(args.engine, args.target, args.portrait_png)
