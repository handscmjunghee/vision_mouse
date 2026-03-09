#!/usr/bin/env python3
"""
Hand Gesture Mouse Control
==========================
Uses MediaPipe HandLandmarker (Tasks API) to track hands and control the mouse.

Gestures:
  - Index finger pointing  → mouse move
  - Index + thumb pinch     → left click / drag
  - Fist (all fingers closed) → right click
  - Both hands pinch + move → pinch zoom (Cmd+=/Cmd+-)

Modes:
  --show    Show camera preview window (default)
  --headless  No preview window (won't steal focus from target app, zoom works)

Press 'q' in the camera window to quit (show mode).
Press Ctrl+C to quit (headless mode).
"""

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision
from mediapipe.tasks.python.vision import (
    HandLandmarker,
    HandLandmarkerOptions,
    RunningMode,
)
import pyautogui
import subprocess
import numpy as np
import time
import math
import argparse
import signal
import sys
from collections import deque

# ---------------------------------------------------------------------------
# CLI args
# ---------------------------------------------------------------------------
def parse_args():
    p = argparse.ArgumentParser(
        description="Hand gesture mouse control",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    p.add_argument("--sensitivity", type=str, default="medium",
                   choices=["low", "medium", "high"])
    p.add_argument("--smooth", type=int, default=None)
    p.add_argument("--deadzone", type=int, default=None)
    p.add_argument("--zone", type=float, default=None)
    p.add_argument("--pinch", type=float, default=0.045)
    p.add_argument("--headless", action="store_true",
                   help="No camera preview window (zoom works better)")
    p.add_argument("--show", action="store_true", default=True,
                   help="Show camera preview (default)")
    return p.parse_args()

PRESETS = {
    "low":    {"smooth": 12, "deadzone": 12, "zone": 0.10},
    "medium": {"smooth": 8,  "deadzone": 6,  "zone": 0.20},
    "high":   {"smooth": 5,  "deadzone": 3,  "zone": 0.30},
}

# ---------------------------------------------------------------------------
# Landmark indices
# ---------------------------------------------------------------------------
THUMB_TIP = 4
THUMB_IP = 3
INDEX_TIP = 8
INDEX_PIP = 6
MIDDLE_TIP = 12
MIDDLE_PIP = 10
RING_TIP = 16
RING_PIP = 14
PINKY_TIP = 20
PINKY_PIP = 18
WRIST = 0

MODEL_PATH = "hand_landmarker.task"
CAM_WIDTH, CAM_HEIGHT = 640, 480

# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------
class GestureState:
    def __init__(self, smooth_frames):
        self.smooth_x = deque(maxlen=smooth_frames)
        self.smooth_y = deque(maxlen=smooth_frames)
        self.prev_x = 0
        self.prev_y = 0
        self.is_dragging = False
        self.was_pinching = False
        self.last_right_click = 0
        self.prev_pinch_dist = None
        self.was_fist = False

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def distance(x1, y1, x2, y2):
    return math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2)

def map_to_screen(nx, ny, zone_margin, screen_w, screen_h):
    x_min = zone_margin
    x_max = 1.0 - zone_margin
    y_min = zone_margin
    y_max = 1.0 - zone_margin
    sx = (nx - x_min) / (x_max - x_min)
    sy = (ny - y_min) / (y_max - y_min)
    sx = max(0.0, min(1.0, sx))
    sy = max(0.0, min(1.0, sy))
    return int(sx * screen_w), int(sy * screen_h)

def get_handedness_label(handedness_list, index):
    if index < len(handedness_list):
        return handedness_list[index][0].category_name
    return "Unknown"

def is_fist(landmarks):
    fingers = [
        (INDEX_TIP, INDEX_PIP),
        (MIDDLE_TIP, MIDDLE_PIP),
        (RING_TIP, RING_PIP),
        (PINKY_TIP, PINKY_PIP),
    ]
    for tip, pip in fingers:
        if landmarks[tip].y < landmarks[pip].y:
            return False
    thumb_tip = landmarks[THUMB_TIP]
    index_pip = landmarks[INDEX_PIP]
    thumb_index_dist = distance(thumb_tip.x, thumb_tip.y, index_pip.x, index_pip.y)
    if thumb_index_dist > 0.10:
        return False
    return True

