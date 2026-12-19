# GTAV Motion Controls — V1

A small, separate webcam companion for GTA V Recomp. MediaPipe Pose Landmarker Lite detects two actions:

- **Jog in place:** alternating ankle lifts send forward movement on the left stick and hold Xbox A (run).
- **Punch:** a wrist moving forward toward the camera while its elbow straightens triggers a short Xbox B (melee attack) press.

This is an external companion app, not a change to the GTA renderer or game code. The game sees a virtual Xbox 360 controller. Start the helper before launching the game so the virtual controller is already present when GTA initializes input.

## Bazzite / Linux setup

From the repository root:

~~~bash
cd motion-controls
chmod +x install.sh run.sh
./install.sh
~~~

The first run downloads Google's Pose Landmarker Lite model to ~/.cache/gtav-motion-controls/. The model is not committed to this repository. Camera frames remain on the computer and are not saved or uploaded.

### Enable the virtual controller

The Linux virtual gamepad uses /dev/uinput. Run these commands once:

~~~bash
sudo modprobe uinput
printf '%s\n' 'KERNEL=="uinput", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/60-gtav-motion-controls.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=misc --sysname-match=uinput
~~~

Log out and back in so the active desktop session receives the uaccess permission. Then start the helper as your normal user. Do not run the Python app with sudo.

The dependency vgamepad is pinned to 0.2.0, whose release notes document full Linux support through uinput: https://github.com/yannbouteiller/vgamepad/releases/tag/v0.2.0

## Run it

~~~bash
./run.sh
~~~

A camera preview opens. Press **SPACE** to arm or disarm controller output. Press **Q** or **ESC** to quit. The helper starts disarmed so movements during camera positioning do not control the game.

Recommended sequence:

1. Start ./run.sh.
2. Stand far enough away for your shoulders, hips and both feet to be visible.
3. Press SPACE to arm.
4. Launch GTA V Recomp and use the virtual Xbox controller.
5. Press SPACE in the helper window to disarm, or Q to quit.

For a detection-only check without virtual controller output:

~~~bash
./run.sh --dry-run
~~~

If your camera is not device 0, try ./run.sh --camera 1. Use --no-mirror for a non-mirrored preview. You can start armed with --arm-on-start.

## Controls and tuning

The defaults follow GTA V's Xbox 360 on-foot layout: A is run and B is melee attack. Forward movement is a full-up left stick signal. The in-game controller layout must remain on the standard Xbox mapping.

- --run-threshold 0.10: ankle rise threshold relative to torso height. Lower slightly if jogging is not detected; raise it if normal shifting triggers run.
- --punch-motion 0.10: forward wrist movement relative to torso length. Lower for less forceful jabs; raise if arm movement triggers punches too easily.
- --punch-cooldown 0.42: minimum seconds between punches.
- --camera 1: select another webcam.
- --dry-run: show detections without sending controller input.

Example:

~~~bash
./run.sh --run-threshold 0.08 --punch-motion 0.12
~~~

Use a stable laptop position, good front lighting and a clear full-body view. This is an experimental first pass: camera angle, clothing, occlusion and individual movement styles can affect detection. Calibrate with --dry-run before using it in a mission or fight.

## Privacy and safety

- Video is processed locally in memory. There is no recording, upload, network streaming or analytics.
- The only network request is the one-time download of the model from Google's MediaPipe model storage.
- The app starts disarmed and releases virtual buttons and axes on exit.
- Keep the play area clear and do not move the laptop while the camera is active.

## Implementation

- motion_controls.py: camera capture, pose tracking, motion detection and virtual gamepad output.
- requirements.txt: MediaPipe and virtual controller dependencies.
- install.sh / run.sh: isolated Python environment setup and launch.

The MediaPipe Tasks API is used instead of the legacy solutions API. The Pose Landmarker returns normalized image landmarks and 3D world landmarks; the mod uses relative ankle motion for running and wrist depth plus elbow extension for punching.
