"""Row L.2, second pass: rename each action segment from a close look at its own frames. PROPOSED. Runs on the box.

    $XRAY_FS/envs/vlm/bin/python box/components/vlm/name_segments.py <clip folder> [<clip folder> ...]
        [--in action_segments.json] [--out action_segments_named.json] [--model Qwen/Qwen3-VL-8B-Instruct]
        [--n_crops 6] [--crop_side 448] [--views mid|ends] [--hint]

Why: on the 16 sweep 3 clips the first pass (label_actions.py, the whole clip at 448 px) got most segment boundaries
roughly right but named a third of the action frames right. The misses were mostly not missing segments but wrong
names: a name tied to the neighbouring span (the list of steps right, shifted by one), objects misread at low
resolution (a test-tube holder as "a wooden clip"), and direction (taking out for putting in).

What it does: boundaries are kept. For each segment the model sees only that span: one whole frame from its middle,
then up to --n_crops close-ups from its start to its end, each a crop around that hand's box from hands23.npz
(row 4.1's detector) joined with the box of the object Hands23 says it touches (unless that box covers a quarter of the frame or more,
as it does for the table), enlarged 1.6 times, at native
resolution, each preceded by its time. It is asked for the whole span as one action, with where an object ends up.
A frame with no box for that hand falls back to the whole frame. Nothing from any dataset's annotation is given.

Writes <clip>/<out>: the input's segments with verb, object and desc replaced, the first pass's kept as first_*.
"""
import argparse, json, os, re, time
import cv2
import numpy as np
from PIL import Image

PROMPT = (
    "The images show the {side} hand of a person wearing a head camera, from t={t0:.1f}s to t={t1:.1f}s. {views}"
    "{hint}"
    "Describe what the {side} hand does over this whole time as ONE action toward a goal, from start to end. Name the "
    "object precisely (what it is, not just its colour or material). If the hand moves an object, say where it ends up "
    "(for example \"put the cup into the box\" or \"take the cup out of the box\"); watch the order of the close-ups to "
    "get the direction right. If the hand only holds or steadies something while the other hand does the work, say "
    "\"hold <object>\".\n"
    "Answer with JSON only: {{\"verb\": \"...\", \"object\": \"...\", \"desc\": \"one short sentence\"}}")


VIEWS = {
    "mid": ("The first image is the whole view at the middle of that time; the others are close-ups around the {side} hand, "
            "in time order, each preceded by its time.\n"),
    "ends": ("The first and last images are the whole view at the start and at the end of that time; between them are "
             "close-ups around the {side} hand, in time order, each preceded by its time. Use the whole views for what the "
             "objects are and where things are, and the close-ups for what the hand does.\n"),
}
HINT = ("A first look at the whole video described this time as: \"{first}\". It may be wrong about the object, the "
        "direction or the timing; trust what you see here.\n")


def boxes(clip, area):
    p = os.path.join(clip, "hands23.npz")
    if not os.path.exists(p):
        return {}, 1
    d = np.load(p, allow_pickle=True); best = {}
    for i in range(len(d["frame"])):
        k = (int(d["frame"][i]), int(d["side"][i]))
        if k not in best or d["hand_score"][i] > d["hand_score"][best[k]]:
            best[k] = i
    out = {}
    for k, i in best.items():
        b = np.asarray(d["hand_box"][i], float)
        ob = d["obj_box"][i]
        ob = np.asarray(ob, float) if ob is not None and np.size(ob) == 4 else np.full(4, np.nan)
        if np.isfinite(ob).all() and (ob[2] - ob[0]) * (ob[3] - ob[1]) < 0.25 * area:   # a table-sized "object" is left out
            b = np.array([min(b[0], ob[0]), min(b[1], ob[1]), max(b[2], ob[2]), max(b[3], ob[3])])
        out[k] = b
    return out, int(d["stride"])


def crop(im, b, side):
    H, W = im.shape[:2]; cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    s = max(b[2] - b[0], b[3] - b[1]) * 1.6; s = min(max(s, 160), min(H, W))
    x0 = int(np.clip(cx - s / 2, 0, W - s)); y0 = int(np.clip(cy - s / 2, 0, H - s)); c = im[y0:y0 + int(s), x0:x0 + int(s)]
    c = cv2.resize(c, (side, side), interpolation=cv2.INTER_CUBIC)
    return Image.fromarray(c[:, :, ::-1])