# ---------------------------------------------------------------------------
# Draw landmarks
# ---------------------------------------------------------------------------
HAND_CONNECTIONS = [
    (0,1),(1,2),(2,3),(3,4),
    (0,5),(5,6),(6,7),(7,8),
    (0,9),(9,10),(10,11),(11,12),
    (0,13),(13,14),(14,15),(15,16),
    (0,17),(17,18),(18,19),(19,20),
    (5,9),(9,13),(13,17),
]

def draw_hand(frame, landmarks, w, h):
    pts = [(int(lm.x * w), int(lm.y * h)) for lm in landmarks]
    for a, b in HAND_CONNECTIONS:
        if a < len(pts) and b < len(pts):
            cv2.line(frame, pts[a], pts[b], (0, 255, 0), 1)
    for pt in pts:
        cv2.circle(frame, pt, 3, (0, 0, 255), -1)

# ---------------------------------------------------------------------------
# Zoom — send Cmd+= / Cmd+- via osascript (subprocess, async)
# ---------------------------------------------------------------------------
def do_zoom(direction, repeats=1):
    """direction: 1 = zoom in, -1 = zoom out."""
    key = "+" if direction > 0 else "-"
    lines = "\n".join([f'keystroke "{key}" using command down\ndelay 0.03'] * repeats)
    script = f'tell application "System Events"\n{lines}\nend tell'
    try:
        subprocess.Popen(["osascript", "-e", script],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
running = True

def sigint_handler(sig, frame):
    global running
    running = False

def main():
    global running
    signal.signal(signal.SIGINT, sigint_handler)

    args = parse_args()
    headless = args.headless
    preset = PRESETS[args.sensitivity]

    smooth_frames = args.smooth if args.smooth is not None else preset["smooth"]
    deadzone = args.deadzone if args.deadzone is not None else preset["deadzone"]
    zone_margin = args.zone if args.zone is not None else preset["zone"]
    pinch_thresh = args.pinch
    right_click_cooldown = 0.8

    screen_w, screen_h = pyautogui.size()

    mode_str = "HEADLESS (no preview)" if headless else "PREVIEW (camera window)"
    print(f"=== Hand Mouse Control ===")
    print(f"Mode: {mode_str}")
    print(f"Preset: {args.sensitivity} | Smooth: {smooth_frames} | Deadzone: {deadzone}px | Zone: {zone_margin}")
    print(f"Screen: {screen_w}x{screen_h}")
    print(f"Gestures: ☝️ move | 🤏 left click/drag | ✊ right click | 🤏🤏 zoom")
    if headless:
        print(f"Press Ctrl+C to quit.")
    else:
        print(f"Press 'q' in camera window to quit.")
    print()

    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0

    options = HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=MODEL_PATH),
        running_mode=RunningMode.VIDEO,
        num_hands=2,
        min_hand_detection_confidence=0.7,
        min_tracking_confidence=0.6,
    )
    landmarker = HandLandmarker.create_from_options(options)

    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAM_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAM_HEIGHT)

    if not cap.isOpened():
        print("ERROR: Cannot open camera")
        return

    state = GestureState(smooth_frames)
    frame_ts = 0
    zoom_cooldown = 0.2
    last_zoom_time = 0

    while running:
        ret, frame = cap.read()
        if not ret:
            break

        frame = cv2.flip(frame, 1)
        h, w, _ = frame.shape

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

        frame_ts += 33
        result = landmarker.detect_for_video(mp_image, frame_ts)

        left_hand = None
        right_hand = None

        if result.hand_landmarks:
            for i, landmarks in enumerate(result.hand_landmarks):
                if not headless:
                    draw_hand(frame, landmarks, w, h)
                label = get_handedness_label(result.handedness, i)

                thumb_tip = (landmarks[THUMB_TIP].x, landmarks[THUMB_TIP].y)
                index_tip = (landmarks[INDEX_TIP].x, landmarks[INDEX_TIP].y)
                middle_tip = (landmarks[MIDDLE_TIP].x, landmarks[MIDDLE_TIP].y)

                pinch_dist = distance(*thumb_tip, *index_tip)
                is_pinching = pinch_dist < pinch_thresh
                fist = is_fist(landmarks)

                hand_data = {
                    "landmarks": landmarks,
                    "thumb_tip": thumb_tip,
                    "index_tip": index_tip,
                    "middle_tip": middle_tip,
                    "pinch_dist": pinch_dist,
                    "is_pinching": is_pinching,
                    "is_fist": fist,
                }

                if label == "Right":
                    right_hand = hand_data
                else:
                    left_hand = hand_data

        # === Two-hand pinch zoom ===
        if (left_hand and right_hand
                and left_hand["is_pinching"] and right_hand["is_pinching"]):
            current_dist = distance(
                *left_hand["index_tip"], *right_hand["index_tip"]
            )
            now = time.time()
            if state.prev_pinch_dist is not None:
                delta = current_dist - state.prev_pinch_dist
                if abs(delta) > 0.008 and now - last_zoom_time > zoom_cooldown:
                    repeats = max(1, min(3, int(abs(delta) * 60)))
                    if delta > 0:
                        do_zoom(1, repeats)
                    else:
                        do_zoom(-1, repeats)
                    last_zoom_time = now
            state.prev_pinch_dist = current_dist

        else:
            state.prev_pinch_dist = None

            # === Single hand gestures ===
            hand = right_hand or left_hand

            if hand:
                ix, iy = hand["index_tip"]
                pinch_dist = hand["pinch_dist"]
                is_pinching = hand["is_pinching"]
                hand_is_fist = hand["is_fist"]

                now = time.time()

                # Fist → right click
                if (hand_is_fist
                        and not is_pinching
                        and not state.was_pinching
                        and now - state.last_right_click > right_click_cooldown):
                    if not state.was_fist:
                        pyautogui.rightClick(_pause=False)
                        state.last_right_click = now
                        state.was_fist = True
                elif not hand_is_fist:
                    state.was_fist = False

                # Move + pinch (not fist)
                if not hand_is_fist:
                    state.smooth_x.append(ix)
                    state.smooth_y.append(iy)
                    avg_x = sum(state.smooth_x) / len(state.smooth_x)
                    avg_y = sum(state.smooth_y) / len(state.smooth_y)

                    screen_x, screen_y = map_to_screen(avg_x, avg_y, zone_margin, screen_w, screen_h)

                    dx = abs(screen_x - state.prev_x)
                    dy = abs(screen_y - state.prev_y)
                    if dx > deadzone or dy > deadzone:
                        pyautogui.moveTo(screen_x, screen_y, _pause=False)
                        state.prev_x = screen_x
                        state.prev_y = screen_y

                    if is_pinching:
                        if not state.was_pinching:
                            pyautogui.mouseDown(_pause=False)
                            state.was_pinching = True
                            state.is_dragging = True
                        # else: dragging continues
                    else:
                        if state.was_pinching:
                            pyautogui.mouseUp(_pause=False)
                            state.was_pinching = False
                            state.is_dragging = False
            else:
                if state.was_pinching:
                    pyautogui.mouseUp(_pause=False)
                    state.was_pinching = False
                    state.is_dragging = False
                state.was_fist = False
                state.smooth_x.clear()
                state.smooth_y.clear()

        # Show preview (unless headless)
        if not headless:
            zx0, zy0 = int(zone_margin * w), int(zone_margin * h)
            zx1, zy1 = int((1 - zone_margin) * w), int((1 - zone_margin) * h)
            cv2.rectangle(frame, (zx0, zy0), (zx1, zy1), (0, 255, 0), 1)
            cv2.imshow("Hand Mouse Control", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
        else:
            # Small sleep to avoid busy loop
            time.sleep(0.005)

    # Cleanup
    if state.was_pinching:
        pyautogui.mouseUp(_pause=False)
    cap.release()
    if not headless:
        cv2.destroyAllWindows()
    landmarker.close()
    print("\nDone.")

if __name__ == "__main__":
    main()
