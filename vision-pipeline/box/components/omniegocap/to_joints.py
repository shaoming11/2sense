"""OmniEgoCap's SMPL-H output -> the 22 body joints per frame, in the input's world.

    python to_joints.py smplh.npz joints.npz        (inside the container, from /opt/OmniEgoCap)

Uses the candidate's own SMPLHSequence.forward and the same body model it builds for
inference, so the joints are its joints. Order is SMPL's: 15 head, 16/17 shoulders,
18/19 elbows, 20/21 wrists (left first).
"""
import sys
import numpy as np
import torch
from human_body_prior.body_model.body_model import BodyModel
from omniegocap.io.smplh import SMPLHSequence
from omniegocap.utils.paths import smplh_path

seq = SMPLHSequence.load(sys.argv[1])
bm = BodyModel(bm_fname=smplh_path("neutral", None), num_betas=16).to("cuda" if torch.cuda.is_available() else "cpu")
joints, _ = seq.forward(bm)
raw = np.load(sys.argv[1], allow_pickle=True)
np.savez_compressed(sys.argv[2], joints=joints, frame_valid=raw["frame_valid"], betas=raw["betas"], meta=str(raw["meta"]))
print("wrote", sys.argv[2], joints.shape)
