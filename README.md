# Hand Gesture Mouse Control

Control your computer mouse with hand gestures using a webcam. Runs entirely locally — no internet or GPU required.

## Demo

| Gesture | Action |
|---------|--------|
| ☝️ Point index finger | Move cursor |
| 🤏 Pinch thumb + index | Left click / Drag |
| ✊ Fist | Right click |
| 🤏🤏 Both hands pinch + spread/close | Zoom in / Zoom out |

## Tech Stack

| Technology | Version | Purpose |
|------------|---------|---------|
| [MediaPipe](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) | 0.10.32 | Hand landmark detection (21 keypoints per hand) |
| [OpenCV](https://opencv.org/) | 4.13.0 | Camera capture + image processing |
| [PyAutoGUI](https://pyautogui.readthedocs.io/) | 0.9.54 | Mouse movement, click, and drag control |
| Python | 3.12 | Runtime (MediaPipe requires ≤ 3.12) |

The hand detection model (`hand_landmarker.task`, 7.5 MB) is Google's pre-trained float16 model from the [MediaPipe Model Zoo](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker#models). It detects 21 hand landmarks in real time on CPU.

## Requirements

- macOS (Apple Silicon or Intel) or Linux
- Python 3.12 (use [pyenv](https://github.com/pyenv/pyenv) if your system Python is newer)
- A webcam

## Installation

```bash
# Clone the repo
git clone https://github.com/handscmjunghee/vision_mouse.git
cd vision_mouse

# Install Python 3.12 (if needed)
brew install pyenv
pyenv install 3.12.13

# Create virtual environment
~/.pyenv/versions/3.12.13/bin/python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install mediapipe opencv-python pyautogui

# Download the hand detection model
curl -sL -o hand_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task
```

### macOS Permissions

On first run, macOS will prompt for:

| Permission | Location | Why |
|------------|----------|-----|
| Camera | System Settings → Privacy & Security → Camera | Webcam access |
| Accessibility | System Settings → Privacy & Security → Accessibility | PyAutoGUI needs this to control the mouse |

## Usage

```bash
./run.sh
```

### Options

| Flag | Values | Default | Description |
|------|--------|---------|-------------|
| `--sensitivity` | `low` / `medium` / `high` | `medium` | Sensitivity preset |
| `--headless` | — | off | No camera preview window (zoom works better) |
| `--smooth` | int | preset | Smoothing frames (higher = more stable) |
| `--deadzone` | int | preset | Dead zone in pixels (higher = less jitter) |
| `--zone` | 0.0–0.4 | preset | Active zone margin (higher = more sensitive) |
| `--pinch` | float | 0.045 | Pinch detection threshold |

### Sensitivity Presets

| Preset | Smoothing | Dead Zone | Active Area | Feel |
|--------|-----------|-----------|-------------|------|
| `low` | 12 frames | 12 px | 80% of frame | Stable, good for beginners |
| `medium` | 8 frames | 6 px | 60% of frame | Balanced |
| `high` | 5 frames | 3 px | 40% of frame | Responsive, needs steady hand |

### Examples

```bash
# Stable mode (recommended to start)
./run.sh --sensitivity low

# Headless mode (no camera window, zoom works correctly)
./run.sh --headless --sensitivity low

# Custom tuning
./run.sh --smooth 10 --deadzone 8 --zone 0.15
```

### Quit

| Mode | How to Quit |
|------|-------------|
| Preview (default) | Press `q` in the camera window |
| Headless | `Ctrl + C` |
| Emergency | Move mouse to any screen corner (PyAutoGUI failsafe) |

## How It Works

### Hand Landmark Detection

MediaPipe detects 21 keypoints per hand in real time:

```
        4 (thumb tip)
       /
      3
     /
    2
   /                    8 (index tip)     12 (middle tip)   16 (ring tip)    20 (pinky tip)
  1                     |                  |                  |                 |
  |                     7                 11                 15                19
  |                     |                  |                  |                 |
  0 (wrist) --- 5 --- 6 (index pip) --- 9 --- 10 ---------- 13 --- 14 ------ 17 --- 18
```

### Gesture Recognition

**Cursor Movement** — Index fingertip position is mapped from the camera's active zone to the screen coordinates, smoothed with a moving average filter, and filtered through a dead zone to eliminate jitter.

**Left Click / Drag** — Measures the distance between thumb tip and index fingertip. When distance drops below the threshold (default 0.045), `mouseDown` is triggered. If the pinch is held while the hand moves, it becomes a drag. Releasing the pinch triggers `mouseUp`.

**Right Click** — Detects a closed fist: all four finger tips (index, middle, ring, pinky) are below their PIP joints, and the thumb tip is close to the palm. Fires once per fist with a 0.8s cooldown.

**Zoom** — When both hands are detected and both are pinching, the distance between the two index fingertips is tracked. Increasing distance triggers zoom in (`Cmd+=`), decreasing triggers zoom out (`Cmd+-`), sent via AppleScript to the foreground app.

## Project Structure

```
vision_mouse/
├── hand_mouse.py          # Main application
├── hand_landmarker.task   # MediaPipe hand model (7.5 MB)
├── run.sh                 # Launch script
├── README.md              # English documentation
├── README_zh.md           # Chinese documentation
└── venv/                  # Python 3.12 virtual environment (not tracked)
```

## Known Issues

| Issue | Cause | Workaround |
|-------|-------|------------|
| Zoom doesn't work in preview mode | OpenCV window steals focus, keystrokes go to OpenCV | Use `--headless` mode |
| Doesn't work with Python 3.13+ | MediaPipe only supports up to ~3.12 | Install Python 3.12 via pyenv |
| Unstable detection in low light | Vision model needs decent lighting | Improve ambient lighting |
| Detection lost when hand too close/far | Outside model's optimal range | Keep hand 50–80 cm from camera |

## Algorithm Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `min_hand_detection_confidence` | 0.7 | Minimum confidence for hand detection |
| `min_tracking_confidence` | 0.6 | Minimum confidence for hand tracking |
| `PINCH_THRESH` | 0.045 | Pinch detection distance threshold (normalized) |
| `RIGHT_CLICK_COOLDOWN` | 0.8s | Minimum interval between right clicks |
| `ZOOM_COOLDOWN` | 0.2s | Minimum interval between zoom events |
| `CAM_WIDTH × CAM_HEIGHT` | 640 × 480 | Camera resolution |

## License

MIT
