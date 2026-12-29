"""Builds the prompts for the generation-time test from part B logs. Output stays in runs/ (not tracked)."""
import json, pathlib
R, END, HISTORY = pathlib.Path(__file__).resolve().parents[1], 225000, 20
SYSTEM = "You are a helpful assistant on a phone call. Reply in one or two short spoken sentences."


def turns(f):
    """[(time the text was available, turn, text, confirmed at)], using the final text or else the latest."""
    rs, out = [json.loads(l) for l in open(f)], []
    conf = {r["turn"]: r["t_action"] for r in rs if r["event"] == "confirmed"}
    ready = {r["turn"]: r for r in rs if r["event"] == "prompt_ready"}
    last = {r["turn"]: r for r in rs if r["event"] == "transcript"}
    for t, at in conf.items():
        r = ready.get(t) or last.get(t)
        if r and r["text"]: out.append((max(r["t_action"], at), t, r["text"], at))
    return out


if __name__ == "__main__":
    rows = []
    for f in sorted((R / "runs/part_b/main").glob("*.jsonl")):
        me, other = turns(f), turns(f.with_name(f.name.replace(".a.", ".X.").replace(".b.", ".a.").replace(".X.", ".b.")))
        for when, t, text, at in me:
            if at > END: continue
            past = sorted([(w, "user", x) for w, u, x, _ in me if u < t] + [(w, "assistant", x) for w, _, x, _ in other if w <= when])[-HISTORY:]
            rows.append(dict(id=f"{f.stem}.{t}", messages=[dict(role="system", content=SYSTEM), *(dict(role=r, content=x) for _, r, x in past), dict(role="user", content=text)]))
    (R / "runs/gen").mkdir(parents=True, exist_ok=True)
    json.dump(rows, open(R / "runs/gen/prompts.json", "w"), ensure_ascii=False)
    n = sorted(sum(len(m["content"].split()) for m in r["messages"]) for r in rows)
    print(len(rows), "prompts; words per prompt: median", n[len(n) // 2], "max", n[-1])
