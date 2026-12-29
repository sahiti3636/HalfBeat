"""Listening check for premature confirmations: 50 flagged and 50 unflagged, in random order, without showing which.
Run: .venv/bin/python scripts/listening_check.py          (page; answers are saved at once, Ctrl+C to stop)
     .venv/bin/python scripts/listening_check.py score    (after all are answered)"""
import http.server, json, os, pathlib, random, re, sys, webbrowser
import numpy as np, soundfile as sf
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from halfbeat.audio import load_mono16k
from halfbeat.evaluate import other_turns, turn_endings
from halfbeat.events import EventLog

R = pathlib.Path(__file__).resolve().parents[1]
D, SRC, PORT = pathlib.Path(os.environ.get("CLIPS_DIR", R / "data/listening_check")), R / "data/openyap_sample/audio", int(os.environ.get("PORT", 8767))
KEY, ANS, BEFORE, AFTER, END, N = D / "key.json", D / "answers.json", 8, 5, 225000, 50


def build():
    pool = {True: [], False: []}
    for f in sorted((R / "runs/part_b/main").glob("*.jsonl")):
        conv, c = f.stem[:-2], f.stem[-1]
        d = json.load(open(SRC / f"{conv}.json"))
        log = EventLog(); log.records = [json.loads(l) for l in open(f)]
        t0, t = .25 * d["duration_seconds"], {r["turn"]: r["t_action"] for r in log.of("confirmed")}
        for e in turn_endings(log, other_turns=other_turns(d["transcripts"]["b" if c == "a" else "a"]["words"], t0 * 1000, END)):
            at, flag = t[e["turn"]], e["premature_confirmation"]
            if at <= END and (flag or at + 2000 <= END):
                pool[flag].append(dict(conversation=conv, channel=c, at=t0 + at / 1000, path=e["path"], flagged=flag))
    rng = random.Random(20261229)
    pick = [x for v in pool.values() for x in rng.sample(v, min(N, len(v)))]
    rng.shuffle(pick)
    (D / "clips").mkdir(parents=True, exist_ok=True)
    tick = .25 * np.sin(2 * np.pi * 1000 * np.arange(1280) / 16000) * np.hanning(1280)
    for i, p in enumerate(pick, 1):
        s = max(0, p["at"] - BEFORE)
        a, b = (load_mono16k(SRC / f"{p['conversation']}.{ch}.flac", s, p["at"] + AFTER - s) for ch in (p["channel"], "b" if p["channel"] == "a" else "a"))
        n = min(len(a), len(b)); x = np.stack([a[:n] + .15 * b[:n], .15 * a[:n] + b[:n]], 1)
        x *= .8 / max(.05, float(np.abs(x).max())); k = int((p["at"] - s) * 16000); x[k:k + 1280] += tick[:len(x[k:k + 1280]), None]
        p.update(id=f"{i:03d}", tick=p["at"] - s, pool=len(pool[p["flagged"]]))
        sf.write(D / "clips" / f"{i:03d}.wav", np.clip(x, -1, 1), 16000)
    json.dump(pick, open(KEY, "w"), indent=1)


