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

## Simulators and platforms

All read on 2026-11-29 through a summarising fetch tool, so quotes are as that tool returned them. Used for the stage 8 platform table in [../xray-rebuild-project.md](../xray-rebuild-project.md).

- **[isaac-gym]** NVIDIA Isaac Gym Preview 4.
  - Links: https://developer.nvidia.com/isaac-gym · https://developer.nvidia.com/isaac-gym/download
  - Status: summary. Legacy and unsupported. Needs Ubuntu 18.04/20.04, Python 3.6–3.8, driver 470+, Pascal or newer with 8 GB+.
  - Unofficial forum reply on RTX 50-series: https://forums.developer.nvidia.com/t/isaac-gym-preview-4-incompatible-with-rtx-5080-blackwell-sm-120-libphysxgpu-64-so-missing-sm-120-kernels/367941/2
- **[phc]** PHC and **[omnigrasp]** Omnigrasp repos.
  - Links: https://github.com/ZhengyiLuo/PHC · https://github.com/zhengyiluo/omnigrasp
  - Status: summary of READMEs. Both set up Isaac Gym. PHC policies can be run in Isaac Lab (`scripts/eval_in_isaaclab.py`); no Isaac Lab training described.
- **[protomotions]** ProtoMotions docs.
  - Links: https://nvlabs.github.io/ProtoMotions/getting_started/installation.html · https://nvlabs.github.io/ProtoMotions/getting_started/quickstart.html · https://nvlabs.github.io/ProtoMotions/robots/smplx.html
  - Status: summary. Backends isaacgym, isaaclab, newton, mujoco. MuJoCo is single-env CPU for debugging. SMPL-X humanoid with fingers, 52 bodies, 153 joint DoF.
- **[mujoco-warp]** https://github.com/google-deepmind/mujoco_warp · https://mujoco.readthedocs.io/en/stable/mjwarp/index.html
  - Status: summary. NVIDIA GPU for fast simulation, CPU for development.
- **[mjx]** https://mujoco.readthedocs.io/en/stable/mjx.html, plus JAX install guide https://raw.githubusercontent.com/google/jax/main/docs/installation.md
  - Status: summary. MJX docs list Apple Silicon; JAX guide says no Mac GPU support, use CPU.
- **[mjlab]** https://raw.githubusercontent.com/mujocolab/mjlab/main/README.md
  - Status: summary. MuJoCo Warp; NVIDIA GPU for training; macOS for evaluation only.
- **[mjpc]** MuJoCo MPC. https://raw.githubusercontent.com/google-deepmind/mujoco_mpc/main/README.md
  - Status: summary. Tested on Ubuntu 20.04 and macOS 12. Predictive sampling, iLQG, gradient descent.
- **[genesis]** https://github.com/Genesis-Embodied-AI/Genesis
  - Status: summary. Compiler targets Apple Metal among others; per-feature Metal support not stated.
- **[newton]** https://newton-physics.github.io/newton/latest/guide/installation.html · https://github.com/newton-physics/newton
  - Status: summary. macOS CPU only; NVIDIA GPU acceleration needs compute capability 7.5+.

## Perception repos: platforms

All read on 2026-11-29 from READMEs, install docs, requirements and setup files, some through raw.githubusercontent.com and some through a summarising fetch tool. Nothing run. Used for the stage 1–4 platform table in [../xray-rebuild-project.md](../xray-rebuild-project.md).

