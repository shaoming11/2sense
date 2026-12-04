#!/usr/bin/env bash
# Can every download the pipeline needs actually be reached? Run before renting or setting up a box.
#
#   box/check_access.sh            # from the Mac or a box; prints one line per item
#   HF_TOKEN=... box/check_access.sh   # also checks the token has access to the gated HF repos
#
# Read-only: no file is downloaded. Direct files are probed with a 1-byte range request. TLS
# verification is always on, so a bad certificate shows up as CERT-FAIL instead of being skipped.
# A Google Drive file that answers 200 exists and is public; the daily download quota cannot be
# checked without downloading. Sites behind a login (ARCTIC, MANO, SMPL-X) are only checked for
# answering; whether the account works is checked by the fetch scripts themselves.
set -uo pipefail

ok=0; bad=0
say() { printf '%-9s %-34s %s\n' "$1" "$2" "$3"; case "$1" in OK|GATED-OK|LOGIN) ok=$((ok+1));; *) bad=$((bad+1));; esac; }

curl_code() {  # prints "<http code> <curl exit>"
  local code rc
  code=$(curl -sS -L -r 0-0 -o /dev/null -w '%{http_code}' --max-time 25 "$@" 2>/dev/null); rc=$?
  echo "$code $rc"
}
verdict() {  # <label> <http code> <curl exit> <note>
  local label="$1" code="$2" rc="$3" note="${4:-}"
  if   [ "$rc" = 60 ] || [ "$rc" = 35 ]; then say CERT-FAIL "$label" "certificate does not verify $note"
  elif [ "$rc" = 6 ];  then say DNS-FAIL "$label" "host not found $note"
  elif [ "$rc" = 28 ]; then say TIMEOUT "$label" "no answer in 25 s $note"
  elif [[ "$code" =~ ^(200|206)$ ]]; then say OK "$label" "$note"
  else say "HTTP-$code" "$label" "$note"; fi
}

url() { local r; r=$(curl_code "$2"); verdict "$1" ${r} "${3:-}"; }

gdrive() {  # <label> <file id>
  local out code eff
  out=$(curl -sS -L -o /dev/null -w '%{http_code} %{url_effective}' --max-time 25 "https://drive.google.com/file/d/$2/view" 2>/dev/null)
  code=${out%% *}; eff=${out#* }
  case "$eff" in *accounts.google.com*) say PRIVATE "$1" "Drive asks for sign-in";; *) verdict "$1" "$code" 0 "drive $2";; esac
}
gfolder() {
  local code; code=$(curl -sS -L -o /dev/null -w '%{http_code}' --max-time 25 "https://drive.google.com/drive/folders/$2" 2>/dev/null)
  verdict "$1" "$code" 0 "drive folder"
}

hf() {  # <label> <models|datasets|spaces> <repo>
  local j gated
  j=$(curl -sS --max-time 25 "https://huggingface.co/api/$2/$3" 2>/dev/null) || { say NET-FAIL "$1" "$3"; return; }
  gated=$(printf '%s' "$j" | python3 -c 'import json,sys
try: d=json.load(sys.stdin); print(d.get("gated","x") if "id" in d else "missing")
except Exception: print("missing")')
  case "$gated" in
    missing) say MISSING "$1" "hf $2/$3";;
    False|false) say OK "$1" "hf $3, not gated";;
    *) if [ -n "${HF_TOKEN:-}" ]; then
         local c; c=$(curl -sS -o /dev/null -w '%{http_code}' --max-time 25 -H "Authorization: Bearer $HF_TOKEN" "https://huggingface.co/api/$2/$3/auth-check")
         [ "$c" = 200 ] && say GATED-OK "$1" "hf $3, gated ($gated), token has access" || say NO-ACCESS "$1" "hf $3, gated ($gated), token refused ($c)"
       else say GATED "$1" "hf $3, gated ($gated); set HF_TOKEN to check access"; fi;;
  esac
}

gh_repo() {  # <label> <owner/repo>
  local code; code=$(curl -sS -o /dev/null -w '%{http_code}' --max-time 25 "https://github.com/$2" 2>/dev/null)
  verdict "$1" "$code" 0 "github $2"
}

echo "== Hugging Face"
hf "SAM 2.1 large"        models   facebook/sam2.1-hiera-large
hf "SAM 3D Objects"       models   facebook/sam-3d-objects
hf "VGGT-1B"              models   facebook/VGGT-1B
hf "VGGT-1B commercial"   models   facebook/VGGT-1B-Commercial
hf "HaWoR"                models   ThunderVVV/HaWoR
hf "WiLoR detector space" spaces   rolpotamias/WiLoR
hf "MINT"                 models   ZZJAsher/mint_v1
hf "Depth Pro"            models   apple/DepthPro
hf "UniDepth V2 ViT-L"    models   lpiccinelli/unidepth-v2-vitl14
hf "Depth Anything V1 sp" spaces   LiheYoung/Depth-Anything
hf "easy_ViTPose"         models   JunkyByte/easy_ViTPose
hf "OakInk2 dataset"      datasets kelvin34501/OakInk-v2
# Proposed replacements (run-feasibility.md, 4 Dec)
hf "MapAnything (Apache)" models   facebook/map-anything-apache
hf "MoGe-3 ViT-L"         models   Ruicheng/moge-3-vitl
hf "MoGe-2 normal"        models   Ruicheng/moge-2-vitl-normal
hf "Depth Anything 3 met" models   depth-anything/DA3METRIC-LARGE
hf "Pi3X"                 models   yyfz233/Pi3X
hf "EgoForce"             models   chris10/EgoForce
hf "SAM 3"                models   facebook/sam3
hf "TRELLIS.2 4B"         models   microsoft/TRELLIS.2-4B
hf "TRELLIS image large"  models   microsoft/TRELLIS-image-large
hf "GigaPose data"        datasets nv-nguyen/gigaPose

