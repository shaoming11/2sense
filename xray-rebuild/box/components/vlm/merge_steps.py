"""Row L.2, second level: group each hand's fine steps into goal-level actions. PROPOSED. Runs on the box, text only.

    $XRAY_FS/envs/vlm/bin/python box/components/vlm/merge_steps.py <clip folder> [<clip folder> ...]
        [--in action_segments.json] [--out action_segments_merged.json] [--model Qwen/Qwen3-VL-8B-Instruct] [--max_gpu_gb 0]

Why: on the 16 sweep 3 clips about 7 of the 22 misnamed or missed true actions were split into correct finer steps
("pick up the donut", then "place the donut" where the truth has one "assemble"; "lift the lid", "adjust the screen"
where it has "open the laptop lid"). The first pass's steps are kept; this adds a coarser level made of them.

The model sees both hands' steps as text (times, verb, object, sentence), never the frames and nothing from any
dataset's annotation, and is asked to group each hand's consecutive steps into actions that each achieve one goal,
and to give both hands the same action when they do one thing together. Each action spans its first step's start to
its last step's end.

Writes <clip>/<out>: {"actions": the goal-level actions (hand, start, end, verb, object, desc, steps: indices into
"steps"), "steps": the input's segments, "merged_by"}.
"""
import argparse, json, os, re, time

PROMPT = (
    "Below are the steps each hand of a person was seen doing in a video from a head camera, with times in seconds.\n"
    "{listing}\n"
    "Group each hand's CONSECUTIVE steps into actions, where one action achieves one goal (for example \"pick up the cup\" "
    "then \"put the cup on the shelf\" is one action, \"move the cup to the shelf\"; \"lift the lid\" then \"push the lid back\" "
    "is one action, \"open the box\"). A step that already achieves a goal on its own stays a single action. When both hands "
    "do one thing together (for example one hand holds the bottle while the other pours from it, or both carry a box), give "
    "each hand that same action, unless one hand only holds or steadies something, which is then \"hold <object>\". Every "
    "step belongs to exactly one action of its own hand.\n"
    "Answer with JSON only: {{\"actions\": [{{\"hand\": \"left\" or \"right\", \"steps\": [step numbers], \"verb\": \"...\", "
    "\"object\": \"...\", \"desc\": \"one short sentence\"}}]}}")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("clips", nargs="+")
    ap.add_argument("--in", dest="inp", default="action_segments.json"); ap.add_argument("--out", default="action_segments_merged.json")
    ap.add_argument("--model", default="Qwen/Qwen3-VL-8B-Instruct"); ap.add_argument("--max_gpu_gb", type=int, default=0)
    a = ap.parse_args()
    import torch
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    proc = AutoProcessor.from_pretrained(a.model)
    kw = dict(device_map="auto", max_memory={0: "%dGiB" % a.max_gpu_gb, "cpu": "120GiB"}) if a.max_gpu_gb else dict(device_map="cuda")
    model = Qwen3VLForConditionalGeneration.from_pretrained(a.model, torch_dtype=torch.bfloat16, attn_implementation="sdpa", **kw)
    for clip in a.clips:
        t1 = time.time(); src = json.load(open(os.path.join(clip, a.inp))); steps = src["actions"]; fps = float(src.get("video_fps", 30.0))
        if not steps:
            json.dump(dict(actions=[], steps=[], merged_by=dict(model=a.model)), open(os.path.join(clip, a.out), "w")); continue
        listing = "\n".join("%d. %s hand, %.1f-%.1fs: %s %s (%s)" % (i + 1, s["hand"], s.get("start_s", s["start"] / fps), s.get("end_s", s["end"] / fps),
                                                               s.get("verb", ""), s.get("object", ""), s.get("desc", "")) for i, s in enumerate(steps))
        inp = proc.apply_chat_template([{"role": "user", "content": [{"type": "text", "text": PROMPT.format(listing=listing)}]}], tokenize=True,
                                       add_generation_prompt=True, return_dict=True, return_tensors="pt").to(model.device)
        with torch.no_grad():
            g = model.generate(**inp, max_new_tokens=1500, do_sample=False)
        text = proc.batch_decode(g[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)[0]
        m = re.search(r"\{.*\}", text, re.S)
        try:
            groups = json.loads(m.group(0)).get("actions", []) if m else []
        except json.JSONDecodeError:
            groups = []
        used, out = set(), []
        for gr in groups:
            idx = sorted({int(k) - 1 for k in gr.get("steps", []) if str(k).isdigit() and 0 < int(k) <= len(steps)})
            idx = [k for k in idx if k not in used and steps[k]["hand"] == str(gr.get("hand", "")).lower()]
            if not idx:
                continue
            used |= set(idx)
            out.append(dict(hand=steps[idx[0]]["hand"], start=min(steps[k]["start"] for k in idx), end=max(steps[k]["end"] for k in idx),
                            verb=str(gr.get("verb", "")), object=str(gr.get("object", "")), desc=str(gr.get("desc", "")), steps=idx))
        for k, s in enumerate(steps):                       # a step the model left out stays an action of its own
            if k not in used:
                out.append(dict(hand=s["hand"], start=s["start"], end=s["end"], verb=s.get("verb", ""), object=s.get("object", ""),
                                desc=s.get("desc", ""), steps=[k]))
        out.sort(key=lambda s: (s["start"], s["hand"]))
        json.dump(dict(actions=out, steps=steps, merged_by=dict(model=a.model, raw=text, seconds=time.time() - t1)),
                  open(os.path.join(clip, a.out), "w"), indent=1)
        print("%s: %d steps -> %d actions, %.0f s" % (os.path.basename(os.path.normpath(clip)), len(steps), len(out), time.time() - t1), flush=True)


if __name__ == "__main__":
    main()
