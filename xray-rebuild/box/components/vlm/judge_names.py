"""Scorer helper for row L.2: does an estimated action describe the same action as the true one? Pairwise judge.
SCORING ONLY. Runs on the box (vlm environment).

    $XRAY_FS/envs/vlm/bin/python box/components/vlm/judge_names.py --pairs <est json>=<labels_gt.json> [...]
        [--model Qwen/Qwen3-VL-4B-Instruct]

For each true segment, the estimated segment of the same hand that overlaps it most is found, and a language model is
shown both descriptions (the true one is OakInk2's sentence and primitive name; the estimate's sentence, verb and
object) and asked whether they are the same action on the same kind of object, wording aside. Writes
<est json>.judge.json: [{"true": i, "est": j or null, "same": bool, "answer": str}] in the order of the truth's actions.
eval_labels.py --judge counts a truly labelled frame right when it lies in both the true segment and its matched
estimate and the judge said same.

With --seq the true action is compared with all of the hand's estimated steps that overlap it, in order ("first pick
up the donut, then place it" against "assemble"), and the answer goes to <est json>.judgeseq.json. This credits a
labeller that splits an action into finer correct steps, which the one-to-one judge counts wrong; report it beside
the strict number, never instead of it.

Why: mapping open text onto OakInk2's 69 names (eval_labels.py's embedding default, map_names.py) moved the same
output between 0.10 and 0.35. A pairwise yes or no needs no list. Bias to know: the judge is the same model family as
the labeller.
"""
import argparse, json


def overlap(a, b):
    return min(a["end"], b["end"]) - max(a["start"], b["start"]) + 1


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--pairs", nargs="+", required=True); ap.add_argument("--model", default="Qwen/Qwen3-VL-4B-Instruct")
    ap.add_argument("--seq", action="store_true", help="compare each true action with ALL the hand's estimated steps that overlap it, in order "
                    "(finer steps allowed); writes <est>.judgeseq.json")
    a = ap.parse_args()
    import torch
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    proc = AutoProcessor.from_pretrained(a.model)
    model = Qwen3VLForConditionalGeneration.from_pretrained(a.model, torch_dtype=torch.bfloat16, device_map="cuda", attn_implementation="sdpa")

    def ask(q):
        inp = proc.apply_chat_template([{"role": "user", "content": [{"type": "text", "text": q}]}], tokenize=True,
                                       add_generation_prompt=True, return_dict=True, return_tensors="pt").to(model.device)
        with torch.no_grad():
            g = model.generate(**inp, max_new_tokens=5, do_sample=False)
        return proc.batch_decode(g[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)[0].strip()

    for pair in a.pairs:
        est_path, gt_path = pair.split("=")
        E = json.load(open(est_path))["actions"]; G = json.load(open(gt_path))["actions"]; out = []
        for i, t in enumerate(G):
            cand = [(overlap(t, e), j) for j, e in enumerate(E) if e["hand"] == t["hand"] and overlap(t, e) > 0]
            if not cand:
                out.append(dict(true=i, est=None, same=False, answer="")); continue
            j = max(cand)[1]; e = E[j]
            tt = "%s (action: %s)" % (t.get("desc", ""), t["primitive"].replace("_", " "))
            if t["primitive"] == "hold":
                tt = "the hand holds or steadies an object while the other hand works"   # the dataset's sentence describes the other hand
            one = lambda e: "%s (verb: %s; object: %s)" % (e.get("desc", ""), e.get("verb", ""), e.get("object", ""))
            if a.seq:
                js = [jj for _, jj in sorted(cand, key=lambda c: E[c[1]]["start"])]
                et = " Then: ".join(one(E[jj]) for jj in js)
                q = ("What one hand does in a video, described two ways:\nA (one action): %s\nB (one or more steps, in order): %s\n"
                     "Do the steps of B together amount to the action A, on the same kind of object? B may split A into smaller "
                     "steps or add a small extra step; that is fine. Ignore differences in wording and object names that could "
                     "refer to the same thing (a mug and a cup are the same kind of object). Answer yes or no." % (tt, et))
            else:
                js = [j]; et = one(e)
                q = ("Two descriptions of what one hand does in a video:\nA: %s\nB: %s\n"
                     "Do A and B describe the same action on the same kind of object? Ignore differences in wording, detail and "
                     "object names that could refer to the same thing (a mug and a cup are the same kind of object). "
                     "Answer yes or no." % (tt, et))
            ans = ask(q)
            out.append(dict(true=i, est=j, ests=js, same=ans.lower().startswith("yes"), answer=ans))
        json.dump(out, open(est_path + (".judgeseq.json" if a.seq else ".judge.json"), "w"), indent=1)
        print("%s: %d of %d true segments judged same" % (est_path, sum(o["same"] for o in out), len(out)), flush=True)


if __name__ == "__main__":
    main()
