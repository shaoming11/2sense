"""Scorer helper for row L.2: map free-text action descriptions to OakInk2's primitive names with a language model.
SCORING ONLY: the labeller never sees the list. Runs on the box (vlm environment).

    $XRAY_FS/envs/vlm/bin/python box/components/vlm/map_names.py --program <OakInk2 program folder> \
        --files <action_segments.json or labels_gt.json> [...] [--model Qwen/Qwen3-VL-8B-Instruct]

For each segment, the model is given the segment's description (verb and object too when present) and the numbered
list of primitive names, and answers with a number (asked for a name, the 4B model invented names not on the list). Writes <file>.names.json next to each input: a list of names in the
order of the file's "actions". Feeding labels_gt.json gives the mapping's ceiling (how often the truth's own
description maps back to its own primitive).

Why it was tried: sentence embeddings (eval_labels.py's default) match by shared nouns, e.g. "the right hand
places the toothbrush into the cup" went to "rearrange", not "place_inside". Result on the 16 sweep 3 clips
(Qwen3-VL-4B as the mapper; 8B did not fit beside another session's jobs) [bench]: no better. Ceiling (truth fed
back in) 0.81 against 0.84 for embeddings; the labeller's names 0.23 asked for a name (it invented names off the
list), 0.10 asked for a number, against 0.35 by embedding. Not the default; eval_labels.py --llm_names uses it.
"""
import argparse, glob, json, os, re


def primitives(program):
    names = set()
    for f in glob.glob(os.path.join(program, "program_info", "*.json")):
        for v in json.load(open(f)).values():
            names |= {v["primitive"], v.get("primitive_lh"), v.get("primitive_rh")} - {None}
    return sorted(names)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--program", required=True); ap.add_argument("--files", nargs="+", required=True)
    ap.add_argument("--model", default="Qwen/Qwen3-VL-8B-Instruct")
    a = ap.parse_args()
    import torch
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    proc = AutoProcessor.from_pretrained(a.model)
    model = Qwen3VLForConditionalGeneration.from_pretrained(a.model, torch_dtype=torch.bfloat16, device_map="cuda", attn_implementation="sdpa")
    names = primitives(a.program); listing = "\n".join("%d. %s" % (i + 1, n.replace("_", " ")) for i, n in enumerate(names))
    for f in a.files:
        acts = json.load(open(f))["actions"]; out = []
        for s in acts:
            txt = s.get("desc", "")
            if s.get("verb") or s.get("object"):
                txt = "%s (verb: %s; object: %s)" % (txt, s.get("verb", ""), s.get("object", ""))
            q = ("An action by one hand is described as: \"%s\".\nWhich ONE of these numbered actions matches it best?\n%s\n"
                 "Answer with the number only." % (txt, listing))
            inp = proc.apply_chat_template([{"role": "user", "content": [{"type": "text", "text": q}]}], tokenize=True,
                                           add_generation_prompt=True, return_dict=True, return_tensors="pt").to(model.device)
            with torch.no_grad():
                g = model.generate(**inp, max_new_tokens=20, do_sample=False)
            ans = proc.batch_decode(g[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)[0]
            num = re.search(r"\d+", ans)
            k = int(num.group(0)) - 1 if num else -1
            out.append(names[k] if 0 <= k < len(names) else "")             # no valid number: counts as wrong
        json.dump(out, open(f + ".names.json", "w"))
        print("%s: %d segments mapped" % (f, len(out)), flush=True)


if __name__ == "__main__":
    main()