PAGE = r"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Listening check</title><style>
:root{color-scheme:light dark;--line:color-mix(in srgb,CanvasText 22%,Canvas);--soft:color-mix(in srgb,CanvasText 65%,Canvas)}
body{font:17px/1.55 system-ui;max-width:680px;margin:0 auto;padding:32px 20px;background:Canvas;color:CanvasText}h1{font-size:22px;margin:0}
.soft{color:var(--soft);font-size:15px}audio{width:100%;margin:16px 0 6px}#bar{height:10px;border-radius:5px;background:var(--line);position:relative;margin:0 0 6px}
#pos{position:absolute;inset:0 auto 0 0;background:#1d5fd0;border-radius:5px;width:0}#mark{position:absolute;top:-5px;width:3px;height:20px;background:CanvasText}
button{font:inherit;padding:10px 16px;border:1px solid var(--line);border-radius:8px;background:Canvas;color:CanvasText;cursor:pointer}button[aria-pressed=true]{outline:2px solid #1d5fd0}
.row{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0}kbd{font:14px ui-monospace,monospace;border:1px solid var(--line);border-radius:4px;padding:0 5px}li{margin:4px 0}</style>
<h1>Listening check</h1><p class="soft" id="prog" aria-live="polite"></p>
<audio id="a" controls></audio><div id="bar"><div id="pos"></div><div id="mark"></div></div><p class="soft">The black or white line is where the tick sounds.</p>
<p><strong>When the tick sounded, had the caller finished what they were saying?</strong></p>
<div class="row"><button data-v="finished">Finished <kbd>1</kbd></button><button data-v="not_finished">Not finished <kbd>2</kbd></button><button data-v="unsure">Can't tell <kbd>3</kbd></button></div>
<div class="row"><button id="again">Play again <kbd>Space</kbd></button><button id="prev">Previous <kbd>&larr;</kbd></button><span id="st" class="soft" aria-live="polite"></span></div>
<ul class="soft"><li>Use headphones. The caller is mostly in your left ear, the other person in your right.</li>
<li>Judge only the caller. Listen to what comes after the tick before you answer.</li>
<li>Not finished: they carry on with the same sentence or thought.</li><li>Finished: they were done, even if they later add something new. A complete "yeah" or "mm-hm" counts as finished.</li></ul>
<script>const $=i=>document.getElementById(i),a=$('a');let C=[],k=0;
const show=i=>{k=i;const c=C[k];a.src='/clips/'+c.id+'.wav';a.play().catch(()=>{});prog();$('st').textContent='';};
const prog=()=>{$('prog').textContent='Clip '+(k+1)+' of '+C.length+'. '+C.filter(c=>c.answer).length+' answered.';document.querySelectorAll('[data-v]').forEach(b=>b.setAttribute('aria-pressed',C[k].answer===b.dataset.v))};
a.ontimeupdate=()=>{if(a.duration){$('pos').style.width=100*a.currentTime/a.duration+'%';$('mark').style.left=100*C[k].tick/a.duration+'%'}};
const ans=async v=>{const c=C[k];try{const r=await fetch('/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:c.id,answer:v})});if(!r.ok)throw 0}catch(e){$('st').textContent='Not saved. Check that the script is still running.';return}
c.answer=v;let j=C.findIndex((c,i)=>i>k&&!c.answer);if(j<0)j=C.findIndex(c=>!c.answer);if(j<0){prog();a.pause();$('st').textContent='All clips are answered. You can close this page.'}else show(j)};
document.querySelectorAll('[data-v]').forEach(b=>b.onclick=()=>ans(b.dataset.v));$('again').onclick=()=>{a.currentTime=0;a.play()};$('prev').onclick=()=>k&&show(k-1);
addEventListener('keydown',e=>{if(e.repeat)return;const v={1:'finished',2:'not_finished',3:'unsure'}[e.key];if(v)ans(v);else if(e.key===' '){e.preventDefault();$('again').click()}else if(e.key==='ArrowLeft'){e.preventDefault();$('prev').click()}});
fetch('/state').then(r=>r.json()).then(d=>{C=d;const j=C.findIndex(c=>!c.answer);show(j<0?0:j)});</script></html>"""


def answers(): return json.load(open(ANS)) if ANS.exists() else {}


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def out(self, body, kind="application/json", code=200):
        body = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store")): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        m = re.fullmatch(r"/clips/(\d{3})\.wav", self.path)
        if self.headers.get("Host") != f"127.0.0.1:{PORT}": self.out("{}", code=403)
        elif self.path == "/": self.out(PAGE, "text/html; charset=utf-8")
        elif self.path == "/state":
            got = answers(); self.out(json.dumps([dict(id=p["id"], tick=p["tick"], answer=got.get(p["id"])) for p in json.load(open(KEY))]))
        elif m and (D / "clips" / f"{m[1]}.wav").exists(): self.out((D / "clips" / f"{m[1]}.wav").read_bytes(), "audio/wav")
        else: self.out("{}", code=404)

    def do_POST(self):
        if self.headers.get("Host") != f"127.0.0.1:{PORT}" or self.path != "/save" or self.headers.get("Content-Type") != "application/json": return self.out("{}", code=400)
        r = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if r["id"] not in {p["id"] for p in json.load(open(KEY))} or r["answer"] not in ("finished", "not_finished", "unsure"): return self.out("{}", code=400)
        got = answers(); got[r["id"]] = r["answer"]
        tmp = ANS.with_suffix(".tmp"); tmp.write_text(json.dumps(got, indent=1)); tmp.replace(ANS); self.out("{}")


def score():
    key, got = json.load(open(KEY)), answers()
    if len(got) < len(key): sys.exit(f"{len(got)} of {len(key)} answered; the score is shown when all are done")
    rate, size = {}, {}
    for flag in (True, False):
        v = [got[p["id"]] for p in key if p["flagged"] == flag]
        yes, no = v.count("not_finished"), v.count("finished")
        rate[flag], size[flag] = yes / max(1, yes + no), next(p["pool"] for p in key if p["flagged"] == flag)
        print("flagged" if flag else "not flagged", f"({size[flag]} in total): not finished {yes}, finished {no}, can't tell {v.count('unsure')}")
    print(f"Proxy rate {100 * size[True] / sum(size.values()):.1f}%; corrected premature confirmation rate {100 * sum(rate[f] * size[f] for f in rate) / sum(size.values()):.1f}%")


if __name__ == "__main__":
    if not KEY.exists(): build()
    if "score" in sys.argv: score()
    else:
        srv = http.server.HTTPServer(("127.0.0.1", PORT), H); print(f"Open http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
        if "--no-browser" not in sys.argv: webbrowser.open(f"http://127.0.0.1:{PORT}")
        try: srv.serve_forever()
        except KeyboardInterrupt: pass
