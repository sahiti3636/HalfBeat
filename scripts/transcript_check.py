"""Local page for correcting transcript clips by ear. Every edit is saved to data/transcript_check/corrected.json.
Run: .venv/bin/python scripts/transcript_check.py     natural clips
     .venv/bin/python scripts/transcript_check.py --lines   recorded lines that differ from the script     (Ctrl+C to stop; progress is kept)"""
import http.server, json, os, pathlib, re, sys, threading, time, webbrowser
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from halfbeat.scoring import critical

LINES = "--lines" in sys.argv
D = pathlib.Path(os.environ.get("CLIPS_DIR", pathlib.Path(__file__).resolve().parents[1] / "data" / ("scripted_check" if LINES else "transcript_check")))
PORT, SAVED, LOCK = int(os.environ.get("PORT", 8766 if LINES else 8765)), D / "corrected.json", threading.Lock()
CLIPS = {c["id"]: c for c in json.load(open(D / "clips.json"))}
PAGE = r"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Transcript check</title><style>
:root{color-scheme:light dark;--line:color-mix(in srgb,CanvasText 22%,Canvas);--soft:color-mix(in srgb,CanvasText 65%,Canvas)}
body{font:17px/1.55 system-ui;max-width:760px;margin:0 auto;padding:28px 20px 60px;background:Canvas;color:CanvasText}
h1{font-size:22px;margin:0 0 4px}p{margin:6px 0}.soft{color:var(--soft);font-size:15px}
textarea{width:100%;box-sizing:border-box;font:19px/1.6 system-ui;padding:14px;min-height:230px;border:1px solid var(--line);border-radius:8px;background:Canvas;color:CanvasText}
audio{width:100%;margin:14px 0}button{font:inherit;padding:8px 14px;border:1px solid var(--line);border-radius:8px;background:Canvas;color:CanvasText;cursor:pointer}
button.main{background:#1d5fd0;color:#fff;border-color:#1d5fd0}.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:12px 0}
#nav{display:flex;flex-wrap:wrap;gap:5px;margin:16px 0}#nav button{padding:3px 0;width:38px;font-size:14px}
#nav .done{background:color-mix(in srgb,#2a8a4a 30%,Canvas)}#nav .skip{text-decoration:line-through}#nav [aria-current]{outline:2px solid #1d5fd0;outline-offset:1px}
#crit span{display:inline-block;border:1px solid var(--line);border-radius:6px;padding:0 7px;margin:2px 4px 2px 0}
kbd{font:14px ui-monospace,monospace;border:1px solid var(--line);border-radius:4px;padding:0 5px}li{margin:3px 0}</style>
<h1>Transcript check</h1><p id="prog" class="soft" aria-live="polite"></p><div id="nav"></div>
<audio id="a" controls></audio>
<div class="row"><button id="play">Play or pause <kbd>Esc</kbd></button><button id="back">Back 3 s <kbd>Shift+Esc</kbd></button>
<label>Speed <select id="sp"><option>0.75<option selected>1<option>1.25<option>1.5</select></label></div>
<textarea id="t" spellcheck="false" aria-label="Transcript"></textarea>
<div class="row"><button id="ok" class="main">Correct, next clip</button><button id="skip">Skip this clip</button><span id="st" class="soft" aria-live="polite"></span></div>
<p class="soft">Names, dates, numbers and negatives found:</p><div id="crit"></div>
<h2 style="font-size:17px;margin-top:26px">What to type</h2><ul class="soft">
<li>Type exactly what is said, including repeated words and false starts. Leave out "um" and "uh".</li>
<li>Do not tidy the grammar. Punctuation does not need to be perfect.</li>
<li>Capitalize names and places. If one starts a sentence, put * before it, like *Paris.</li>
<li>Numbers can be words or digits.</li>
<li>If you can't make out a large part, use Skip this clip. For one unclear word, type your best guess.</li></ul>
<script>
const $=i=>document.getElementById(i);let C=[],k=0,timer,url;
const show=async i=>{clearTimeout(timer);k=i;const c=C[k];$('t').value=c.text;$('st').textContent='';crit(c.critical);nav();
 const b=await(await fetch('/clips/'+c.id+'.wav')).blob();if(C[k]!==c)return;if(url)URL.revokeObjectURL(url);url=URL.createObjectURL(b);
 $('a').src=url;$('a').playbackRate=+$('sp').value;$('a').play().catch(()=>{});};
const crit=w=>{$('crit').replaceChildren(...w.map(x=>{const s=document.createElement('span');s.textContent=x;return s}))};
const nav=()=>{$('prog').textContent=C.filter(c=>c.status).length+' of '+C.length+' clips checked';
 $('nav').replaceChildren(...C.map((c,i)=>{const b=document.createElement('button');b.textContent=c.id;b.className=c.status||'';b.title=c.status||'not checked';if(i===k)b.setAttribute('aria-current','true');b.onclick=async()=>{if(await save(C[k].status))show(i)};return b}))};
const save=async status=>{clearTimeout(timer);const c=C[k];c.text=$('t').value;c.status=status;
 try{const r=await fetch('/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:c.id,text:c.text,status})});
 if(!r.ok)throw 0;c.critical=(await r.json()).critical;if(C[k]===c){crit(c.critical);$('st').textContent='Saved'}return true}
 catch(e){$('st').textContent='Not saved. Check that the script is still running.';return false}};
const next=async s=>{if(s==='done'&&!$('t').value.trim()){$('st').textContent='The text is empty. Use Skip this clip instead.';return}
 if(!await save(s))return;let j=C.findIndex((c,i)=>i>k&&!c.status);if(j<0)j=C.findIndex(c=>!c.status);
 if(j<0){nav();$('a').pause();$('st').textContent='All clips are checked. You can close this page.'}else show(j)};
$('ok').onclick=()=>next('done');$('skip').onclick=()=>next('skip');
$('play').onclick=()=>$('a').paused?$('a').play():$('a').pause();$('back').onclick=()=>{$('a').currentTime=Math.max(0,$('a').currentTime-3);$('a').play()};
$('sp').onchange=()=>$('a').playbackRate=+$('sp').value;
$('t').oninput=()=>{$('st').textContent='';clearTimeout(timer);timer=setTimeout(()=>save(C[k].status),600)};
addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();(e.shiftKey?$('back'):$('play')).click()}if(e.key==='Enter'&&(e.metaKey||e.ctrlKey)){e.preventDefault();$('ok').click()}});
fetch('/state').then(r=>r.json()).then(d=>{C=d;const j=C.findIndex(c=>!c.status);show(j<0?0:j)});
</script></html>"""


def saved():
    return json.load(open(SAVED)) if SAVED.exists() else {}


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def out(self, body, kind="application/json", code=200):
        body = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store")):
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)

    def local(self):
        ok = self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
        if not ok: self.out("{}", code=403)
        return ok

    def do_GET(self):
        if not self.local(): return
        m = re.fullmatch(r"/clips/(\d\d)\.wav", self.path)
        if self.path == "/": self.out(PAGE, "text/html; charset=utf-8")
        elif self.path == "/state":
            s, rows = saved(), []
            for i, c in CLIPS.items():
                text = s.get(i, {}).get("text", c["draft"])
                rows.append(dict(id=i, text=text, status=s.get(i, {}).get("status"), critical=critical(text)))
            self.out(json.dumps(rows))
        elif m and m[1] in CLIPS: self.out((D / "clips" / f"{m[1]}.wav").read_bytes(), "audio/wav")
        else: self.out("{}", code=404)

    def do_POST(self):
        if not self.local(): return
        if self.path != "/save" or self.headers.get("Content-Type") != "application/json": return self.out("{}", code=400)
        r = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if r["id"] not in CLIPS or r["status"] not in (None, "done", "skip"): return self.out("{}", code=400)
        with LOCK:
            s = saved()
            s[r["id"]] = dict(text=r["text"], status=r["status"], saved=time.strftime("%Y-%m-%dT%H:%M:%S"))
            tmp = SAVED.with_suffix(".tmp"); tmp.write_text(json.dumps(s, indent=1, ensure_ascii=False)); tmp.replace(SAVED)
        self.out(json.dumps(dict(critical=critical(r["text"]))))


if __name__ == "__main__":
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"Open http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
    if "--no-browser" not in sys.argv: webbrowser.open(f"http://127.0.0.1:{PORT}")
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
