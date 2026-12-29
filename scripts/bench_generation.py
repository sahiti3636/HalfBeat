"""Times reply text generation against a local vLLM server. Runs on the GPU machine; needs only aiohttp."""
import argparse, asyncio, json, random, re, time

RATE = 501 / 7200          # offered turns per second per simultaneous call, from part B


def sentence_done(text):
    """A sentence has ended once something follows its final mark. Marks inside numbers do not count."""
    return bool(re.search(r"\w[.!?][\"')]*\s+\S", text.strip()))


async def one(s, url, model, p, salt):
    body = dict(model=model, messages=p["messages"], temperature=0, max_tokens=64, stream=True, cache_salt=salt,
                stream_options=dict(include_usage=True))
    t0, first, speak, text, use, why = time.perf_counter(), None, None, "", {}, None
    async with s.post(url + "/v1/chat/completions", json=body) as r:
        r.raise_for_status()
        async for line in r.content:
            if not line.startswith(b"data: ") or line.startswith(b"data: [DONE]"): continue
            d, now = json.loads(line[6:]), (time.perf_counter() - t0) * 1000
            use = d.get("usage") or use
            for c in d["choices"]:
                why = c.get("finish_reason") or why
                if c["delta"].get("content"):
                    first = first or now
                    text += c["delta"]["content"]
                    if speak is None and sentence_done(text): speak = now
    done = (time.perf_counter() - t0) * 1000
    return dict(id=p["id"], first_ms=first, speak_ms=speak or done, done_ms=done, finish=why, text=text,
                prompt_tokens=use.get("prompt_tokens"), tokens=use.get("completion_tokens"))


async def main(a):
    import aiohttp
    prompts, rng, out = json.load(open(a.prompts)), random.Random(0), {}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120), connector=aiohttp.TCPConnector(limit=0)) as s:
        for i in range(5): await one(s, a.url, a.model, prompts[i], f"warm{i}")
        out["single"] = dict(rows=[await one(s, a.url, a.model, p, f"single-{p['id']}") for p in prompts])
        for calls in a.calls:
            t0, tasks, t, sent = time.perf_counter(), [], 0.0, 0
            while (t := t + rng.expovariate(calls * RATE)) < a.secs:
                await asyncio.sleep(max(0, t0 + t - time.perf_counter()))
                tasks.append(asyncio.create_task(one(s, a.url, a.model, rng.choice(prompts), f"{calls}-{sent}"))); sent += 1
            await asyncio.sleep(max(0, t0 + a.secs - time.perf_counter()))
            done, late = await asyncio.wait(tasks, timeout=10)
            out[f"calls{calls}"] = dict(sent=sent, finished=len(done), rows=[x.result() for x in done if not x.exception()],
                                        errors=sum(bool(x.exception()) for x in done))
            for x in late: x.cancel()
            await asyncio.sleep(5)
            print(calls, "calls:", sent, "sent,", len(done), "finished", flush=True)
    json.dump(out, open(a.out, "w"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompts", default="prompts.json"); ap.add_argument("--out", default="result.json")
    ap.add_argument("--url", default="http://127.0.0.1:8000"); ap.add_argument("--model", default="qwen")
    ap.add_argument("--calls", type=int, nargs="*", default=[20, 100, 300, 600]); ap.add_argument("--secs", type=float, default=75)
    asyncio.run(main(ap.parse_args()))
