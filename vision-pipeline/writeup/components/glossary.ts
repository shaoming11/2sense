/** Plain-language definitions shown when a reader clicks a <Term t="key"> in the post. */
export const GLOSSARY: Record<string, { name: string; body: string }> = {
  hawor: {
    name: "HaWoR",
    body:
      "A research model (CVPR 2025) for hands in egocentric video. It tracks the camera through the room with its own SLAM, " +
      "finds each hand, and a transformer reads a crop around the hand and predicts a full 3D hand model (MANO): the wrist's " +
      "position and turn, the angle of every finger joint, and the hand's shape. Out comes a 3D hand in world coordinates for " +
      "every frame it detected a hand on. It also has a built-in guesser for hidden hands, which I don't use: it lost to simpler fills.",
  },
  mediapipe: {
    name: "MediaPipe Hands",
    body:
      "Google's hand tracker, the kind built into phone and web apps. It finds each hand in an image and marks 21 points on it: " +
      "the wrist plus four points along each finger, as pixel positions. It's light enough to run on a laptop's CPU. It only says " +
      "where those points are in the picture, not how far away they are, which is fine: here it's used as a second opinion on " +
      "where the fingers are on screen.",
  },
  sam2: {
    name: "SAM 2.1",
    body:
      "Meta's Segment Anything Model 2. Give it a prompt, such as a box or a click on something, and it outlines exactly which " +
      "pixels belong to that thing; it can also follow the thing through a video. Here each frame's prompt is the box HaWoR's " +
      "detector drew around each hand, and the result is a pixel-exact outline of the hand on every frame.",
  },
  hands23: {
    name: "Hands23",
    body:
      "A hand detector from the University of Michigan (NeurIPS 2023). For each hand in an image it gives a box, an outline, " +
      "which hand it is, and whether the hand is touching something, with a box around the thing it touches. Here it does two " +
      "jobs: it's the backup detector for hands HaWoR missed, and later it tells the pipeline which objects the hands are using " +
      "and when they're in contact.",
  },
  mano: {
    name: "MANO",
    body:
      "The standard 3D hand model in research (2017). It describes a hand with a handful of numbers: a few for its shape (size, " +
      "finger lengths), three rotation angles for each of 15 finger joints, and the wrist's position and turn. Feed it those " +
      "numbers and it returns a full 3D hand surface and the positions of its 21 joints. Nearly every model here reads and writes " +
      "MANO, which is why a hand can be passed from one stage to the next, and into the simulator.",
  },
};
