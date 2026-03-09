#!/bin/bash
cd "$(dirname "$0")"
source venv/bin/activate

# Usage:
#   ./run.sh                          # preview mode, medium sensitivity
#   ./run.sh --headless               # no camera window (zoom works!)
#   ./run.sh --headless --sensitivity low   # headless + stable
#   ./run.sh --sensitivity low        # preview + stable
#
# Options:
#   --headless           No camera window (焦点不会被抢, zoom 正常工作)
#   --sensitivity low|medium|high
#   --smooth N           Smoothing frames
#   --deadzone N         Deadzone pixels
#   --zone F             Active zone margin

python hand_mouse.py "$@"
