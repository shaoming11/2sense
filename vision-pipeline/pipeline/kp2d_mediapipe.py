"""2D hand keypoints for a video, from MediaPipe Hands. Runs on a Mac CPU.

    python kp2d_mediapipe.py --video video.mp4 --out kp2d.npz

This is the 2D evidence for stage 6's reprojection term. It comes from a model
that is independent of the 3D candidates, which is the point: fitting a candidate
to its own projection could not correct it.

Output (raw detections, not yet assigned to left/right):
  det_kp     (T, 2, 21, 2)  pixels, NaN where there is no detection. Joint order
                            is MediaPipe's, which is the clip format's order.
  det_score  (T, 2)         MediaPipe's hand score, 0 where empty
  det_label  (T, 2)         MediaPipe's own handedness guess: 0 "Left", 1 "Right",
                            -1 empty. It assumes a mirrored selfie image, so it is
                            stored but not trusted; stage 6 assigns by position.
  image_size (2,)           width, height

Each frame is run on its own (static_image_mode=True): tracking would smooth the
keypoints over time, and stage 6 should see the raw evidence.
"""
import argparse

import cv2
import mediapipe as mp
import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min_score", type=float, default=0.5)
    args = ap.parse_args()

    cap = cv2.VideoCapture(args.video)
    kp, score, label = [], [], []
    w = h = 0
    with mp.solutions.hands.Hands(static_image_mode=True, max_num_hands=2, model_complexity=1,
                                  min_detection_confidence=args.min_score) as hands:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            h, w = frame.shape[:2]
            res = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            k = np.full((2, 21, 2), np.nan)
            s = np.zeros(2)
            lab = np.full(2, -1)
            for i, lm in enumerate((res.multi_hand_landmarks or [])[:2]):
                k[i] = [[p.x * w, p.y * h] for p in lm.landmark]
                c = res.multi_handedness[i].classification[0]
                s[i] = c.score
                lab[i] = 0 if c.label == "Left" else 1
            kp.append(k)
            score.append(s)
            label.append(lab)
    kp, score, label = np.array(kp), np.array(score), np.array(label)
    np.savez_compressed(args.out, det_kp=kp, det_score=score, det_label=label, image_size=np.array([w, h]),
                        producer="mediapipe-hands %s, model_complexity 1, static images" % mp.__version__)
    n = (score > 0).sum(axis=1)
    print("%s: %d frames, %d with one hand, %d with two" % (args.video, len(kp), (n == 1).sum(), (n == 2).sum()))


if __name__ == "__main__":
    main()