- **[hawor-repo]** https://github.com/ThunderVVV/HaWoR (README, requirements.txt, thirdparty/DROID-SLAM/setup.py, demo.py, thirdparty/Metric3D/hubconf.py). Status: read. CUDA kernels via bundled DROID-SLAM; pytorch3d, torch-scatter, mmcv 1.3.9; `.cuda()` hard-coded.
- **[droid-slam]** https://github.com/princeton-vl/DROID-SLAM (README, setup.py, environment.yaml). Status: read. Inference needs a GPU with 11 GB+.
- **[metric3d]** https://github.com/YvanYin/Metric3D (README, requirements_v2.txt, hubconf.py). Status: read. xformers optional in code; `.cuda()` in hubconf.
- **[megasam]** https://github.com/mega-sam/mega-sam (README, environment.yml, base/setup.py). Status: read. `droid_backends` CUDA build; CUDA 11.8.
- **[vipe]** https://github.com/nv-tlabs/vipe (README, docs/installation.md). Status: read. Builds native CUDA extensions; needs nvcc.
- **[vggt]** https://github.com/facebookresearch/vggt (README, requirements.txt). Status: read. No compiled extensions; README sample calls torch.cuda unguarded.
- **[mint-repo]** https://github.com/wuji-technology/wuji-ego-mint (README, docs/installation.md). Status: read. 24 GB NVIDIA, Linux x86_64. https://github.com/mint-icra/mint returned 404.
- **[egohandworld-repo]** https://github.com/wangwen-banban/EgoHandWorld (README, tools/run_video.py). Status: read. Default camera stage is ViPE.
- **[ace-ego-hand-repo]** https://github.com/ggxxii/ACE-Ego-Hand (README, requirements.txt, infer_video.py). Status: read. No compiled extensions; `--device` defaults to cuda; no VRAM stated.
- **[egoallo-repo]** https://github.com/brentyi/egoallo (README, pyproject.toml, 3_aria_inference.py). Status: summary. cuda hard-coded in the inference script; JAX CUDA install described.
- **[omniegocap-repo]** https://github.com/KyungWonCho/OmniEgoCap (README, requirements.txt). Status: summary. theseus built against CUDA 11.8; tested on RTX 3090 Ti.
- **[reviv-repo]** https://github.com/lvsean/reviv4d (README, environment.yaml) and https://github.com/NVIDIA/Cosmos-Tokenizer. Status: summary. CUDA 12.4 wheels; Cosmos examples on CUDA.
- **[uniegomotion]** https://github.com/chaitanya100100/UniEgoMotion. Status: summary of README. Tested on one L40S, CUDA 11.8.
- **[sam2-repo]** https://github.com/facebookresearch/sam2 (README, INSTALL.md, setup.py, build_sam.py, notebooks/image_predictor_example.ipynb). Status: summary. Optional CUDA extension; MPS "preliminary" per the notebook.
- **[sam3-repo]** https://github.com/facebookresearch/sam3 (README, sam3/model_builder.py). Status: summary. README lists CUDA 12.6+; builders fall back to CPU.
- **[sam3d-objects-repo]** https://github.com/facebookresearch/sam-3d-objects (doc/setup.md, requirements.txt). Status: summary. Linux 64-bit, NVIDIA GPU with 32 GB+ VRAM.
- **[foundationpose-repo]** https://github.com/NVlabs/FoundationPose. Status: summary. nvdiffrast and PyTorch3D built with CUDA.
- **[smplsim-repo]** https://github.com/ZhengyiLuo/SMPLSim (setup.py, requirement.txt). Status: summary. Pure Python and MuJoCo.
- **[rtmlib]** https://github.com/Tau-J/rtmlib, and https://github.com/open-mmlab/mmpose/tree/main/projects/rtmpose. Status: summary. ONNX Runtime, no PyTorch; device options cpu, cuda, mps. Licence caveat on COCO-WholeBody weights (rtmlib issue #65).

- **[whole]** *WHOLE*, arXiv 2602.22209 v1 (25 Feb 2026). Link: https://arxiv.org/html/2602.22209. Status: read through Sec. 4.2.3 with Tables 1 to 3, via a subagent fetch on 1 Dec 2026; the appendix only through a summary. Used for: test-time inputs, Table 1 hand numbers, Table 2 object AUC numbers, training set size.
- **[occlusion-datasets]** `research/occlusion-datasets.md`, a dataset survey written 1 Dec 2026 by a subagent; HOT3D-Clips access and the DexYCB bins were checked by hand.
