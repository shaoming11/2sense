# Markov Robotics "X-Ray": what the post actually shows

Read 2026-11-29 in Chrome, signed in.

- Post: https://x.com/markovrobotics/status/2126389768267419793
- Posted 1:56 PM, Nov 27 2026. At the time I read it: 268.1K views, 55 replies, about 1.4K likes.

Files:
- The six thread videos are in `video/` (1920×1080, about 30 fps, 150 s in total). They are gitignored because they're Markov's footage.
- Contact sheets (one frame every 2 s, read left to right, top to bottom) and a few full-size frames are in `frames/`.

## The thread, verbatim (8 posts)

1. "Hello X-Ray! Turn any egocentric video from any monocular camera into 3D pose that never fails. It tracks under full occlusion, has no jitter, rivals stereo depth estimation, mm accurate, and works in the worst of conditions. It's really good, have a look:" (video 1, 24 s)
2. "Contact-rich sequences are valuable for training but contain large amounts of occlusion. X-Ray uses the dynamics of the environment to continue tracking. It's called X-Ray for a reason." (video 2, 40 s)
3. "X-Ray can handle thick gloves, tool use, and dim, blurry, and steamy scenes. We're really proud of how robust it is." (video 3, 40 s)
4. "In extreme cases like quick movement and overlapping hands, the tracking is still completely jitterless. We use this pipeline internally to ensure every second of our data is a second we can train on." (video 4, 20 s)
5. "What's amazing about this is that it works entirely off a single monocular camera stream. You can literally run it on videos you recorded on your phone. And what you get is 3D data that you would otherwise need a studio and thousands of dollars worth of equipment for." (video 5, 6 s)
6. "If you compare X-Ray to other models on out-of-distribution video, the gap is obvious. Out of the box, we have a discard rate under 1% on production data." (video 6, 19 s)
7. "We want to teach robots how to do what humans do. We tried the best models, and nothing worked reliably on real-world video, so we built our own. Full-body mesh, tactile, force estimation, and text annotations are coming soon, all under one API."
8. "X-Ray is now available to select partners and researchers. Reply with your hardest video and we'll send it back annotated. DM us for early access."

## What each video shows

| # | Scenes | What it demonstrates |
|---|---|---|
| 1 | Pizza dough in a kitchen → 3D world view with dozens of grey human figures, each holding its video clip as a floating panel → yo-yo, lineworker in thick gloves on a pole, dough, reaching into a cluttered shelf → collage, "Frontier 3D Pose Estimation", "Now available to select partners" | Hand overlay plus a **full-body replay in a shared 3D scene** (frames/v1_t7.jpg) |
| 2 | Laundry: jeans cover the whole left hand; hands inside a plastic bag; shop counter; tape; bedroom, hands under a pillow and cloth | **Occlusion by cloth and bags**. The skeleton is drawn *through* the jeans (frames/v2_t5.jpg) |
| 3 | Dim, orange-lit bar console; lineworker in rubber gloves on a utility pole; gloved hands with ladles over steaming pots; yo-yo string trick | Low light, thick gloves, tool use, steam, string interaction |
| 4 | Juggling three balls on grass, strong sun and shadow; gloved hands in snow, yo-yo | Fast motion, hard contrast, black gloves on white snow |
| 5 | Cooking at a griddle → same clip as 3D: camera frame as a panel, then a grey full-body figure standing at the griddle | Phone/headcam video turned into a body replay |
| 6 | 2×2 grid: **X-Ray vs "Perceptron 1.0" vs "NVIDIA EgoHand" vs WiLoR**, with a circle marking the hard spot. Scenes: juggling, gloved hand in steam, lineworker gloves, dim console | Their only comparison. Green border = they judge it correct, red = wrong. X-Ray is always green (frames/sheet_v6_1.jpg, v6_t1.jpg) |

**Output format** as far as I can tell from the overlays:
- per hand: 21 keypoints, left in blue and right in orange
- a forearm line from wrist to elbow
- in the 3D views, a full grey human body (SMPL-like) placed in a world frame with the camera's image plane

**Camera:** every clip is a wide-angle or fisheye head camera (GoPro-style), not a phone held at arm's length, despite the "any monocular camera" claim.

## What is not shown

- **No numbers.** Nothing on mm error, MPJPE, a dataset, ground truth, or a jitter measurement. "mm accurate" and "rivals stereo" have no evidence in the thread at all.
- **No stereo or depth comparison.** No stereo rig or depth camera appears anywhere.
- **2D only.** Every check you can make is 2D: the skeleton lands on the pixels. Depth, which is where monocular methods fail, can't be judged from these overlays.
- **The comparison is self-scored.**
  - Four hand-picked scenes, judged by Markov, no ground truth.
  - In the first juggling frame, Perceptron 1.0 and WiLoR look about as good as X-Ray (frames/v6_t1.jpg).
  - I haven't looked up "Perceptron 1.0" or "NVIDIA EgoHand".
- **The occlusion is mostly partial or brief.**
  - Jeans, bag, pillow: the hand is covered for a moment and often part of it pokes out.
  - I saw no long stretch with the hand fully out of the camera's view.
  - "Uses the dynamics of the environment" is the only hint at how it works.
- **Mixed signals on the body.** Post 7 says "full-body mesh … coming soon", but videos 1 and 5 already show full-body figures. Either the body is a demo render or it isn't in the product yet.
- **"Discard rate under 1%"** is their own metric on their own data. It means fewer than 1% of frames get thrown out. It's a throughput number, not an accuracy number.

## Replies worth noting

- Public replies asked the questions that matter. In the replies I loaded, Markov didn't answer any of them:
  - what "mm accuracy" is measured against
  - how it does with hands out of frame
  - fast movement
  - shiny held objects
  - gloves
  - whether it's "just a normal headcam"
- A user who seems to be from the field (@pablovelagomez1): "Still not perfect, but the occlusion stuff is really incredible."

## What this means for the blog

- Their claims and their demo scenes make a ready-made **"worst conditions" checklist**:
  - cloth or bag occlusion
  - thick and black gloves
  - steam
  - dim light
  - hard sun and shadow
  - snow glare
  - fast throws (juggling)
  - string and yo-yo
  - overlapping hands
  - tool use
- That list is better than anything in the academic benchmarks. Use it as the qualitative half of the test suite, and HOT3D / ARCTIC as the quantitative half.
- "Discard rate" is worth reporting too: the share of frames where your pipeline outputs nothing or flags low confidence. It's the operational version of recall.
- Your project can do what the thread doesn't: **put numbers on every claim.** That's the hook.
