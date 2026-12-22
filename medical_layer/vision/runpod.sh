#!/bin/bash
# Runs on the rented machine, from the folder the package was unpacked in.
#   ssh HOST bash -s check < runpod.sh     before any upload: is this machine worth paying for?
#   runpod.sh setup                         install what is missing and check the GPU
#   runpod.sh speed                         time one short pass per setting, to choose how to spend
#   runpod.sh train NAME MINUTES [options]  one run with a time limit; the same line again carries on
# It never deletes the machine: the owner does that, after the weights are copied back and checked.
set -euo pipefail

export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
slowest=0.6     # seconds for a plain loop: this Mac takes 0.16, the host rejected on 18 December took 3.8

cores() {       # what this container may use, which can be far less than the host has
    local quota period
    if read -r quota period 2>/dev/null < /sys/fs/cgroup/cpu.max && [[ $quota != max ]]; then
        echo $(( quota / period > 1 ? quota / period : 1 ))
    else
        nproc
    fi
}

plain_loop() {  # seconds one core takes to count to five million
    python3 -c "import time
start, total = time.perf_counter(), 0
for i in range(5_000_000): total += i
print(round(time.perf_counter() - start, 3))"
}

python=${PYTHON:-python3}
[[ -x ../env/bin/python ]] && python=../env/bin/python
workers=${WORKERS:-$(cores)}
common=(--cutouts cutouts --workers "$workers")

case "${1:-}" in
check)
    echo "$(cores) cores allowed; $(df -h . | tail -1 | tr -s ' ' | cut -d' ' -f4) disk free"
    alone=$(plain_loop)
    together=$(for _ in $(seq "$(cores)"); do plain_loop & done; wait)
    together=$(sort -n <<< "$together" | tail -1)
    echo "plain loop $alone s alone, $together s at worst with every core busy"
    awk -v a="$alone" -v t="$together" -v s="$slowest" 'BEGIN { exit !(a > 0 && a <= s && t <= 2 * s) }' ||
        { echo "FAILED: the processor is too slow" >&2; exit 1; }
    [[ -n ${NO_GPU:-} ]] || python3 -c "import torch; x = torch.rand(2000, 2000, device='cuda'); (x @ x).sum().item(); print(torch.__version__, torch.cuda.get_device_name(0))"
    echo PASSED
    ;;
setup)
    [[ -x ../env/bin/python ]] || python3 -m venv --system-site-packages ../env
    python=../env/bin/python
    "$python" -c "import cv2" 2>/dev/null || "$python" -m pip install --quiet "opencv-python-headless<5"
    "$python" -c "import cv2, numpy, torch; assert torch.cuda.is_available(), 'no GPU'; print(torch.__version__, torch.cuda.get_device_name(0))"
    ;;
speed)
    for settings in "--side 320 --batch 32" "--side 320 --batch 32 --half" "--side 512 --batch 32 --half"; do
        out=$(mktemp -d)/run
        echo "== $settings"
        # The first pass includes start-up, so compare the time between the first and the second.
        # shellcheck disable=SC2086
        timeout 10m "$python" -B -m medical_layer.vision.train_people coco "$out" --epochs 2 --limit 3200 \
            --composed 0.15 "${common[@]}" $settings | grep elapsed_s
    done
    ;;
train)
    name=$2 minutes=$3
    shift 3
    [[ $name =~ ^[a-z0-9-]+$ && $minutes =~ ^[0-9]+$ ]] || { echo "bad name or minutes" >&2; exit 2; }
    mkdir -p runs
    resume=()
    [[ -e runs/$name ]] && resume=(--resume)
    timeout "${minutes}m" "$python" -B -m medical_layer.vision.train_people coco "runs/$name" \
        "${common[@]}" ${resume[@]+"${resume[@]}"} "$@" 2>&1 | tee -a "runs/$name.log"
    (cd runs && sha256sum "$name/people.pt" "$name/run.json" > "$name.sha256")
    ;;
*)
    sed -n '2,7p' "$0" >&2
    exit 2
    ;;
esac
