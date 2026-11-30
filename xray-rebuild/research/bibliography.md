# Bibliography

Keys match the `[key]` cites in the notes. Each entry says how far it was read:
- **read**: I read the page or code.
- **summary**: I saw it only through a search or fetch summary.
- **cited only**: named in another paper, not opened.

Add new sources at the bottom of their section.

## The prompt

- **[markov-xray]** Markov Robotics, "X-Ray" announcement thread on X, 2026-11-27.
  - Link: https://x.com/markovrobotics/status/2126389768267419793
  - Status: read in Chrome on 2026-11-29. All 8 posts, 6 videos downloaded.
  - Notes, verbatim thread and frames: [markov-xray/README.md](markov-xray/README.md).
  - Video posts: …770461049170, …772138799566, …774814687538, …776538587268, …778287562933. Text-only posts: …779738857847, …781211066514.
  - Secondhand coverage: AGI Hunt, https://agihunt.info/en/p/1a21eca029f622ab56baead664f
- **[perceptron]** "Perceptron 1.0" and **[nvidia-egohand]** "NVIDIA EgoHand": baselines named in Markov's comparison video.
  - Status: not looked up yet.

## Hand methods

- **[hawor]** Zhang et al., *HaWoR: World-Space Hand Motion Reconstruction from Egocentric Videos*, CVPR 2025.
  - Links: https://arxiv.org/abs/2501.02973 · https://hawor-project.github.io
  - Status: read, Tables 1–4.
  - Used for: W-MPJPE and WA-MPJPE definitions (100-frame segments), RTE, Accel, HOT3D world-space numbers, DexYCB occlusion bins, infiller ablation.
- **[ace-ego-hand]** *ACE-Ego-Hand: Repurposing Video Diffusion Models for Occlusion-Robust Egocentric 3D Hand Motion Recovery*, arXiv 2608.20308.
  - Links: https://arxiv.org/abs/2608.20308 · https://github.com/ggxxii/ACE-Ego-Hand
  - Status: read, main text and Tables 1–3; appendix summary only.
  - Used for: OOS gate definition, MPJPE-p, CT-p, jitter (mm/frame²), Table 1 on ARCTIC, HOT3D and HOI4D.
- **[hamer]** HaMeR.
  - Link: Ego-Exo4D challenge report https://cs.utexas.edu/~pavlakos/hamer/resources/egoexo4d_challenge.pdf
  - Status: summary. Main paper not opened; add its link.
- **[wilor]** WiLoR.
  - Status: cited only, through [hawor] and [ace-ego-hand]. Add its link.
- **[egoxperience]** *EgoXperience: Learning World-Grounded Egocentric Representations from Human Experience*.
  - Link: https://arxiv.org/pdf/2610.26625
  - Status: summary.
  - Used for: its HaWoR re-evaluation on HOT3D (56.30 W-MPJPE, 29.80 WA-MPJPE).
- **[dewhand]** *DewHand: Direct Metric World-Space Hand Motion Reconstruction from Egocentric Videos*.
  - Link: https://arxiv.org/pdf/2610.29936
  - Status: summary, not used in the notes yet.
- **[dexcanvas]** *DexCanvas: Bridging Human Demonstrations and Robot Learning for Dexterous Manipulation*.
  - Link: https://arxiv.org/abs/2510.15786
  - Status: summary.
  - Used for: per-subject hand shape from HaMeR estimates averaged over a calibration clip, with outlier rejection.
- **[palm]** *PALM: A Dataset and Baseline for Learning Multi-Subject Hand Prior*.
  - Link: https://arxiv.org/abs/2511.05403
  - Status: summary.
  - Contents: 13k hand scans from 263 subjects with MANO fits. Possible hand-size prior.
- **[umetrack]** *UmeTrack: Unified multi-view end-to-end hand tracking for VR*, SIGGRAPH Asia 2022.
  - Links: https://arxiv.org/abs/2211.00099 · https://github.com/facebookresearch/UmeTrack
  - Status: summary; MPJPE units unconfirmed.
- **[wildhands]** WildHands.
  - Status: cited only, through [ace-ego-hand].

## Body methods and metric code

