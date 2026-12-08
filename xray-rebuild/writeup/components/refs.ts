/**
 * Every source the post can cite. Cite with <Cite k="key" /> (or k="a b" for several) in content/writeup.mdx.
 * Numbers are assigned by order of first citation in the post, so this list's order doesn't matter,
 * and an entry nobody cites is left out of the bibliography.
 * Every link here was opened and its title checked (7 Dec 2026).
 */
export type Ref = {
  authors?: string;
  title: string;
  note?: string; // venue, year, or what it is
  links: [label: string, url: string][];
};

export const REFS: Record<string, Ref> = {
  markov: {
    authors: "Markov Robotics",
    title: "X-Ray",
    note: "announcement thread on X, 27 Nov 2026",
    links: [["x.com", "https://x.com/markovrobotics/status/2126389768267419793"]],
  },
  hawor: {
    authors: "Zhang et al.",
    title: "HaWoR: World-Space Hand Motion Reconstruction from Egocentric Videos",
    note: "CVPR 2025",
    links: [["arXiv", "https://arxiv.org/abs/2501.02973"], ["project", "https://hawor-project.github.io"]],
  },
  dynhamr: {
    authors: "Yu, Zafeiriou, Birdal",
    title: "Dyn-HaMR: Recovering 4D Interacting Hand Motion from a Dynamic Camera",
    note: "CVPR 2025",
    links: [["arXiv", "https://arxiv.org/abs/2412.12861"]],
  },
  hmp: {
    authors: "Duran et al.",
    title: "HMP: Hand Motion Priors for Pose and Shape Estimation from Video",
    note: "WACV 2024; the motion prior inside Dyn-HaMR",
    links: [["project", "https://hmp.is.tue.mpg.de/"]],
  },
  mint: {
    authors: "Zhu et al.",
    title: "MINT: A Unified Model for World-Space Camera and Hand Motion Estimation from Scalable Egocentric Pipeline Supervision",
    links: [["arXiv", "https://arxiv.org/abs/2609.04958"]],
  },
  ace: {
    title: "ACE-Ego-Hand: Repurposing Video Diffusion Models for Occlusion-Robust Egocentric 3D Hand Motion Recovery",
    links: [["arXiv", "https://arxiv.org/abs/2608.20308"], ["code", "https://github.com/ggxxii/ACE-Ego-Hand"]],
  },
  whole: {
    title: "WHOLE",
    links: [["arXiv", "https://arxiv.org/abs/2602.22209"]],
  },
  hands23: {
    authors: "Cheng et al.",
    title: "Towards a Richer 2D Understanding of Hands at Scale",
    note: "Hands23, NeurIPS 2023",
    links: [["paper", "https://papers.nips.cc/paper_files/paper/2023/hash/612a7948f3294a02a63d970566ca8536-Abstract-Conference.html"]],
  },
  mediapipe: {
    authors: "Zhang et al.",
    title: "MediaPipe Hands: On-device Real-time Hand Tracking",
    note: "CVPR Workshops 2020",
    links: [["arXiv", "https://arxiv.org/abs/2006.10214"]],
  },
  mano: {
    authors: "Romero et al.",
    title: "Embodied Hands: Modeling and Capturing Hands and Bodies Together",
    note: "MANO, SIGGRAPH Asia 2017",
    links: [["arXiv", "https://arxiv.org/abs/2201.02610"]],
  },
  droid: {
    authors: "Teed and Deng",
    title: "DROID-SLAM: Deep Visual SLAM for Monocular, Stereo, and RGB-D Cameras",
    links: [["arXiv", "https://arxiv.org/abs/2108.10869"]],
  },
  metric3d: {
    authors: "Yin et al.",
    title: "Metric3D",
    note: "ICCV 2023",
    links: [["arXiv", "https://arxiv.org/abs/2307.10984"]],
  },
  metric3dv2: {
    authors: "Hu et al.",
    title: "Metric3D v2",
    note: "TPAMI 2024",
    links: [["arXiv", "https://arxiv.org/abs/2404.15506"]],
  },
  vipe: {
    authors: "Huang et al.",
    title: "ViPE: Video Pose Engine for 3D Geometric Perception",
    links: [["arXiv", "https://arxiv.org/abs/2508.10934"]],
  },
  vggt: {
    authors: "Wang et al.",
    title: "VGGT: Visual Geometry Grounded Transformer",
    note: "CVPR 2025",
    links: [["arXiv", "https://arxiv.org/abs/2503.11651"]],
  },
  moge: {
    authors: "Wang et al.",
    title: "MoGe: Unlocking Accurate Monocular Geometry Estimation for Open-Domain Images with Optimal Training Supervision",
    links: [["arXiv", "https://arxiv.org/abs/2410.19115"]],
  },
  geocalib: {
    authors: "Veicht et al.",
    title: "GeoCalib: Learning Single-image Calibration with Geometric Optimization",
    note: "ECCV 2024",
    links: [["arXiv", "https://arxiv.org/abs/2409.06704"]],
  },
  sam2: {
    authors: "Ravi et al.",
    title: "SAM 2: Segment Anything in Images and Videos",
    links: [["arXiv", "https://arxiv.org/abs/2408.00714"]],
  },
  sam3d: {
    authors: "SAM 3D Team",
    title: "SAM 3D: 3Dfy Anything in Images",
    note: "SAM 3D Objects",
    links: [["arXiv", "https://arxiv.org/abs/2511.16624"], ["project", "https://ai.meta.com/sam3d/"]],
  },
  megapose: {
    authors: "Labbé et al.",
    title: "MegaPose: 6D Pose Estimation of Novel Objects via Render & Compare",
    note: "CoRL 2022",
    links: [["arXiv", "https://arxiv.org/abs/2212.06870"]],
  },
  foundationpose: {
    authors: "Wen et al.",
    title: "FoundationPose: Unified 6D Pose Estimation and Tracking of Novel Objects",
    links: [["arXiv", "https://arxiv.org/abs/2312.08344"]],
  },
  qwen3vl: {
    authors: "Bai et al.",
    title: "Qwen3-VL Technical Report",
    links: [["arXiv", "https://arxiv.org/abs/2511.21631"]],
  },
  wham: {
    authors: "Shin et al.",
    title: "WHAM: Reconstructing World-grounded Humans with Accurate 3D Motion",
    note: "its evaluation code defines the jitter and acceleration-error metrics used here",
    links: [["arXiv", "https://arxiv.org/abs/2312.07531"], ["code", "https://github.com/yohanshin/WHAM"]],
  },
  egoallo: {
    title: "Estimating Body and Hand Motion in an Ego-sensed World",
    note: "EgoAllo",
    links: [["arXiv", "https://arxiv.org/abs/2410.03665"]],
  },
  smplx: {
    authors: "Pavlakos et al.",
    title: "Expressive Body Capture: 3D Hands, Face, and Body from a Single Image",
    note: "SMPL-X, CVPR 2019",
    links: [["arXiv", "https://arxiv.org/abs/1904.05866"]],
  },
  smplsim: {
    authors: "Luo",
    title: "SMPLSim",
    note: "code",
    links: [["GitHub", "https://github.com/ZhengyiLuo/SMPLSim"]],
  },
  mujoco: {
    authors: "Todorov et al.",
    title: "MuJoCo: A physics engine for model-based control",
    note: "IROS 2012",
    links: [["paper", "https://doi.org/10.1109/IROS.2012.6386109"], ["mujoco.org", "https://mujoco.org"]],
  },
  oakink2: {
    authors: "Zhan et al.",
    title: "OakInk2: A Dataset of Bimanual Hands-Object Manipulation in Complex Task Completion",
    note: "CVPR 2024",
    links: [["arXiv", "https://arxiv.org/abs/2403.19417"]],
  },
  arctic: {
    authors: "Fan et al.",
    title: "ARCTIC: A Dataset for Dexterous Bimanual Hand-Object Manipulation",
    note: "CVPR 2023",
    links: [["arXiv", "https://arxiv.org/abs/2204.13662"]],
  },
  dexycb: {
    authors: "Chao et al.",
    title: "DexYCB: A Benchmark for Capturing Hand Grasping of Objects",
    note: "CVPR 2021",
    links: [["arXiv", "https://arxiv.org/abs/2104.04631"]],
  },
  hot3d: {
    authors: "Banerjee et al.",
    title: "HOT3D: Hand and Object Tracking in 3D from Egocentric Multi-View Videos",
    note: "CVPR 2025",
    links: [["arXiv", "https://arxiv.org/abs/2411.19167"]],
  },
  blurhand: {
    authors: "Oh et al.",
    title: "Recovering 3D Hand Mesh Sequence from a Single Blurry Image: A New Dataset and Temporal Unfolding",
    note: "BlurHand, CVPR 2023",
    links: [["arXiv", "https://arxiv.org/abs/2303.15417"]],
  },
  hoi4d: {
    title: "HOI4D",
    note: "dataset",
    links: [["project", "https://hoi4d.github.io/"]],
  },
};
