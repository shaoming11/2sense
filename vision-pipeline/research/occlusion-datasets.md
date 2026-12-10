# Datasets with a fully hidden, in-view hand and 3D ground truth

Date: 2026-12-01. Research by web lookup of papers, project pages, GitHub and Hugging Face pages.

Tags: [src] checked at the URL given. [est] my inference. [not found] I looked and did not find it.

## Bottom line

- No dataset I checked reports how many frames have a hand that is fully hidden but still in view. [not found] in every paper and README below.
- No dataset ships a per-frame "hand fully occluded by scene" label. HOT3D has a hand-visibility mask, but it is computed from the pose and probably tests the camera frustum, not occlusion (see HOT3D).
- Ground truth that survives full occlusion exists in two families:
  - Marker mocap: HOT3D, ARCTIC, OakInk2, TACO (object only; hands are multi-view markerless).
  - Multi-view triangulation from other cameras: Ego-Exo4D, AssemblyHands, H2O, HO-Cap, GigaHands, DexYCB.
- Datasets whose hand GT comes from the ego view alone (EgoDex, HOI4D) cannot be trusted when the hand is hidden.
- To get a full-occlusion test set we will probably have to build it: take mocap datasets with an ego camera and compute occlusion by rendering (hand mesh vs object meshes) or by pasting synthetic occluders. [est]

## How "full occlusion in view" can arise in these tasks [est]

- Hand inside a container: drawer, box, bag, microwave, cabinet.
- Hand behind a large object held by the other hand.
- Hand under cloth or paper.
- Hand behind the body or arm (ego view only).
- Tabletop grasping with the hand on top of objects rarely gives zero visible hand pixels.

## Per-dataset notes

