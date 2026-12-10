#!/usr/bin/env bash
# ARCTIC: Metric3D depth, then object pose under every condition (see oakink2/run_objpose.sh).
set -uo pipefail
XRAY_HOME="${XRAY_HOME:-$HOME/xray}"
export XRAY_SET=arctic XRAY_MESH_ROOT=/work/arctic_meshes
"$XRAY_HOME/box/datasets/oakink2/run_depth.sh"
for d in true none metric3d; do
  "$XRAY_HOME/box/datasets/oakink2/run_objpose.sh" $d &
  "$XRAY_HOME/box/datasets/oakink2/run_objpose.sh" $d reinit &
done
wait
echo ARCTIC DONE
