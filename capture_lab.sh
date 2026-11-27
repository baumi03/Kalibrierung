#!/usr/bin/env bash
set -Eeuo pipefail

if (( $# != 4 )); then
  echo "Usage: bash capture_lab.sh ROUTING_HALO_DIR LAB_ROOT LABEL DURATION_SECONDS" >&2
  exit 2
fi
routing=$(realpath -e -- "$1")
mkdir -p -- "$2"
lab_root=$(realpath -e -- "$2")
label=$3
duration=$4
[[ "$label" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]*$ ]]
[[ "$duration" =~ ^[1-9][0-9]*$ ]]
case "$lab_root/" in "$routing/"*) echo "Use storage outside the routing tree." >&2; exit 2;; esac
cd -- "$routing"
mkdir -p -- data
exec 9>>data/.record.lock
flock -n 9 || { echo "A HALO recording holds the lock." >&2; exit 1; }
mkdir -- "$lab_root/$label"
capture_dir="$lab_root/$label"
cat >"$capture_dir/capture-lab.env" <<'EOF'
source /etc/halo-camera/capture.env
DATA_ROOT=/lab
LIVE_SEGMENTATION_ENABLED=false
printf '%s\0' "${CAMERA_COMMON_ARGS:-}" "${LEFT_CAMERA_ARGS:-}" "${RIGHT_CAMERA_ARGS:-}" |
  sha256sum > /lab/camera-args.sha256
printf '%s\n' "${IMAGE_ROTATION:-180}" > /lab/image-rotation.txt
LEFT_CAMERA_ARGS="${LEFT_CAMERA_ARGS:-} --metadata /lab/left-metadata.json --metadata-format json"
RIGHT_CAMERA_ARGS="${RIGHT_CAMERA_ARGS:-} --metadata /lab/right-metadata.json --metadata-format json"
EOF
sudo docker compose run --rm --no-deps --pull never \
  --volume "$capture_dir:/lab" --env PACE_CONFIG=/lab/capture-lab.env \
  --entrypoint bash capture /app/capture/bin/capture_stereo.sh "$duration"
printf 'Lab capture saved to %s\n' "$capture_dir"