echo "== Direct files (1-byte probe)"
url "HaWoR checkpoint"     https://huggingface.co/ThunderVVV/HaWoR/resolve/main/hawor/checkpoints/hawor.ckpt
url "HaWoR infiller"       https://huggingface.co/ThunderVVV/HaWoR/resolve/main/hawor/checkpoints/infiller.pt
url "WiLoR detector.pt"    https://huggingface.co/spaces/rolpotamias/WiLoR/resolve/main/pretrained_models/detector.pt
url "MINT weights"         https://huggingface.co/ZZJAsher/mint_v1/resolve/main/model.safetensors
url "Depth Pro (Apple CDN)" https://ml-site.cdn-apple.com/models/depth-pro/depth_pro.pt
url "Depth Anything V1 L"  https://huggingface.co/spaces/LiheYoung/Depth-Anything/resolve/main/checkpoints/depth_anything_vitl14.pth
url "MegaPose (Inria)"     https://www.paris.inria.fr/archive_ylabbeprojectsdata/megapose/megapose-models/
url "RTMW x-l 384"         https://download.openmmlab.com/mmpose/v1/projects/rtmw/onnx_sdk/rtmw-dw-x-l_simcc-cocktail14_270e-384x288_20231122.zip
url "RTMW person detector" https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/yolox_m_8xb8-300e_humanart-c2c7a14a.zip
url "AvatarPoser ckpt"     https://github.com/eth-siplab/AvatarPoser/releases/download/v1.0/avatarposer.pth
url "Hands23 weights"      https://fouheylab.eecs.umich.edu/~dandans/projects/hands23/model_weights/model_hands23.pth "(fetch on a machine that trusts it, then copy)"

echo "== Google Drive"
gdrive "HaWoR droid.pth"      1PpqVt1H4maBa_GbPJp4NwxRsd9jk-elh
gdrive "Metric3D ViT-L"       1eT2gG-kwsVzNy5nJrbm4KC-9DbNKyLnr
gdrive "OmniEgoCap ckpt"      1DqF8a-aKGl_wih1jwcqcaZO0k_-1zF7f
gdrive "EgoHOS work_dirs.zip" 1DEJBeQ3cR1q7cjjzwDUIQVSoptT-y9U7
gfolder "FoundationPose weights" 1DFezOAD0oD1BblsXVxqDsl8fj0qzB82i
gfolder "MegaSaM RAFT weights" 1sWDsfuZ3Up38EUQt7-JDTT1HcGHuJgvT
gfolder "EgoPoser models" 1b0tc4T8z6vasy7AksYlfw--6dWfzH8wT
gdrive "InterFormer backbone" 13Wd08wkbscxAR1TAgaNWQ2_luYC9pahs
gdrive "DexYCB calibration"   1UAwVKT4Rgb1fLcFoa1o71_-0NtSvvLAQ
gdrive "DexYCB models"        1cAzlQBpcTatI5ykYQ8ziQiHLUG_a_UpM
gdrive "DexYCB subject 03"    1FkUxas8sv8UcVGgAzmSZlJw1eI5W5CXq
gdrive "DexYCB subject 04"    14up6qsTpvgEyqOQ5hir-QbjMB_dHfdpA

echo "== Login sites (answering only)"
url "ARCTIC download host" "https://download.is.tue.mpg.de/" "(login needed)"
url "ARCTIC site"          https://arctic.is.tue.mpg.de/ "(login needed)"
url "MANO site"            https://mano.is.tue.mpg.de/ "(login needed)"
url "SMPL-X site"          https://smpl-x.is.tue.mpg.de/ "(login needed)"

echo "== Package indexes"
url "PyTorch cu128 index"  https://download.pytorch.org/whl/cu128/
url "PyTorch cu118 index"  https://download.pytorch.org/whl/cu118/
url "PyG wheels (torch 1.13)" https://data.pyg.org/whl/torch-1.13.0+cu117.html

echo "== Code repos"
for r in ThunderVVV/HaWoR ZZJ-Asher/wuji-ego-mint KyungWonCho/OmniEgoCap NVlabs/FoundationPose agimus-project/happypose \
         facebookresearch/sam2 facebookresearch/sam-3d-objects facebookresearch/vggt facebookresearch/theseus \
         nv-tlabs/vipe princeton-vl/DROID-SLAM mega-sam/mega-sam YvanYin/Metric3D apple-aiml-research/ml-depth-pro \
         lpiccinelli-eth/UniDepth EvaCheng-cty/hands23_detector owenzlz/EgoHOS Tau-J/rtmlib JunkyByte/easy_ViTPose \
         cvg/GeoCalib zc-alexfan/arctic ThunderVVV/dex-ycb-toolkit mattloper/chumpy; do
  gh_repo "$r" "$r"
done

echo "== $ok reachable, $bad not"
