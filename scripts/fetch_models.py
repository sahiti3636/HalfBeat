"""Download the pinned models needed on CPU (Phases 0-2)."""
import pathlib, urllib.request, concurrent.futures as cf
import yaml
from huggingface_hub import hf_hub_download, snapshot_download

ROOT = pathlib.Path(__file__).resolve().parents[1]
M, OUT = yaml.safe_load(open(ROOT / "configs/models.yaml")), ROOT / "data/models"
OUT.mkdir(parents=True, exist_ok=True)


def silero():
    p = OUT / "silero_vad.onnx"
    if not p.exists():
        urllib.request.urlretrieve("https://raw.githubusercontent.com/snakers4/silero-vad/"
                                   f"{M['silero_vad']['commit']}/src/silero_vad/data/silero_vad.onnx", p)


jobs = [silero, lambda: hf_hub_download(M["smart_turn"]["repo"], M["smart_turn"]["file"],
                                        revision=M["smart_turn"]["revision"], local_dir=OUT)]
jobs += [lambda n=n, a=a: snapshot_download(a["repo"], revision=a["revision"], local_dir=OUT / n)
         for n, a in M["asr_candidates"].items()]
with cf.ThreadPoolExecutor(5) as ex:
    [f.result() for f in [ex.submit(j) for j in jobs]]
for p in sorted(OUT.glob("**/*")):
    if p.suffix in (".onnx", ".bin"):
        print(p.relative_to(OUT), p.stat().st_size)
