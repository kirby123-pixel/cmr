#!/usr/bin/env python3
"""Local webcam controls for GTA V Recomp: jog in place to run, jab forward to punch."""
from __future__ import annotations

import argparse
import math
import os
import sys
import time
import urllib.request
from pathlib import Path

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
)
MODEL_PATH = Path.home() / ".cache" / "gtav-motion-controls" / "pose_landmarker_lite.task"


def arguments():
    parser = argparse.ArgumentParser(description="Webcam run and punch controls for GTA V Recomp.")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--no-mirror", action="store_true")
    parser.add_argument("--run-threshold", type=float, default=0.10)
    parser.add_argument("--punch-motion", type=float, default=0.10)
    parser.add_argument("--punch-cooldown", type=float, default=0.42)
    parser.add_argument("--arm-on-start", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def ensure_model():
    if MODEL_PATH.is_file() and MODEL_PATH.stat().st_size > 500_000:
        return MODEL_PATH
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = MODEL_PATH.with_suffix(".task.part")
    request = urllib.request.Request(MODEL_URL, headers={"User-Agent": "GTAV-Motion-Controls/1.0"})
    print("Downloading Google's Pose Landmarker Lite model (one time)...")
    try:
        with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as output:
            while True:
                block = response.read(1024 * 1024)
                if not block:
                    break
                output.write(block)
        if temporary.stat().st_size <= 500_000:
            raise RuntimeError("Downloaded model is unexpectedly small.")
        temporary.replace(MODEL_PATH)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return MODEL_PATH


def visible(point, threshold=0.55):
    return float(getattr(point, "visibility", 0.0) or 0.0) >= threshold


def joint_angle(a, b, c):
    ab = (a.x - b.x, a.y - b.y, a.z - b.z)
    cb = (c.x - b.x, c.y - b.y, c.z - b.z)
    ma = math.sqrt(sum(v * v for v in ab))
    mc = math.sqrt(sum(v * v for v in cb))
    if ma < 1e-8 or mc < 1e-8:
        return 0.0
    cosine = sum(x * y for x, y in zip(ab, cb)) / (ma * mc)
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def make_gamepad():
    if sys.platform.startswith("linux"):
        device = Path("/dev/uinput")
        if not device.exists():
            raise RuntimeError("Missing /dev/uinput. Load it with: sudo modprobe uinput")
        if not os.access(device, os.W_OK):
            raise RuntimeError(
                "No permission for /dev/uinput. Follow the udev-rule steps in "
                "motion-controls/README.md, then log out and back in."
            )
    try:
        import vgamepad as vg
        return vg.VX360Gamepad(), vg.XUSB_BUTTON
    except Exception as exc:
        raise RuntimeError("Could not create the virtual Xbox controller: " + str(exc)) from exc


def main():
    args = arguments()
    if min(args.run_threshold, args.punch_motion, args.punch_cooldown) <= 0:
        print("Thresholds and cooldown must be positive.", file=sys.stderr)
        return 2

    try:
        import cv2
        import mediapipe as mp
    except ImportError:
        print("Missing dependencies. Run ./install.sh from this folder.", file=sys.stderr)
        return 2

    cv2.setNumThreads(2)
    try:
        model_path = ensure_model()
    except Exception as exc:
        print("Could not load pose model: " + str(exc), file=sys.stderr)
        return 2

    camera = cv2.VideoCapture(args.camera)
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    camera.set(cv2.CAP_PROP_FPS, 30)
    if not camera.isOpened():
        print("Cannot open camera " + str(args.camera) + ". Try --camera 1.", file=sys.stderr)
        return 2

    gamepad = None
    buttons = None
    if not args.dry_run:
        try:
            gamepad, buttons = make_gamepad()
        except Exception as exc:
            camera.release()
            print(str(exc), file=sys.stderr)
            return 2

    sprint_button = getattr(buttons, "XUSB_GAMEPAD_A") if buttons else None
    punch_button = getattr(buttons, "XUSB_GAMEPAD_B") if buttons else None
    armed = args.arm_on_start
    sent_run = False
    punch_down = False
    punch_release_at = 0.0
    last_punch_at = -10.0
    last_punch_display = 0.0

    previous_ankle = {"left": None, "right": None}
    last_step = {"left": -10.0, "right": -10.0}
    previous_wrist_depth = {"left": None, "right": None}
    last_pose = 0.0

    def reset_pad():
        nonlocal sent_run, punch_down
        if gamepad is not None:
            gamepad.reset()
            gamepad.update()
        sent_run = False
        punch_down = False

    def update_run(active):
        nonlocal sent_run
        if gamepad is None or active == sent_run:
            return
        if active:
            gamepad.left_joystick(x_value=0, y_value=32767)
            gamepad.press_button(button=sprint_button)
        else:
            gamepad.left_joystick(x_value=0, y_value=0)
            gamepad.release_button(button=sprint_button)
        gamepad.update()
        sent_run = active

    def jab(now):
        nonlocal punch_down, punch_release_at, last_punch_at, last_punch_display
        last_punch_at = now
        last_punch_display = now + 0.30
        if gamepad is not None:
            gamepad.press_button(button=punch_button)
            gamepad.update()
            punch_down = True
            punch_release_at = now + 0.085

    print("GTAV Motion Controls ready. SPACE = arm/disarm; Q or ESC = quit.")
    print("Start the helper before the game. Keep your full body in the camera view.")
    print("Output starts " + ("ARMED." if armed else "DISARMED."))
    if args.dry_run:
        print("DRY RUN: detections only; no controller input is sent.")

    vision = mp.tasks.vision
    options = vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
        running_mode=vision.RunningMode.VIDEO,
        num_poses=1,
        min_pose_detection_confidence=0.55,
        min_pose_presence_confidence=0.55,
        min_tracking_confidence=0.55,
        output_segmentation_masks=False,
    )

    start = time.monotonic()
    last_timestamp = 0
    run_detected = False
    punch_detected = False
    try:
        with vision.PoseLandmarker.create_from_options(options) as detector:
            while True:
                ok, frame = camera.read()
                if not ok:
                    time.sleep(0.01)
                    continue
                now = time.monotonic()
                if not args.no_mirror:
                    frame = cv2.flip(frame, 1)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                timestamp = max(last_timestamp + 1, int((now - start) * 1000))
                last_timestamp = timestamp
                result = detector.detect_for_video(mp_image, timestamp)

                run_detected = False
                punch_detected = False
                if result.pose_landmarks and result.pose_world_landmarks:
                    lm = result.pose_landmarks[0]
                    world = result.pose_world_landmarks[0]
                    last_pose = now

                    if visible(lm[11]) and visible(lm[12]) and visible(lm[23]) and visible(lm[24]):
                        shoulder_y = (lm[11].y + lm[12].y) * 0.5
                        hip_y = (lm[23].y + lm[24].y) * 0.5
                        torso_image = max(0.12, abs(hip_y - shoulder_y))
                        for side, ankle_id in (("left", 27), ("right", 28)):
                            ankle = lm[ankle_id]
                            if not visible(ankle, 0.50):
                                previous_ankle[side] = None
                                continue
                            relative_y = ankle.y - hip_y
                            old = previous_ankle[side]
                            if old is not None:
                                rise = (old - relative_y) / torso_image
                                if rise >= args.run_threshold and now - last_step[side] >= 0.16:
                                    last_step[side] = now
                            previous_ankle[side] = relative_y

                        left_age = now - last_step["left"]
                        right_age = now - last_step["right"]
                        alternating = (
                            left_age < 0.78 and right_age < 0.78
                            and 0.10 < abs(last_step["left"] - last_step["right"]) < 0.78
                        )
                        run_detected = alternating and now - max(last_step.values()) < 0.58

                    shoulder_mid = (
                        (world[11].x + world[12].x) * 0.5,
                        (world[11].y + world[12].y) * 0.5,
                        (world[11].z + world[12].z) * 0.5,
                    )
                    hip_mid = (
                        (world[23].x + world[24].x) * 0.5,
                        (world[23].y + world[24].y) * 0.5,
                        (world[23].z + world[24].z) * 0.5,
                    )
                    torso_world = max(
                        0.20,
                        math.sqrt(sum((a - b) ** 2 for a, b in zip(shoulder_mid, hip_mid))),
                    )
                    for side, s_id, e_id, w_id in (
                        ("left", 11, 13, 15), ("right", 12, 14, 16)
                    ):
                        if not all(visible(lm[i]) for i in (s_id, e_id, w_id)):
                            previous_wrist_depth[side] = None
                            continue
                        shoulder, elbow, wrist = world[s_id], world[e_id], world[w_id]
                        relative_depth = wrist.z - shoulder.z
                        old_depth = previous_wrist_depth[side]
                        if old_depth is not None:
                            forward = (old_depth - relative_depth) / torso_world
                            extension = joint_angle(shoulder, elbow, wrist)
                            if (
                                forward >= args.punch_motion
                                and extension >= 145.0
                                and now - last_punch_at >= args.punch_cooldown
                            ):
                                punch_detected = True
                                jab(now)
                        previous_wrist_depth[side] = relative_depth
                else:
                    previous_ankle = {"left": None, "right": None}
                    previous_wrist_depth = {"left": None, "right": None}
                    if now - last_pose > 0.55:
                        last_step = {"left": -10.0, "right": -10.0}

                if armed and not args.dry_run:
                    update_run(run_detected)
                    if punch_down and now >= punch_release_at:
                        gamepad.release_button(button=punch_button)
                        gamepad.update()
                        punch_down = False
                elif sent_run or punch_down:
                    reset_pad()

                if now > last_punch_display:
                    punch_detected = False
                cv2.putText(frame, "RUN: " + ("DETECTED" if run_detected else "off"),
                            (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (80, 230, 100), 2)
                cv2.putText(frame, "PUNCH: " + ("DETECTED" if punch_detected else "off"),
                            (12, 56), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (80, 180, 255), 2)
                mode = "DRY RUN" if args.dry_run else ("ARMED" if armed else "DISARMED")
                cv2.putText(frame, mode + " | SPACE arm/disarm | Q quit",
                            (12, frame.shape[0] - 16), cv2.FONT_HERSHEY_SIMPLEX,
                            0.55, (245, 245, 245), 2)
                cv2.imshow("GTAV Motion Controls", frame)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), ord("Q"), 27):
                    break
                if key == 32 and not args.dry_run:
                    armed = not armed
                    if not armed:
                        reset_pad()
                    print("Controller output " + ("ARMED." if armed else "DISARMED."))

    except KeyboardInterrupt:
        pass
    finally:
        reset_pad()
        camera.release()
        cv2.destroyAllWindows()

    print("Stopped. All virtual buttons and axes were released.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