- **[wham]** WHAM, evaluation code `lib/eval/eval_utils.py` and `evaluate_emdb.py`.
  - Link: https://github.com/yohanshin/WHAM
  - Status: read.
  - Used for: exact jitter formula (third difference × fps³ ÷ 10, so units of 10 m/s³), accel error (×30² to get m/s²), foot sliding (1 cm/frame contact threshold).
- **[egoallo]** *Estimating Body and Hand Motion in an Ego-sensed World* (EgoAllo).
  - Links: https://arxiv.org/abs/2410.03665 · https://github.com/brentyi/egoallo
  - Status: Table 1 read; Table 2 and the hand table summary only, so check against the PDF.
  - Used for: body MPJPE on AMASS, RICH and ADT, and HaMeR vs EgoAllo hand error on Ego-Exo4D.
- **[htd-refine]** *Natural Human Motion Recovery by Aligning High-Order Temporal Dynamics from Monocular Videos*.
  - Link: https://arxiv.org/abs/2605.26879
  - Status: summary.
  - Used for: the claim that WHAM, GVHMR and TRAM smooth output but miss high-order dynamics.

## Datasets

- **[hot3d]** Banerjee et al., *HOT3D: Hand and Object Tracking in 3D from Egocentric Multi-View Videos*, CVPR 2025.
  - Links: https://arxiv.org/abs/2411.19167 · earlier intro https://arxiv.org/abs/2406.09598
  - Status: summary.
  - Used for: Aria and Quest 3 streams, OptiTrack ground truth, 833 min, 19 subjects, 33 objects, per-participant hand scans in UmeTrack and MANO formats.
- **[hot3d-mv]** Same paper as [hot3d], cross-dataset UmeTrack MKPE (24.2 vs 13.6).
  - Status: summary; units unconfirmed.
- **[arctic]** Fan et al., *ARCTIC: A Dataset for Dexterous Bimanual Hand-Object Manipulation*, CVPR 2023.
  - Links: https://arxiv.org/abs/2204.13662 · https://github.com/zc-alexfan/arctic
  - Status: summary.
  - Used for: 2.1M frames, 54 Vicon cameras, 8 third-person views plus 1 egocentric view, MANO, SMPL-X and object ground truth.
- **[dexycb]** *DexYCB: A Benchmark for Capturing Hand Grasping of Objects*, CVPR 2021.
  - Links: https://arxiv.org/abs/2104.04631 · https://github.com/NVlabs/dex-ycb-toolkit
  - Status: read, intro and Sec. 2.
  - Used for: 8 fixed RealSense D415 cameras (not egocentric), 582K frames, 1,000 sequences, 10 subjects, 20 objects.
- **[egoexo4d]** *Ego-Exo4D: Understanding Skilled Human Activity from First- and Third-Person Perspectives*.
  - Links: https://arxiv.org/abs/2311.18259 · challenge winner report https://arxiv.org/abs/2406.12219
  - Status: summary.
  - Used for: hand-pose challenge numbers.
- **[blurhand]** Oh et al., *Recovering 3D Hand Mesh Sequence from a Single Blurry Image: A New Dataset and Temporal Unfolding*, CVPR 2023.
  - Links: https://arxiv.org/abs/2303.15417 · code at JaehaKim97/BlurHand_RELEASE on GitHub
  - Status: summary.

## Hardware and ground-truth accuracy

- **[optitrack]** OptiTrack accuracy claims.
  - Links: https://optitrack.com/applications (±0.2 mm typical) · https://optitrack.com/applications/robotics (<0.3 mm)
  - Status: summary.
- **[quest2-accuracy]** *A methodological framework to assess the accuracy of virtual reality hand-tracking systems: A case study with the Meta Quest 2*.
  - Link: https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10830632/
  - Status: summary.
  - Used for: 1.1 cm fingertip error, 9.6° joint angle error, 45 ms delay.
- **[d405]** Intel RealSense D405 specifications.
  - Link: https://intel.com/content/www/us/en/products/sku/229218/intel-realsense-depth-camera-d405/specifications.html
  - Status: summary.
  - Used for: ±2% at 50 cm, minimum depth 7 cm.