def whole(im, side):
    h, w = im.shape[:2]; s = side / max(h, w)
    return Image.fromarray(cv2.resize(im, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)[:, :, ::-1])


def parse(text):
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("clips", nargs="+")
    ap.add_argument("--in", dest="inp", default="action_segments.json"); ap.add_argument("--out", default="action_segments_named.json")
    ap.add_argument("--model", default="Qwen/Qwen3-VL-8B-Instruct"); ap.add_argument("--n_crops", type=int, default=6)
    ap.add_argument("--crop_side", type=int, default=448)
    ap.add_argument("--views", default="mid", choices=sorted(VIEWS), help="mid: one whole view from the middle; ends: whole views at start and end")
    ap.add_argument("--max_gpu_gb", type=int, default=0, help="cap GPU memory and put the rest of the model in RAM (slower); 0 = all on the GPU")
    ap.add_argument("--hint", action="store_true", help="give the first pass's sentence, to be corrected")
    a = ap.parse_args()
    import torch
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    proc = AutoProcessor.from_pretrained(a.model)
    kw = dict(device_map="auto", max_memory={0: "%dGiB" % a.max_gpu_gb, "cpu": "120GiB"}) if a.max_gpu_gb else dict(device_map="cuda")
    model = Qwen3VLForConditionalGeneration.from_pretrained(a.model, torch_dtype=torch.bfloat16, attn_implementation="sdpa", **kw)
    for clip in a.clips:
        t1 = time.time(); src = json.load(open(os.path.join(clip, a.inp)))
        cap = cv2.VideoCapture(os.path.join(clip, "video.mp4")); B, stride = boxes(clip, cap.get(cv2.CAP_PROP_FRAME_WIDTH) * cap.get(cv2.CAP_PROP_FRAME_HEIGHT)); fps = cap.get(cv2.CAP_PROP_FPS) or 30.0; frames = []
        while True:
            ok, im = cap.read()
            if not ok:
                break
            frames.append(im)
        out = []
        for s in src["actions"]:
            side = 0 if s["hand"] == "left" else 1; st, en = s["start"], min(s["end"], len(frames) - 1)
            pick = sorted(set(np.linspace(st, en, a.n_crops).round().astype(int).tolist()))
            if a.views == "mid":
                content = [{"type": "image", "image": whole(frames[(st + en) // 2], a.crop_side)}]
            else:
                content = [{"type": "text", "text": "t=%.1fs (whole view)" % (st / fps)}, {"type": "image", "image": whole(frames[st], a.crop_side)}]
            for t in pick:
                near = [f for f in range(t - stride + 1, t + stride) if (f, side) in B]
                img = crop(frames[t], B[(min(near, key=lambda f: abs(f - t)), side)], a.crop_side) if near else whole(frames[t], a.crop_side)
                content += [{"type": "text", "text": "t=%.1fs" % (t / fps)}, {"type": "image", "image": img}]
            if a.views == "ends":
                content += [{"type": "text", "text": "t=%.1fs (whole view)" % (en / fps)}, {"type": "image", "image": whole(frames[en], a.crop_side)}]
            hint = HINT.format(first=s.get("desc", "")) if a.hint and s.get("desc") else ""
            content.append({"type": "text", "text": PROMPT.format(side=s["hand"], t0=st / fps, t1=en / fps,
                                                                  views=VIEWS[a.views].format(side=s["hand"]), hint=hint)})
            inp = proc.apply_chat_template([{"role": "user", "content": content}], tokenize=True, add_generation_prompt=True,
                                           return_dict=True, return_tensors="pt").to(model.device)
            with torch.no_grad():
                g = model.generate(**inp, max_new_tokens=120, do_sample=False)
            r = parse(proc.batch_decode(g[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)[0])
            n = dict(s); n.update({"first_" + k: s.get(k, "") for k in ("verb", "object", "desc")})
            n.update({k: str(r.get(k, s.get(k, ""))) for k in ("verb", "object", "desc")})
            out.append(n)
        json.dump(dict(src, actions=out, named_by=dict(model=a.model, n_crops=a.n_crops, crop_side=a.crop_side, views=a.views, hint=a.hint, seconds=time.time() - t1)),
                  open(os.path.join(clip, a.out), "w"), indent=1)
        print("%s: %d segments renamed, %.0f s" % (os.path.basename(os.path.normpath(clip)), len(out), time.time() - t1), flush=True)


if __name__ == "__main__":
    main()
