"""Row L.2: action segments per hand from a vision-language model over the clip. PROPOSED. Runs on the box.

    $XRAY_FS/envs/vlm/bin/python box/components/vlm/label_actions.py <clip folder> [<clip folder> ...]
        [--model Qwen/Qwen3-VL-4B-Instruct] [--fps 2] [--max_side 448] [--window 60] [--overlap 10]
        [--no_tags] [--prompt fine|task] [--out action_segments.json]

The model sees frames of video.mp4 sampled at --fps, each preceded by its time in seconds ("t=12.5s"), so
the times it answers in need no timestamp encoding of its own. By default each frame carries the chain's
own hand boxes from hands23.npz (row 4.1's detector), drawn as "L" and "R", because which hand is which is
what the per-hand rows score; --no_tags leaves the frames bare (the runner's choice: on the tuning clip the boxes made boundaries worse). Nothing from any dataset's annotation is
given: no list of action names, no object names. The one convention in the prompt is the usual one for
two-handed egocentric labelling: a hand that only holds or steadies an object is labelled "hold <object>".

Long clips are cut into --window second windows overlapping by --overlap; a segment is kept from the window
whose inner part (overlap trimmed off both sides, except at the clip's ends) holds its midpoint.

Writes <clip>/action_segments.json:
    {"model", "fps", "tags", "actions": [{"hand", "start", "end" (video frames, inclusive), "start_s", "end_s",
     "verb", "object", "desc"}], "raw": [model output per window], "seconds"}
"""
import argparse, json, os, re, time
import cv2
import numpy as np
from PIL import Image

PROMPT = (
    "These are frames from a video recorded by a camera on a person's head, looking at their hands. "
    "Each frame is preceded by its time in seconds.{tags}\n"
    "Split what EACH hand does into a sequence of actions over time. {unit} When a hand only "
    "holds or steadies an object while the other hand works, label it \"hold <object>\". Leave out times when a "
    "hand does nothing or is not visible. The actions of one hand must not overlap in time.\n"
    "Answer with JSON only, no other text, in this form:\n"
    "{{\"segments\": [{{\"hand\": \"left\" or \"right\", \"start\": seconds, \"end\": seconds, \"verb\": \"...\", "
    "\"object\": \"...\", \"desc\": \"one short sentence\"}}]}}")
UNITS = {
    "fine": "An action is one goal-directed step on an object (for example: pick up the cup, open the jar lid, wipe the table, put the cup down).",
    "task": ("An action is one complete step toward a goal, from reaching for an object until the hand is done with it: picking "
             "something up and putting it somewhere is ONE action (\"put the cup on the shelf\"), not three. Do not split an action "
             "into reaching, picking up and placing. Name each action by what it achieves (for example: put the cup on the shelf, "
             "open the jar, pour water into the glass, wipe the table)."),
}
TAGS = " The person's left hand is boxed in blue and marked L; the right hand is boxed in orange and marked R."


def hand_boxes(clip, T):
    p = os.path.join(clip, "hands23.npz")
    if not os.path.exists(p):
        return {}
    d = np.load(p, allow_pickle=True); best = {}
    for i in range(len(d["frame"])):
        k = (int(d["frame"][i]), int(d["side"][i]))
        if k not in best or d["hand_score"][i] > d["hand_score"][best[k]]:
            best[k] = i
    return {k: np.asarray(d["hand_box"][i], float) for k, i in best.items()}, int(d["stride"])


