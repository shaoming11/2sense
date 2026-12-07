"""Stage 4.1, second half, and 0b.2: which objects are handled, and their masks through the clip.

    ~/xray/envs/sam2/bin/python box/components/sam2/discover_objects.py <sequence folders> [--max 8]

Reads <sequence>/hands23.npz (run_seq.py of the hands23 component). No ground truth is read.
Loop: take the highest-scoring object detection not yet explained (hand in "object_contact"), give
its mask to SAM 2 as the one prompt for a new object, and carry it forwards and backwards through
the clip. Every detection whose mask is at least half inside that track on its frame is explained.
An object is kept when it explains at least --min_support detections and its mask is not larger than
--max_area of the image on its median frame (added after the first full pass: the mat and a hand-arm blob
came back as objects and their masks hid 47% of the image from SLAM). Stop at --max objects, or when
the best remaining detection starts an object that explains too few.
With --keep_big, tracks rejected only for their size are written to <sequence>/obj_masks_big.npz for the rigid/deformable
classification (pipeline/classify_objects.py, Proposed).
Writes <sequence>/obj_masks_found.npz: masks (N, T, H, W), prompt_frame (N,), support (N,),
unexplained (count of detections left over), producer.
"""
import argparse, os
import numpy as np, torch
from sam2.sam2_video_predictor import SAM2VideoPredictor

ap = argparse.ArgumentParser(); ap.add_argument("seqs", nargs="+"); ap.add_argument("--max", type=int, default=8)
ap.add_argument("--min_support", type=int, default=8); ap.add_argument("--max_area", type=float, default=0.08, help="a track whose mask covers more than this share of the image on its median frame is a surface (table, mat), not an object"); ap.add_argument("--model", default="facebook/sam2.1-hiera-large")
ap.add_argument("--keep_big", action="store_true", help="write the tracks rejected as larger than --max_area to obj_masks_big.npz (7 Dec: classify_objects.py, not the size rule, decides what is not meshed)")
a = ap.parse_args()
pred = SAM2VideoPredictor.from_pretrained(a.model)
for d in a.seqs:
    d = d.rstrip("/"); z = np.load(d + "/hands23.npz"); h = {k: z[k] for k in z.files}; T = int(h["n_frames"])      # read once: an npz re-reads an array on every access
    ok = np.isfinite(h["obj_score"]) & (h["contact"] == "object_contact") & (h["obj_mask"].sum((1, 2)) >= 300)
    idx = np.where(ok)[0]; left = set(idx.tolist()); H, W = h["obj_mask"].shape[1:]
    tracks, pf, sup = [], [], []; tries = 0; big, bpf, bsup = [], [], []
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
        st = pred.init_state(video_path=d + "/video/extracted_images", offload_video_to_cpu=True, offload_state_to_cpu=True)
        while left and len(tracks) < a.max and tries < 3 * a.max:
            tries += 1
            k = max(left, key=lambda i: h["obj_score"][i]); f = int(h["frame"][k])
            pred.reset_state(st); pred.add_new_mask(st, f, 0, h["obj_mask"][k]); m = np.zeros((T, H, W), bool)
            for rev in (False, True):
                for t, ids, logits in pred.propagate_in_video(st, start_frame_idx=f, reverse=rev):
                    if t < T:
                        m[t] = (logits[0, 0] > 0).cpu().numpy()
            got = [i for i in left if (h["obj_mask"][i] & m[int(h["frame"][i])]).sum() >= 0.5 * h["obj_mask"][i].sum()]
            left -= set(got) | {k}
            if len(got) >= a.min_support and np.median(m.sum((1, 2))[m.sum((1, 2)) > 0]) <= a.max_area * H * W:
                if tracks and max((m & o).sum() / max((m | o).sum(), 1) for o in tracks) > 0.5:     # the same thing found twice
                    continue
                tracks.append(m); pf.append(f); sup.append(len(got))
            elif a.keep_big and len(got) >= a.min_support:                   # large handled things (a towel, a bag): kept apart for the
                if not big or max((m & o).sum() / max((m | o).sum(), 1) for o in big) <= 0.5:   # rigid/deformable classification
                    big.append(m); bpf.append(f); bsup.append(len(got))
        pred.reset_state(st)
    if a.keep_big:
        np.savez_compressed(d + "/obj_masks_big.npz", masks=np.array(big, bool).reshape(-1, T, H, W), prompt_frame=np.array(bpf), support=np.array(bsup),
                            producer="tracks larger than --max_area, kept for pipeline/classify_objects.py")
    np.savez_compressed(d + "/obj_masks_found.npz", masks=np.array(tracks).reshape(-1, T, H, W), prompt_frame=np.array(pf), support=np.array(sup), unexplained=len(left),
                        producer="Hands23 first-object masks as prompts, SAM 2.1 hiera-large video predictor both ways")
    print("%s: %d contact detections, %d objects found, support %s, prompt frames %s, %d left over" % (os.path.basename(d), len(idx), len(tracks), sup, pf, len(left)), flush=True)
