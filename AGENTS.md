# AGENTS.md

## Read first
- Docs are Indonesian and partly stale: `PANDUAN_PEMASANGAN.md` (install), `KONTEKS_PROYEK_GERBANG_SECURITY.md` (design/status), `CATATAN_PERUBAHAN.md` (change log).
- Trust code/config over prose. `Python/README.txt` still describes the V1 layout (`depan/kiri`, `embeddings.pkl`); the real layout is `front/left/right/up/down` + `models/embeddings_v2.pkl`. `PANDUAN` says `mediapipe==0.10.14`; `requirements.txt` pins `0.10.18`.

## Current state
- `Python/main_security.py` is now the V2 orchestrator, restored from `3b7715b:Python/main_security.py` and **uncommitted**. Commit `18b458b` had accidentally replaced it with a 131-line Haar/gesture demo; if it regresses, recover the V2 file from `3b7715b` or `origin/security-iot`.
- `python test_kamera_pendaftaran.py` is the isolated V2 harness: it uses the real `CameraThread`, `FaceWorker`, `EnrollmentSession`, and `IdentityVerifier`, with all output isolated in `Python/dataset_uji/`. Use it for camera/enrollment checks without MQTT or gesture.

## Commands (Windows, Python 3.10)
Run from `Python/`; imports are flat (`import config`, `import face_engine`), not a package.

```bat
cd Python
py -3.10 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python test_kamera_pendaftaran.py
```

- Headless/video smoke test (no camera, MQTT, or gesture): `python test_kamera_pendaftaran.py --sumber path\to\video.mp4 --tanpa-jendela --detik 30 --sampel 3`
- Dataset migration: `python migrate_dataset.py` or `--map map.json`. Rebuild embeddings only: `python migrate_dataset.py --rebuild`.
- No CI, linter, typechecker, or test runner. Do not invent `pytest`/`npm test`; use the harness above.
- Node-RED: run `node-red`, install `@flowfuse/node-red-dashboard`, import a flow from `Node-RED/`; broker is `127.0.0.1:1883`.
- ESP32: open `PlatformIO/SESI14` in PlatformIO; envs are `node1`/`node2`; copy `include/secrets.h.example` to `secrets.h`; configured upload port is `COM7`.

## Architecture
- `config.py` holds all tunables; `face_engine.py` has Face Mesh/pose, alignment, Facenet512 embedding, multi-embedding DB, verifier, and enrollment; `pipeline.py` has `CameraThread` (sole camera owner) and `FaceWorker` (recognition/enrollment). The V2 main loop adds display, MQTT, and gesture.
- In V2, never create a second `cv2.VideoCapture`; recognition runs in `FaceWorker`, never per frame in the display loop.
- Data: `dataset/wajah/<id>/<pose>/*.jpg` plus `meta.json`; DB is `models/embeddings_v2.pkl`. Delete/migrate move files to `dataset/_trash`/`_legacy`/`backup_*`; never delete biometric data, and never touch legacy `models/embeddings.pkl`.
- Pose convention: yaw > 0 = user's left, pitch > 0 = up. Enrollment compares against the user's own front baseline. `FLIP_YAW`/`FLIP_PITCH` exist for inverted hardware.
- `FaceEmbedder.embed()` deliberately converts the BGR crop to RGB before DeepFace `detector_backend="skip"`; removing that conversion shifts distances toward the threshold.
- Gesture is gated: only processed after identity is `VERIFIED`; unknown/absent faces must never grant access.

## MQTT contract (do not rename)
- In: `gerbang/admin/register`, `gerbang/admin/delete`.
- Out: `gerbang/admin/register/status`, `gerbang/admin/delete/status`, `gerbang/admin/members` (retained), `gerbang/python/status`, `gerbang/python/event`, `gerbang/esp32/command`.
- ESP32 commands: `ACCESS_GRANTED`, `ACCESS_DENIED`, optional `GATE_CLOSE`. Firmware subscribes to `gerbang/esp32/command` and publishes retained `gerbang/esp32/status`.
- `config.py` uses `127.0.0.1:1883`; ESP32 must use the laptop's LAN IPv4, never `127.0.0.1`.

## Repo gotchas
- Two near-identical ESP32 projects: `SESI14` is documented/current (buzzer pin 33, COM7); `uas` is a duplicate (buzzer pin 14, different upload settings). Confirm the wiring before editing either; do not blindly sync them.
- Three Node-RED flows: docs import `Gerbang-Security-Dashboard-2.0-V2.json`; `...-PERBAIKAN.json` is newer but undocumented; `...-FIXED.json` is the legacy backup. Ask which is canonical before large edits.
- `requirements.txt` pins `paho-mqtt==1.6.1` (v1 API), but `Python/test_mqtt.py` uses the paho 2.x API and a hardcoded broker; it fails under the pinned version. Don't use it as a smoke test.
- Biometric test data is already committed: `Python/dataset_uji/20261214_141010/` is tracked and **not** covered by `.gitignore`. Running the harness creates more timestamped folders; do not add new face images or `.pkl` files.
- `PlatformIO/uas/include/secrets.h` is currently staged even though it was added to `.gitignore`. Unstage it before committing; never commit real Wi-Fi/MQTT credentials.
- OpenCV window text must stay ASCII (no arrows or accents). Code comments, docs, and UI strings are Indonesian; preserve that.
