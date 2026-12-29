"""Phase 2 part A: pick about 15 minutes of natural speech for correction by ear.
Fixed seed, equal time per speaker, only audio after 60% of a conversation. The draft text is the supplied
machine transcript, not our recognizer's output, so it favours neither finalization rule."""
import json, pathlib, random, sys
import soundfile as sf
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from halfbeat.audio import load_mono16k

R = pathlib.Path(__file__).resolve().parents[1]
SRC, OUT = R / "data/openyap_sample/audio", R / "data/transcript_check"
PER_SPEAKER, LO, HI, EDGE, WORDS, PAD = 4, 24, 32, 0.6, 30, 0.25

if (OUT / "corrected.json").exists():
    sys.exit("corrected.json exists; not replacing clips that have already been checked")
(OUT / "clips").mkdir(parents=True, exist_ok=True)
rng, options, pair = random.Random(20261229), {}, {}
for f in sorted(SRC.glob("*.json")):
    d = json.load(open(f))
    ids = [d["speakers"][c]["speaker_id"] for c in "ab"]
    for c, spk in zip("ab", ids):
        pair[spk] = "+".join(sorted(ids))
        w, dur, found = d["transcripts"][c]["words"], d["duration_seconds"], []
        starts = [i for i in range(1, len(w)) if w[i]["start"] - PAD >= .6 * dur and w[i]["start"] - w[i-1]["end"] >= EDGE]
        ends = [i for i in range(len(w) - 1) if w[i+1]["start"] - w[i]["end"] >= EDGE]
        for i in starts:
            for j in ends:
                n = w[j]["end"] - w[i]["start"]
                if j > i and LO <= n <= HI and j - i + 1 >= WORDS:
                    found.append((w[i]["start"] - PAD, w[j]["end"] + PAD, " ".join(x["word"] for x in w[i:j+1])))
        if found:
            options.setdefault(spk, {})[(d["conversation_id"], c)] = found
clips = []
for spk in sorted(options):
    pool, taken = options[spk], []
    while len(taken) < PER_SPEAKER and any(pool.values()):
        for key in sorted(pool):                     # one clip per conversation before taking a second
            ok = [o for o in pool[key] if all(k != key or o[1] <= s or o[0] >= e for k, s, e, _ in taken)]
            pool[key] = ok
            if ok and len(taken) < PER_SPEAKER:
                taken.append((key, *rng.choice(ok)))
    clips += [(spk, *t) for t in taken]
rng.shuffle(clips)
man = []
for n, (spk, (conv, c), s, e, text) in enumerate(clips, 1):
    x = load_mono16k(SRC / f"{conv}.{c}.flac", s, e - s)
    sf.write(OUT / "clips" / f"{n:02d}.wav", x, 16000)
    man.append(dict(id=f"{n:02d}", conversation=conv, channel=c, speaker=spk, group=pair[spk],
                    start=round(s, 3), end=round(e, 3), draft=text))
json.dump(man, open(OUT / "clips.json", "w"), indent=1)
print(len(man), "clips,", round(sum(m["end"] - m["start"] for m in man) / 60, 1), "min,", len({m["speaker"] for m in man}),
      "speakers,", len({m["group"] for m in man}), "groups,", sum(len(m["draft"].split()) for m in man), "words")
for s in sorted(options):
    print(s, len([m for m in man if m["speaker"] == s]), "clips from", len({m["conversation"] for m in man if m["speaker"] == s}), "conversations")