def frames(clip, fps, max_side, tags):
    cap = cv2.VideoCapture(os.path.join(clip, "video.mp4")); vfps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    T = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); step = vfps / fps
    want = set(int(round(k * step)) for k in range(int(T / step) + 1)); out = []
    hb = hand_boxes(clip, T) if tags else {}
    boxes, stride = hb if hb else ({}, 1)
    for t in range(T):
        ok, im = cap.read()
        if not ok:
            break
        if t not in want:
            continue
        for side, col, lab in ((0, (255, 128, 0), "L"), (1, (0, 140, 255), "R")):     # BGR: blue, orange
            near = [f for f in range(t - stride + 1, t + stride) if (f, side) in boxes]
            if near:
                x0, y0, x1, y1 = boxes[(min(near, key=lambda f: abs(f - t)), side)].astype(int)
                cv2.rectangle(im, (x0, y0), (x1, y1), col, 4)
                cv2.putText(im, lab, (x0 + 6, y0 + 40), cv2.FONT_HERSHEY_SIMPLEX, 1.4, col, 4)
        h, w = im.shape[:2]; s = max_side / max(h, w)
        im = cv2.resize(im, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
        out.append((t, t / vfps, Image.fromarray(im[:, :, ::-1])))
    return out, vfps, T


def parse(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return []
    try:
        return json.loads(m.group(0)).get("segments", [])
    except json.JSONDecodeError:
        return []


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("clips", nargs="+", help="one or more clip folders; the model loads once")
    ap.add_argument("--model", default="Qwen/Qwen3-VL-4B-Instruct"); ap.add_argument("--fps", type=float, default=2.0)
    ap.add_argument("--max_side", type=int, default=448); ap.add_argument("--window", type=float, default=60.0)
    ap.add_argument("--overlap", type=float, default=10.0); ap.add_argument("--no_tags", action="store_true")
    ap.add_argument("--quant4", action="store_true", help="load the weights in 4 bits (needs bitsandbytes); for Qwen3-VL-32B on a 40 GB card")
    ap.add_argument("--prompt", default="fine", choices=sorted(UNITS), help="fine: one step per goal-directed motion; task: one action per completed task step")
    ap.add_argument("--max_new_tokens", type=int, default=2000); ap.add_argument("--out", default="action_segments.json")
    a = ap.parse_args(); t0 = time.time()
    import torch
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    proc = AutoProcessor.from_pretrained(a.model)                  # first: it fails fast on a missing library
    kw = {}
    if a.quant4:                                                   # 4-bit weights (bitsandbytes NF4): Qwen3-VL-32B fits an A100 40 GB this way
        from transformers import BitsAndBytesConfig
        kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16)
    model = Qwen3VLForConditionalGeneration.from_pretrained(a.model, torch_dtype=torch.bfloat16, device_map="cuda", attn_implementation="sdpa", **kw)
    for clip in a.clips:
        t1 = time.time()
        F, vfps, T = frames(clip, a.fps, a.max_side, not a.no_tags); dur = T / vfps
        starts = [0.0] if dur <= a.window else list(np.arange(0, max(dur - a.overlap, 1e-6), a.window - a.overlap))
        actions, raw = [], []
        for w0 in starts:
            w1 = min(w0 + a.window, dur); sub = [f for f in F if w0 <= f[1] <= w1]
            content = []
            for _, ts, im in sub:
                content += [{"type": "text", "text": "t=%.1fs" % ts}, {"type": "image", "image": im}]
            content.append({"type": "text", "text": PROMPT.format(tags="" if a.no_tags else TAGS, unit=UNITS[a.prompt])})
            inp = proc.apply_chat_template([{"role": "user", "content": content}], tokenize=True, add_generation_prompt=True,
                                           return_dict=True, return_tensors="pt").to(model.device)
            with torch.no_grad():
                gen = model.generate(**inp, max_new_tokens=a.max_new_tokens, do_sample=False)
            text = proc.batch_decode(gen[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)[0]
            raw.append(dict(window=[float(w0), float(w1)], n_frames=len(sub), n_tokens=int(inp["input_ids"].shape[1]), text=text))
            lo = w0 + (a.overlap / 2 if w0 > 0 else 0); hi = w1 - (a.overlap / 2 if w1 < dur else 0)
            for s in parse(text):
                try:
                    st, en = float(s["start"]), float(s["end"]); hand = str(s["hand"]).lower()
                except (KeyError, TypeError, ValueError):
                    continue
                if hand not in ("left", "right") or en < st or not lo <= (st + en) / 2 <= hi:
                    continue
                actions.append(dict(hand=hand, start=int(max(0, round(st * vfps))), end=int(min(T - 1, round(en * vfps))), start_s=st, end_s=en,
                                    verb=str(s.get("verb", "")), object=str(s.get("object", "")), desc=str(s.get("desc", ""))))
            print("window %.0f-%.0f s: %d frames, %d tokens, %d segments kept" % (w0, w1, len(sub), raw[-1]["n_tokens"], len(parse(text))), flush=True)
        actions.sort(key=lambda s: (s["start"], s["hand"]))
        json.dump(dict(model=a.model + (" (4-bit)" if a.quant4 else ""), fps=a.fps, tags=not a.no_tags, prompt=a.prompt, actions=actions, raw=raw, seconds=time.time() - t1),
                  open(os.path.join(clip, a.out), "w"), indent=1)
        print("%d segments (L %d, R %d), %.0f s" % (len(actions), sum(s["hand"] == "left" for s in actions), sum(s["hand"] == "right" for s in actions), time.time() - t1))


if __name__ == "__main__":
    main()