### HOT3D (Meta)
1. Cameras: egocentric only. Project Aria glasses and Quest 3 headset, multi-view (several cameras per headset). [src https://arxiv.org/abs/2411.19167, https://www.projectaria.com/datasets/hot3d/]
2. GT: optical mocap. About 3 mm markers, about 19 per hand and about 10 per object, tracked by OptiTrack IR cameras. UmeTrack hand model fit to markers. [src https://arxiv.org/html/2411.19167]. So GT is independent of the ego camera and can exist when the hand is hidden from the headset. [est] Some frames lack annotation: 1.16M of 1.5M frames are fully annotated and passed visual inspection. [src same page]
3. Visibility: `mask_hand_visible.csv` is "True if at least one hand is visible in the camera frame", computed from the pose, pose accuracy not evaluated. [src https://github.com/facebookresearch/hot3d README]. It is "at least one hand", per frame, not per hand and not per pixel. [est] It is probably a frustum test, not an occlusion test; not confirmed. Object meshes ship with the Assets download, so occlusion by objects could be rendered. [src same README]. Static scene geometry does not seem to be included beyond a SLAM point cloud. [src https://www.projectaria.com/datasets/hot3d/]
4. Full-occlusion evidence: none quantified. Clip selection required "at least one hand and one object are visible", which if anything removes fully hidden segments. [src arxiv html]. Scenarios are inspection (pick up, look, put down), kitchen, office and living room, up to 6 objects, 33 small rigid objects. [src same]. These make a hidden hand mostly an out-of-view case, not a hidden-in-view case. [est]
5. Access, HOT3D-Clips (checked by hand, 1 Dec 2026): the clips are on Hugging Face at `bop-benchmark/hot3d` and the repo is **not gated** (`gated: false` from the HF API) [src https://huggingface.co/api/datasets/bop-benchmark/hot3d]. The repo ships `hot3d_dataset_license_agreement.pdf`, so the licence still applies; read it before use [src same, file list]. 3,832 clips of 150 frames (5 s): 2,804 training clips with all GT (hands, objects, `T_world_from_camera`), 1,028 test clips with hand and object GT withheld [src https://github.com/facebookresearch/hot3d/blob/main/hot3d/clips/README.md]. Clips were chosen so every frame is annotated and passed inspection [src same]. Five-second clips cap the gap-length bins at under 5 s [est].
6. Access, full dataset: sign up with email, accept the HOT3D license agreement, download links last 14 days, MANO/SMPL-X licences also needed for hand annotations. Test split (P0004, P0005, P0006, P0008, P0016, P0020) has no public GT. [src README and project page]. Size [not found] on the pages read. Scale: over 833 min, 3.7M+ images, 19 subjects, 425 recordings, 3,832 curated 150-frame clips. [src arxiv]. Licence text not read [not found]. Also an official BOP Challenge 2024 dataset. [src project page]

### ARCTIC
1. Cameras: 8 static third-person plus 1 moving egocentric camera, 30 fps, 2K. [src https://arxiv.org/html/2204.13662]
2. GT: Vicon mocap, 54 Vantage-16 cameras, 1.5 mm markers on hands and objects, fit with MoSh++ to SMPL-X/MANO. The ego camera also carries markers. [src same]. GT is independent of view, so it exists when the hand is hidden from the ego camera. [est]
3. Visibility: no visibility or occlusion masks found in the data README. [src https://github.com/zc-alexfan/arctic/blob/master/docs/data/README.md]. The visualizer can render segmentation and depth. [src same]. Object meshes are available, so occlusion by objects could be rendered. [est]
4. Evidence: the paper says hand self-, hand-hand and hand-object occlusion are the main problems and that the 54-camera rig is meant to reduce them. No statistics. [src arxiv html]. Objects are 11 articulated objects (notebook/laptop, box, espresso machine, waffle iron, phone, capsule machine, mixer, ketchup bottle, scissors, microwave). [src same]. Bimanual use of a box or laptop could hide one hand behind the other arm or object from the ego camera. [est, qualitative only]
5. Access: register on ARCTIC, SMPL-X and MANO sites, then run download scripts. [src README]. Size: images 649 GB at full 2K, cropped images 116 GB, raw_seqs 215 MB, splits 18 GB. [src README]. Licence text [not found]; the website is CC BY-SA 4.0 but that does not cover the data. [src https://arctic.is.tue.mpg.de/]. 2.1M frames, 339 sequences, 10 subjects. [src arxiv]

### DexYCB
1. Cameras: 8 RGB-D cameras around a tabletop. No egocentric camera. [src https://arxiv.org/html/2104.04631]
2. GT: MTurk annotators mark 21 keypoints in every view (marked invisible when occluded), then 3D by minimizing depth, multi-view reprojection and regularization with MANO. [src same]. Hand GT exists wherever other views see the hand. [est]
3. Visibility: per-keypoint invisible flags were used in annotation. The toolkit has a segmentation map (hand = 255) and no explicit visibility field. [src https://github.com/NVlabs/dex-ycb-toolkit]. So hand pixel count per view can be computed from `seg`. [est]
4. Evidence: the DexYCB paper itself has no occlusion bins. Later papers do: HaWoR's DexYCB table reports error on 50-75% and 75-100% occluded frames (see `defining-metrics.md`, tagged [src] from [hawor]). The subagent search missed this. Corrected by hand, 1 Dec 2026. Heavy occlusion by the grasped object is common, but the hand is on top of a tabletop object in 8 views, so zero visible pixels in all views is very unlikely. [est] Per-view full occlusion in some of the 8 views is plausible. [est]
5. Access: download from https://dex-ycb.github.io. Toolkit is GPL-3.0; the dataset is CC BY-NC 4.0 [src: dex-ycb.github.io, read 1 Dec 2026]. Open download from Google Drive, no account [bench: downloaded 1 Dec 2026]. Size: 582K RGB-D frames, 1,000 sequences, 10 subjects, 20 objects, 8 views. [src https://research.nvidia.com/publication/2021-06_dexycb-benchmark-capturing-hand-grasping-objects]. Storage: 119 GB as one archive, or ten 12 GB per-subject archives plus `models` (1.4 GB), `bop` (1.2 GB) and `calibration` [src: same page]. The eight test subjects of split s0, unpacked without depth images, take 45 GB [bench]. How the HaWoR authors' fork of the toolkit computes the occlusion bins: the share of the 21 joints that project inside the grasped object's 2D convex hull and lie behind its nearest vertex [src: `hpe_eval.py` in github.com/ThunderVVV/dex-ycb-toolkit, commit ad97815].
- Verdict note: its exo views can serve as a pseudo-"ego" view (pick one camera), but the scene is tabletop only. Use as a sanity check, not as the main test.

### Ego-Exo4D (hand pose benchmark)
1. Cameras: one Aria egocentric plus several exocentric cameras per take; 1,286 hours, 5,035 takes, 740 participants, 123 scenes. [src https://arxiv.org/html/2311.18259v4, https://ego-exo4d-data.org/]
2. GT: automatic (2D keypoints in ego and exo, RANSAC triangulation) plus manual multi-view annotation in an annotation UI. [src https://arxiv.org/html/2311.18259v4, ego-pose section]. For each manually annotated joint the number of views seeing it is recorded; experiments use only joints seen in at least 3 cameras. [src same]. The benchmark task is defined for hands "(at least) partially visible in the ego view", so the official benchmark does not score fully hidden hands. [src same]. A 2025 paper notes the combined annotations cover hands that are not visible from the ego camera. [src search result, https://arxiv.org/pdf/2504.08654, not read in full]. So the raw annotations may contain GT for out-of-view or hidden hands. [est]
3. Visibility: view-count per joint (an exo-view count, not an ego-occlusion label). Ego-view occlusion would need to be inferred from the 2D annotations. [est]
4. Evidence: no occlusion statistic found. [not found]. Scenes include cooking, bike repair, health, music, sports, so hands inside a pot or bag or under a cloth are plausible. [est, qualitative]. Annotation counts as I read them: about 68K manual 3D and 340K manual 2D hand annotations, 4.3M automatic 3D and 21M automatic 2D. [src search-result snippet quoting a challenge paper; the two figures were reported in the reverse order by two sources, treat as unconfirmed]
5. Access: sign the Ego-Exo4D licence at lab22.ai, about 2 days to approve, then CLI downloader. [src https://ego-exo4d-data.org/]. Total size [not found]. Hand-pose test GT is not public; people have built their own test sets from validation takes. [src search result, not read in full]. Licence terms not read. [not found]

### OakInk2
1. Cameras: 3 allocentric RGB plus 1 egocentric RGB, 30 fps, plus 12 OptiTrack Prime 13W cameras for mocap. [src https://huggingface.co/papers/2403.19417]
2. GT: optical mocap with reflective markers on upper body, hands and objects. For extreme occlusion annotators recover marker positions by triangulating 2D points across the camera views. [src same]. Hidden-from-ego GT should exist. [est]
3. Visibility: no mask or occlusion annotations mentioned in the repo. [src https://github.com/oakink/OakInk2]. Object part models are provided, so rendering is possible. [est]
4. Evidence: the paper says markers can go undetected under severe occlusion. [src same]. Four scenarios: kitchen table, study room table, demo chem lab, bathroom table. Primitives include "pull out drawer", "push in drawer", "place inside", "take outside". [src same]. Long bimanual tasks, 627 sequences, 4.01M frames, 75 objects. [src same]. No stats. Qualitative only; drawer and container primitives make a hidden hand plausible. [est]
5. Access: open on Hugging Face, `kelvin34501/OakInk-v2`, CC-BY-SA-4.0, 2.13 TB, no gate shown. [src https://huggingface.co/datasets/kelvin34501/OakInk-v2]. The project page says it is "currently in preview". [src https://oakink.net/v2/]

### HOI4D
1. Cameras: one head-mounted rig (Kinect v2 plus RealSense D455), egocentric RGB-D only. [src https://arxiv.org/html/2203.01577]
2. GT: 2D labels for 11 keypoints on 20% of frames, including guessed positions for occluded keypoints, then MANO fit with contact and temporal terms, interpolation, manual fixes. [src same]. Single-view, so hidden-hand GT is a guess. [est] Marker capture was rejected on purpose. [src same]
3. Visibility: frame-wise panoptic and motion segmentation are provided. [src https://hoi4d.github.io/]. Hand masks could give hand pixel counts. [est]
4. Evidence: the paper says egocentric occlusion is serious. Tasks include putting items in a drawer and opening a door; categories include storage furniture, safe, bucket, garbage can. [src same]. Qualitative only. Hand inside a drawer or bucket is a plausible full occlusion, but GT there is not trustworthy. [est]
5. Access: OneDrive and Baidu links, CC BY-NC 4.0. [src https://hoi4d.github.io/]. 2.4M RGB-D frames, 4,000+ sequences, 610 rooms. [src same]

### H2O
1. Cameras: 4 static plus 1 helmet-mounted ego, Azure Kinect, 1280x720, 30 fps. [src https://arxiv.org/html/2104.11181]
2. GT: MANO fit per frame to multi-view depth, guided by OpenPose 2D, triangulated 3D joints and silhouettes; failed frames removed, then Kalman smoothing and interpolation. About 1 cm error against manual labels. [src same]. Hidden-from-ego GT exists in principle through the 4 static views. [est] Interpolated frames are not independent measurements. [est]
3. Visibility: not found. Object poses from DenseFusion and ICP. [src same]
4. Evidence: the paper names self-occlusion and says two hands cause more mutual occlusion. No numbers. Eight small objects, 36 action classes, tabletop-like. [src same]. Full occlusion unlikely. [est]
5. Access: username and password from https://h2odataset.ethz.ch; script has "ego" and "pose" modes. [src https://github.com/taeinkwon/h2odataset via search result]. Licence [not found]. 571,645 frames, 4 participants. [src arxiv]

### TACO
1. Cameras: 12 allocentric FLIR cameras plus one helmet-mounted RealSense L515 ego camera. [src arxiv 2401.08399 page]
2. GT: NOKOV optical mocap tracks 4 markers per object and on the ego camera. Hand pose is markerless: multi-view 2D keypoints fused to 3D, with RANSAC to drop bad 2D keypoints under severe occlusion. [src same]. 12 views make hidden-from-ego GT likely. [est]
3. Visibility: not found. Object meshes are provided. [src https://taco2024.github.io/]
4. Evidence: no dedicated occlusion evaluation. [src same]. Tool-action-object tasks (15 actions, 196 object instances, 20 categories) are tabletop-like. [src same]. Full in-view occlusion unlikely but uncounted. [est]
5. Access: OneDrive pre-release, Dropbox V1 and GitHub code. Site CC BY-SA 4.0; data licence [not found]. 2.5K sequences, 5.2M frames, 14 participants. [src same]

### HO-Cap
1. Cameras: 8 RealSense D455 plus 1 Azure Kinect on a rig above a table, plus a HoloLens first-person view. [src https://arxiv.org/html/2406.06843]
2. GT: multi-view MediaPipe 2D, triangulated, MANO fit; objects by BundleSDF and FoundationPose with multi-view fusion. No mocap. [src same]. Hidden-from-HoloLens GT is from the 8 table cameras. [est] The paper says the two lowest camera angles have "significant occlusions" and were left out of evaluation. [src same]
3. Visibility: not found. SAM2 masks were used during annotation but their release is unclear. [src https://irvlutd.github.io/HOCap/]
4. Evidence: qualitative only. Tasks: pick-and-place, handover, affordance-driven use, 64 videos. [src arxiv]
5. Access: Box downloads, CC BY 4.0. About 100 GB for 9 subjects (my sum of listed zip sizes). [src https://irvlutd.github.io/HOCap/]. 656K frames. [src arxiv]

### AssemblyHands
1. Cameras: 8 static exo RGB plus an ego headset with 4 monochrome cameras (Assembly101 rig). [src https://arxiv.org/html/2304.12301]
2. GT: 2D joint labels in multiple views, triangulated (62 sequences, about 22K frames at 1 Hz), then a multi-view network (MVExoNet) auto-labels the rest; 4.20 mm error against manual labels. [src same]. Hidden-from-ego GT exists via exo views. [est] Auto-labels are model outputs, not measurements. [est]
3. Visibility: not found.
4. Evidence: the paper says in-hand objects can block the wearer's view and egocentric-only tracking fails under heavy occlusion. [src same]. Toy assembly, 34 subjects, 3.0M images total, about 490K ego. [src same]. Qualitative only.
5. Access: toolkit github facebookresearch/assemblyhands-toolkit (third-party mirror seen only); CC BY-NC 4.0. [src search results, HANDS2023 challenge page]. Size [not found].

### EgoDex (Apple)
1. Cameras: Apple Vision Pro, one ego view, 1080p 30 fps. [src https://arxiv.org/html/2505.11709]
2. GT: ARKit hand tracking from the headset itself. Joint confidence 0 to 1; "zero means the joint is fully occluded or not detected." [src https://github.com/apple/ml-egodex]. The paper says annotations can be imperfect under heavy occlusion (towel folding) or fast motion since poses are model predictions. [src arxiv html]. So when the hand is hidden, the label is a prediction or missing. Not usable as truth for full occlusion. [est]
3. Visibility: per-joint confidence per frame, which is a model-based occlusion proxy. [src same]. The `confidences` group is optional. [src github]
4. Evidence: 194 tabletop tasks; zero-confidence frames would show how often the tracker lost the hand, but no statistic is published. [not found] 
5. Access: direct CDN download, CC-by-NC-ND, test 16 GB, train 5 x 300 GB, extra 200 GB; 829 h, 338K episodes. [src https://github.com/apple/ml-egodex]. CC-by-NC-ND may block making derived training data. [est]

### GigaHands
1. Cameras: 51 RGB cameras around a cube, 1280x720, 30 fps. No egocentric views. [src https://arxiv.org/html/2412.04244]
2. GT: markerless: YOLOv8 boxes, HaMeR 2D keypoints, multi-view triangulation, filtering, MANO fit. [src same]. Dense views give GT for hands hidden from any single view. [est]
3. Visibility: not found. No explicit occlusion analysis. [src same]
4. Evidence: none. 34 h, 56 subjects, 417 objects, 14k clips, 183M frames. [src same]
5. Access: not checked. [not found]. Licence [not found].
- A virtual ego camera cannot be made from it without rendering. [est]

### HOGraspNet
1. Cameras: 4 views, RGB-D. Egocentric not stated. [src https://hograspnet2024.github.io, ECCV paper table via search]
2. GT: MANO + HALO fit to multi-view RGBD; mocap for objects only. [src same]
3. Visibility: not found.
4. Evidence: none. Grasp taxonomy over 22 YCB and 8 compound objects, 99 participants, 1.5M RGBD frames. [src same]. Grasping only. Full occlusion unlikely. [est]
5. Access: Google Form. Website CC BY-SA 4.0; data licence [not found]. [src same]

### GRAB
- Has no camera video that I could confirm. The page says "full 3D shape and pose sequences" of 10 subjects with 51 objects, fit to mocap markers; "Rendered Videos" are for preview. [src https://grab.is.tue.mpg.de/]. No ego camera. We could render our own video. [est]
- Access: register and accept licence, research use. Size [not found].
- Use: motion-prior training only (whole-body, hand-object, mocap).

### Others looked at
- Nymeria (Meta): Aria egocentric plus Xsens inertial full-body suit and wristbands; 300 h, 1,200 sequences, CC BY-NC 4.0. No finger GT found. [src https://www.projectaria.com/datasets/nymeria/ via search]. Useful for wrist and body world-frame trajectories with camera pose, not finger pose. [est]
- Aria Digital Twin (ADT): egocentric, 200 sequences, human GT described as body skeleton and gaze; I did not confirm hand joints. [src https://arxiv.org/html/2306.06362v2 via search]
- EgoDexter: 4 sequences, fingertips annotated on 1485 of 3190 frames, built for occlusion but tiny. [src https://handtracker.mpi-inf.mpg.de/projects/OccludedHands/EgoDexter.htm via search]
- DeltaDorsal (arXiv 2601.15516) reports from its own analysis that a finger is fully occluded in nearly a fifth of scenarios in egocentric hand datasets. That is a per-finger figure, not a whole-hand figure. [src search snippet; paper not read]

## Ranked table

| Dataset | Ego video | GT under full occlusion | Evidence of full in-view occlusion | Access | Verdict for our use |
|---|---|---|---|---|---|
| OakInk2 | Yes (1 ego + 3 exo) | Yes (mocap + triangulation fallback) | Qualitative (drawer, "place inside" primitives) | Open HF, CC-BY-SA-4.0, 2.13 TB | Best first target. Render occlusion with object meshes, mine drawer/container clips. |
| ARCTIC | Yes (1 ego + 8 exo) | Yes (Vicon mocap) | Qualitative (bimanual box/laptop/microwave) | Registration, 649 GB images, licence text not found | Strong. Mocap, ego camera pose, meshes. Compute occlusion by rendering. |
| HOT3D | Yes (Aria, Quest) | Yes (mocap) | None quantified; clips filtered to have a visible hand | Clips: open on HF (licence PDF applies); full set: email sign-up + licence. Test GT hidden | Best for world-frame trajectories and out-of-view hands; weak for in-view full occlusion. |
| TACO | Yes (1 ego + 12 exo) | Likely (12-view fusion + object mocap) | None | Open links, data licence not found | Good second-tier; check by rendering. |
| Ego-Exo4D hand pose | Yes (Aria + exo) | Likely (exo triangulation); benchmark excludes unseen hands | Qualitative (cooking, repair scenes) | Licence at lab22.ai, test GT withheld | Best "in the wild" scenes; GT quality varies; need to mine joints with ego-invisible flags. |
| AssemblyHands | Yes (ego mono headset) | Likely (exo triangulation, then auto-labels) | Qualitative | CC BY-NC, size not found | Useful for occlusion by in-hand objects; GT partly model output. |
| H2O | Yes (1 ego + 4 exo) | Likely (multi-view fit, interpolated gaps) | None | Credentials from ETH page | Low priority. |
| HO-Cap | HoloLens view | Likely (8 views) | None | Box, CC BY 4.0, about 100 GB | Low priority; easy to get. |
| DexYCB | No | Per-view yes | Binned 50-75% and 75-100% in later papers (HaWoR), not whole-hand 100% | Open; licence not found | Sanity check only. |
| HOI4D | Yes (ego only) | No (single-view guesses) | Qualitative (drawer, safe, bucket) | CC BY-NC 4.0 | Good scenes, wrong GT. Use for qualitative tests only. |
| EgoDex | Yes | No (self-tracking, confidence 0 when lost) | None quantified | CC-by-NC-ND, 2 TB | Not for GT. Possible for confidence-0 mining and training with caution. |
| GigaHands | No | Yes (51 views) | None | Not checked | Motion-prior training only. |
| HOGraspNet | Not stated | Likely | None | Google Form | Skip. |
| GRAB | No video | Yes (mocap) | None | Registration | Motion prior only. |

## Best substitutes if HOT3D is not available

- Egocentric world-frame hand trajectories with camera pose: ARCTIC (ego camera trajectory is in raw_seqs, mocap) [src README], OakInk2, TACO (ego camera tracked by markers) [src arxiv]. Ego-Exo4D also gives ego camera pose and hand annotations in the Aria frame. [est from Aria device]
- Out-of-view hands: Ego-Exo4D, since its annotations reportedly cover hands not visible from the ego camera. [src arxiv 2504.08654 snippet, not read in full]. ARCTIC, OakInk2 and TACO have GT for all frames, so out-of-view can be computed by projecting hand joints into the ego frustum. [est]
- Hand-object mocap for training a motion prior: ARCTIC, OakInk2, GRAB, GigaHands (markerless but dense), TACO. OakInk2 has the longest bimanual task sequences. [src https://huggingface.co/papers/2403.19417]
- Wrist and body only: Nymeria. [src above]

## Suggested next step [est]

1. Download OakInk2 and ARCTIC test sequences.
2. For each frame, render the hand mesh and the object meshes from the ego camera. Count hand pixels left unoccluded. Bin 0%, 1-25%, 25-75%, 75-99%, 100%.
3. Report how many frames land in the 100% bin. That is the number nobody has published.
4. If the count is too small, add synthetic occluders (cloth or box meshes) on top of ARCTIC or HOT3D. Say clearly that this is synthetic.
