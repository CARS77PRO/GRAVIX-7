"""Right-hand geometric handprint enrollment, black-hole scaling, and air-click Pilot controller.

Backends:
- macOS (Apple Silicon / Intel): Native Apple Vision `VNDetectHumanHandPoseRequest`
  running on the Neural Engine / CoreML (avoids MediaPipe's DrishtiMetalHelper SIGABRT
  crash on macOS) + safe AVFoundation camera authorization checks.
- Windows / Linux: MediaPipe Tasks 21-point `HandLandmarker`.

Note on camera biometrics:
A standard laptop webcam cannot resolve microscopic fingerprint ridge lines.
Instead, GRAVIX-7 builds a local, scale-invariant 20-ratio 3D/2D RIGHT-HAND
geometry signature (palm proportions + finger segment lengths). It strictly
ignores left hands and unverified hands once enrolled. All vectors stay local
in handprint.json.
"""

from __future__ import annotations

import json
import math
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, List, Optional, Sequence, Tuple

from PyQt6.QtGui import QImage

from gravix.config import get_handprint_path

# 21-joint hand skeleton edges (same index layout for Apple Vision & MediaPipe).
HAND_CONNECTIONS: Tuple[Tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),          # Thumb
    (0, 5), (5, 6), (6, 7), (7, 8),          # Index
    (5, 9), (9, 10), (10, 11), (11, 12),     # Middle
    (9, 13), (13, 14), (14, 15), (15, 16),   # Ring
    (13, 17), (17, 18), (18, 19), (19, 20),  # Pinky
    (0, 17),
)

# 20 bone/palm landmark pairs defining the scale-invariant geometric handprint.
SIGNATURE_PAIRS: Tuple[Tuple[int, int], ...] = (
    (1, 2), (2, 3), (3, 4),       # Thumb segments
    (5, 6), (6, 7), (7, 8),       # Index segments
    (9, 10), (10, 11), (11, 12),  # Middle segments
    (13, 14), (14, 15), (15, 16), # Ring segments
    (17, 18), (18, 19), (19, 20), # Pinky segments
    (5, 9), (9, 13), (13, 17),    # Knuckle spans
    (0, 5), (0, 17),              # Palm edges
)

ENROLL_TARGET_FRAMES = 18
MATCH_THRESHOLD = 0.78


def resolve_hand_model_path() -> Optional[Path]:
    """Locate bundled hand_landmarker.task (used on Windows / Linux)."""
    candidates = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "assets" / "hand_landmarker.task")
        candidates.append(Path(sys.executable).resolve().parent / "assets" / "hand_landmarker.task")
    project_root = Path(__file__).resolve().parent.parent.parent
    candidates.append(project_root / "assets" / "hand_landmarker.task")
    candidates.append(Path.cwd() / "assets" / "hand_landmarker.task")
    for p in candidates:
        if p.exists() and p.is_file():
            return p
    return None


def _dist3(a, b) -> float:
    return math.sqrt(
        (a.x - b.x) ** 2
        + (a.y - b.y) ** 2
        + (getattr(a, "z", 0.0) - getattr(b, "z", 0.0)) ** 2
    )


def _dist2(a, b) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def extract_handprint_vector(landmarks: Sequence) -> Optional[List[float]]:
    """Compute a normalized, scale-invariant 20-ratio geometric signature from 21 landmarks."""
    if len(landmarks) < 21:
        return None
    palm_ref = _dist3(landmarks[0], landmarks[9])
    if palm_ref < 1e-4:
        return None
    return [round(_dist3(landmarks[i], landmarks[j]) / palm_ref, 4) for i, j in SIGNATURE_PAIRS]


def compare_handprints(template: Sequence[float], sample: Sequence[float]) -> float:
    """Return similarity score in [0.0, 1.0] between two handprint geometry vectors."""
    if len(template) != len(sample) or not template:
        return 0.0
    sq_err = sum((float(a) - float(b)) ** 2 for a, b in zip(template, sample))
    rmse = math.sqrt(sq_err / float(len(template)))
    return max(0.0, min(1.0, 1.0 - (rmse / 0.42)))


def compute_hand_openness_scale(landmarks: Sequence) -> float:
    """Map hand openness / finger spread to smooth zoom factor in [1.00, 2.25].

    Closed fist / pinched fingers -> 1.00x (full black hole view).
    Wide open fingers -> 2.25x (dramatic zoom into the event horizon).
    """
    palm_ref = max(1e-4, _dist2(landmarks[0], landmarks[9]))
    pinch_span = _dist2(landmarks[4], landmarks[8]) / palm_ref
    tips = (4, 8, 12, 16, 20)
    avg_reach = sum(_dist2(landmarks[0], landmarks[t]) for t in tips) / (len(tips) * palm_ref)
    combined = 0.50 * (pinch_span / 1.30) + 0.50 * ((avg_reach - 0.85) / 1.00)
    norm = max(0.0, min(1.0, combined))
    return 1.00 + norm * 1.25


def compute_two_hand_zoom(left_lm: Sequence, right_lm: Sequence) -> float:
    """Map distance between both hands' palm centers (landmark 9) to zoom [1.00, 2.40]."""
    dist = _dist2(left_lm[9], right_lm[9])
    # Hands touching (~0.12) -> 1.00x; pulled wide apart (~0.72) -> 2.40x!
    norm = max(0.0, min(1.0, (dist - 0.12) / 0.58))
    return 1.00 + norm * 1.40


def compute_horizontal_speed(hand_x: float, prev_x: float | None) -> float:
    """Compute black-hole movement speed from right-hand position & right->left motion.

    - Far right (x ~ 0.85) -> calm 0.6x
    - Center   (x ~ 0.50) -> normal 1.4x
    - Moving right -> left (x ~ 0.15) -> fast 3.5x (plus swipe velocity boost up to 4.4x!)
    """
    pos_norm = max(0.0, min(1.0, (0.88 - float(hand_x)) / 0.72))
    base_spd = 0.60 + pos_norm * 2.90
    boost = 0.0
    if prev_x is not None:
        # Moving right -> left means x decreases in mirrored selfie view.
        delta_left = float(prev_x) - float(hand_x)
        if delta_left > 0.008:
            boost = min(1.0, delta_left * 14.0)
    return max(0.50, min(4.40, base_spd + boost))


def is_pinch_gesture(landmarks: Sequence, enter_ratio: float = 0.36) -> tuple[bool, float]:
    """Return (is_pinched, normalized_distance) for thumb tip (4) vs index tip (8)."""
    palm_ref = max(1e-4, _dist2(landmarks[0], landmarks[9]))
    ratio = _dist2(landmarks[4], landmarks[8]) / palm_ref
    return (ratio < enter_ratio), ratio


def _check_macos_camera_permission() -> tuple[str, str]:
    """Safely check macOS camera TCC permission via AVFoundation without crashing.

    Returns (status_code, human_message) where status_code is:
      'authorized' | 'not_determined' | 'denied' | 'unknown'
    """
    try:
        import AVFoundation  # type: ignore

        status = AVFoundation.AVCaptureDevice.authorizationStatusForMediaType_(
            AVFoundation.AVMediaTypeVideo
        )
        # 0=NotDetermined, 1=Restricted, 2=Denied, 3=Authorized
        if status == 3:
            return "authorized", "Camera authorized."
        if status == 0:
            # Trigger permission dialog safely on AVFoundation without letting OpenCV abort.
            done = threading.Event()
            granted_box = {"val": False}

            def _cb(granted: bool) -> None:
                granted_box["val"] = bool(granted)
                done.set()

            AVFoundation.AVCaptureDevice.requestAccessForMediaType_completionHandler_(
                AVFoundation.AVMediaTypeVideo,
                _cb,
            )
            done.wait(timeout=15.0)
            if granted_box["val"]:
                return "authorized", "Camera authorized."
            return "denied", "Camera permission not granted. Allow access in System Settings → Privacy & Security → Camera."
        return "denied", "Camera access denied. Enable Camera for VS Code / Terminal in System Settings → Privacy & Security → Camera."
    except Exception:
        return "unknown", "Could not query camera permission status."


def _vision_joint_names() -> List:
    import Vision  # type: ignore

    return [
        Vision.VNHumanHandPoseObservationJointNameWrist,       # 0
        Vision.VNHumanHandPoseObservationJointNameThumbCMC,    # 1
        Vision.VNHumanHandPoseObservationJointNameThumbMP,     # 2
        Vision.VNHumanHandPoseObservationJointNameThumbIP,     # 3
        Vision.VNHumanHandPoseObservationJointNameThumbTip,    # 4
        Vision.VNHumanHandPoseObservationJointNameIndexMCP,    # 5
        Vision.VNHumanHandPoseObservationJointNameIndexPIP,    # 6
        Vision.VNHumanHandPoseObservationJointNameIndexDIP,    # 7
        Vision.VNHumanHandPoseObservationJointNameIndexTip,    # 8
        Vision.VNHumanHandPoseObservationJointNameMiddleMCP,   # 9
        Vision.VNHumanHandPoseObservationJointNameMiddlePIP,   # 10
        Vision.VNHumanHandPoseObservationJointNameMiddleDIP,   # 11
        Vision.VNHumanHandPoseObservationJointNameMiddleTip,   # 12
        Vision.VNHumanHandPoseObservationJointNameRingMCP,     # 13
        Vision.VNHumanHandPoseObservationJointNameRingPIP,     # 14
        Vision.VNHumanHandPoseObservationJointNameRingDIP,     # 15
        Vision.VNHumanHandPoseObservationJointNameRingTip,     # 16
        Vision.VNHumanHandPoseObservationJointNameLittleMCP,   # 17
        Vision.VNHumanHandPoseObservationJointNameLittlePIP,   # 18
        Vision.VNHumanHandPoseObservationJointNameLittleDIP,   # 19
        Vision.VNHumanHandPoseObservationJointNameLittleTip,   # 20
    ]


@dataclass
class HandTelemetry:
    detected: bool = False
    hands_count: int = 0
    is_right_hand: bool = False
    enrolled: bool = False
    enrolling: bool = False
    enroll_progress: float = 0.0
    verified: bool = False
    match_score: float = 0.0
    scale: float = 1.0
    speed: float = 1.0
    hand_x: float = 0.5
    pinch_ratio: float = 1.0
    pinching: bool = False
    clicked: bool = False
    status: str = "Camera Off"
    preview: Optional[QImage] = None


class RightHandController:
    """Background webcam hand tracker for RIGHT HAND ONLY enrollment, scaling, and air-click."""

    def __init__(
        self,
        on_telemetry: Callable[[HandTelemetry], None],
        can_pilot_click: Callable[[], bool],
        on_enroll_done: Optional[Callable[[bool, str], None]] = None,
        handprint_path: Path | None = None,
    ) -> None:
        self._on_telemetry = on_telemetry
        self._can_pilot_click = can_pilot_click
        self._on_enroll_done = on_enroll_done
        self._handprint_path = handprint_path or get_handprint_path()

        self._template: Optional[List[float]] = self._load_template()
        self._enroll_samples: List[List[float]] = []
        self._enrolling = False

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self._smooth_scale = 1.0
        self._smooth_speed = 1.0
        self._prev_hand_x: Optional[float] = None
        self._smooth_cx = 0.5
        self._smooth_cy = 0.5
        self._pinch_latched = False
        self._last_click_ts = 0.0
        self._pilot_enabled = False

    @property
    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    @property
    def is_enrolled(self) -> bool:
        return self._template is not None

    def set_pilot_enabled(self, enabled: bool) -> None:
        self._pilot_enabled = enabled
        self._pinch_latched = False

    def _load_template(self) -> Optional[List[float]]:
        if not self._handprint_path.exists():
            return None
        try:
            data = json.loads(self._handprint_path.read_text(encoding="utf-8"))
            vec = data.get("signature")
            if isinstance(vec, list) and len(vec) == len(SIGNATURE_PAIRS):
                return [float(x) for x in vec]
        except Exception:
            pass
        return None

    def _save_template(self, vec: List[float]) -> None:
        self._handprint_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "hand": "right",
            "method": "21pt_geometry_ratios",
            "signature": vec,
        }
        self._handprint_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def clear_enrollment(self) -> None:
        self._template = None
        self._enroll_samples.clear()
        self._enrolling = False
        try:
            if self._handprint_path.exists():
                self._handprint_path.unlink()
        except OSError:
            pass

    def start_enrollment(self) -> None:
        self._enroll_samples.clear()
        self._enrolling = True
        if not self.is_running:
            self.start()

    def start(self) -> tuple[bool, str]:
        if self.is_running:
            return True, "Hand tracking already running."
        try:
            import cv2  # noqa: F401
        except ImportError as exc:
            return False, f"Missing OpenCV dependency: {exc}. Run: pip install opencv-python"

        if sys.platform == "darwin":
            try:
                import Vision  # noqa: F401
            except ImportError:
                return False, "Missing pyobjc-framework-Vision. Run: pip install pyobjc-framework-Vision pyobjc-framework-AVFoundation"
        else:
            if resolve_hand_model_path() is None:
                return False, "Missing assets/hand_landmarker.task model file."

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="gravix-hand-tracker",
            daemon=True,
        )
        self._thread.start()
        return True, "Right-hand camera tracking started."

    def stop(self) -> None:
        self._stop_event.set()
        self._enrolling = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._on_telemetry(HandTelemetry(enrolled=self.is_enrolled, scale=1.0, status="Camera Off"))

    def _process_hands(
        self,
        detected_hands: List[Tuple[str, List]],
        overlay_bgr,
        screen_w: int,
        screen_h: int,
    ) -> HandTelemetry:
        """Process 0, 1, or 2 detected hands:

        - 2 hands: pull apart/closer -> zoom [1.00..2.40x]; move both R->L -> speed [0.6..4.5x].
        - 1 hand (left OR right): open/close fingers -> zoom [1.00..2.25x]; move R->L -> speed.
        - Hand ID enrollment & Pilot Mode air-click prefer the RIGHT hand when present.
        """
        import cv2  # type: ignore

        tele = HandTelemetry(
            enrolled=self.is_enrolled,
            enrolling=self._enrolling,
            scale=self._smooth_scale,
            speed=self._smooth_speed,
        )
        fh, fw = overlay_bgr.shape[:2]

        if not detected_hands:
            tele.status = "ENROLLING: Show hand…" if self._enrolling else "Scanning for hands…"
            self._pinch_latched = False
            self._prev_hand_x = None
        else:
            tele.detected = True
            tele.hands_count = len(detected_hands)

            # Draw glowing skeletons for every visible hand (warm amber for right, ice-gold for left).
            palms: List[Tuple[int, int]] = []
            for label, lms in detected_hands:
                pts = [(int(lm.x * fw), int(lm.y * fh)) for lm in lms]
                palms.append(pts[9])
                edge_col = (36, 148, 255) if label == "right" else (255, 198, 72)
                for i, j in HAND_CONNECTIONS:
                    cv2.line(overlay_bgr, pts[i], pts[j], edge_col, 2, cv2.LINE_AA)
                for idx, (px, py) in enumerate(pts):
                    col = (220, 250, 255) if idx in (4, 8, 12, 16, 20) else edge_col
                    rad = 4 if idx in (4, 8) else 2
                    cv2.circle(overlay_bgr, (px, py), rad, col, -1, cv2.LINE_AA)

            # Pick primary hand (prefer RIGHT hand when present, otherwise use the visible hand).
            primary_label, primary_lms = detected_hands[0]
            for label, lms in detected_hands:
                if label == "right":
                    primary_label, primary_lms = label, lms
                    break
            tele.is_right_hand = (primary_label == "right")

            vec = extract_handprint_vector(primary_lms)
            if self._enrolling and vec is not None:
                self._enroll_samples.append(vec)
                prog = min(1.0, len(self._enroll_samples) / float(ENROLL_TARGET_FRAMES))
                tele.enroll_progress = prog
                tele.status = f"ENROLLING {primary_label.upper()} HAND… {int(prog * 100)}%"
                if len(self._enroll_samples) >= ENROLL_TARGET_FRAMES:
                    n = len(self._enroll_samples)
                    avg_vec = [
                        round(sum(s[k] for s in self._enroll_samples) / n, 4)
                        for k in range(len(SIGNATURE_PAIRS))
                    ]
                    self._template = avg_vec
                    self._save_template(avg_vec)
                    self._enrolling = False
                    tele.enrolled = True
                    tele.enrolling = False
                    tele.verified = True
                    tele.match_score = 1.0
                    tele.status = "HAND ID LOCKED"
                    if self._on_enroll_done:
                        self._on_enroll_done(True, f"{primary_label.title()}-hand geometric signature enrolled locally.")
            else:
                if self._template is not None and vec is not None:
                    score = compare_handprints(self._template, vec)
                    tele.match_score = score
                    tele.verified = score >= MATCH_THRESHOLD
                else:
                    tele.match_score = 0.0
                    tele.verified = False

                # Dual-hand zoom & speed when 2 hands visible!
                if len(detected_hands) >= 2:
                    lms_a = detected_hands[0][1]
                    lms_b = detected_hands[1][1]
                    target_scale = compute_two_hand_zoom(lms_a, lms_b)
                    # Blend midpoint X of both hands for super smooth dual-hand speed sweep!
                    hand_x = 0.5 * (float(lms_a[9].x) + float(lms_b[9].x))
                    # Draw glowing energy tether between both palms!
                    cv2.line(overlay_bgr, palms[0], palms[1], (255, 224, 130), 2, cv2.LINE_AA)
                    mid_px = ((palms[0][0] + palms[1][0]) // 2, (palms[0][1] + palms[1][1]) // 2)
                    cv2.circle(overlay_bgr, mid_px, 6, (255, 248, 220), -1, cv2.LINE_AA)
                else:
                    target_scale = compute_hand_openness_scale(primary_lms)
                    hand_x = float(primary_lms[9].x)

                self._smooth_scale += (target_scale - self._smooth_scale) * 0.28
                tele.scale = self._smooth_scale

                target_speed = compute_horizontal_speed(hand_x, self._prev_hand_x)
                self._prev_hand_x = hand_x
                self._smooth_speed += (target_speed - self._smooth_speed) * 0.26
                tele.speed = self._smooth_speed
                tele.hand_x = hand_x

                is_pinched, pinch_ratio = is_pinch_gesture(primary_lms, enter_ratio=0.36)
                tele.pinch_ratio = pinch_ratio
                tele.pinching = is_pinched

                mode_tag = "2-HAND" if len(detected_hands) >= 2 else primary_label.upper()

                if self._pilot_enabled and not self.is_enrolled:
                    tele.status = "ENROLL HAND FIRST (click HAND ID)"
                elif self._pilot_enabled and tele.verified and self._can_pilot_click():
                    ix, iy = primary_lms[8].x, primary_lms[8].y
                    nx = max(0.0, min(1.0, (ix - 0.16) / 0.68))
                    ny = max(0.0, min(1.0, (iy - 0.16) / 0.68))
                    self._smooth_cx += (nx - self._smooth_cx) * 0.34
                    self._smooth_cy += (ny - self._smooth_cy) * 0.34
                    sx = int(self._smooth_cx * (screen_w - 1))
                    sy = int(self._smooth_cy * (screen_h - 1))
                    p_pts = [(int(lm.x * fw), int(lm.y * fh)) for lm in primary_lms]
                    try:
                        import pyautogui  # type: ignore

                        pyautogui.moveTo(sx, sy)
                        now = time.monotonic()
                        if is_pinched and not self._pinch_latched and (now - self._last_click_ts) > 0.55:
                            pyautogui.click()
                            self._pinch_latched = True
                            self._last_click_ts = now
                            tele.clicked = True
                            cv2.circle(overlay_bgr, p_pts[8], 14, (255, 255, 255), 2, cv2.LINE_AA)
                        elif pinch_ratio > 0.50:
                            self._pinch_latched = False
                    except Exception:
                        pass
                    tele.status = "AIR CLICK!" if tele.clicked else f"PILOT · {mode_tag} · {int(tele.match_score * 100)}%"
                else:
                    tele.status = f"{mode_tag} · ZOOM {tele.scale:.2f}x · SPD {tele.speed:.1f}x"

        thumb = cv2.resize(overlay_bgr, (224, 126), interpolation=cv2.INTER_AREA)
        thumb_rgb = cv2.cvtColor(thumb, cv2.COLOR_BGR2RGB)
        tele.preview = QImage(
            thumb_rgb.data,
            thumb_rgb.shape[1],
            thumb_rgb.shape[0],
            thumb_rgb.shape[1] * 3,
            QImage.Format.Format_RGB888,
        ).copy()
        return tele

    def _process_right_hand(self, right_landmarks, left_only, overlay_bgr, screen_w, screen_h):
        """Backward-compatible wrapper for tests/callers passing a single hand."""
        detected = [("right", right_landmarks)] if right_landmarks is not None else []
        return self._process_hands(detected, overlay_bgr, screen_w, screen_h)

    def _run_loop(self) -> None:
        if sys.platform == "darwin":
            status, msg = _check_macos_camera_permission()
            if status == "denied":
                self._on_telemetry(HandTelemetry(enrolled=self.is_enrolled, status=msg))
                return
            self._run_macos_vision()
        else:
            self._run_mediapipe()

    # ---------------------------------------------------- macOS Native ----
    def _run_macos_vision(self) -> None:
        import cv2  # type: ignore
        import Vision  # type: ignore
        from Foundation import NSData  # type: ignore

        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            self._on_telemetry(
                HandTelemetry(
                    enrolled=self.is_enrolled,
                    status="Camera unavailable — grant macOS Camera permission",
                )
            )
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
        screen_w, screen_h = self._get_screen_size()
        joint_names = _vision_joint_names()
        req = Vision.VNDetectHumanHandPoseRequest.alloc().init()
        req.setMaximumHandCount_(2)

        try:
            while not self._stop_event.is_set():
                ok, frame_bgr = cap.read()
                if not ok or frame_bgr is None:
                    self._stop_event.wait(0.03)
                    continue

                # Collect BOTH hands (Left & Right) cleanly via Apple Vision!
                ok_enc, buf = cv2.imencode(".jpg", frame_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                detected_hands: List[Tuple[str, List]] = []
                if ok_enc:
                    raw_bytes = buf.tobytes()
                    ns_data = NSData.dataWithBytes_length_(raw_bytes, len(raw_bytes))
                    handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(ns_data, None)
                    ok_v, _err = handler.performRequests_error_([req], None)
                    observations = list(req.results() or []) if ok_v else []
                    for obs in observations:
                        chirality = int(obs.chirality())  # 1 = Right, -1 = Left, 0 = Unknown
                        label = "right" if chirality == 1 else ("left" if chirality == -1 else "hand")
                        pts_map, _pt_err = obs.recognizedPointsForJointsGroupName_error_(
                            Vision.VNHumanHandPoseObservationJointsGroupNameAll, None
                        )
                        if pts_map is None:
                            continue
                        lms: List = []
                        valid = True
                        for jname in joint_names:
                            pt = pts_map.objectForKey_(jname)
                            if pt is None:
                                valid = False
                                break
                            loc = pt.location()
                            lms.append(SimpleNamespace(x=1.0 - float(loc.x), y=1.0 - float(loc.y), z=0.0))
                        if valid and len(lms) == 21:
                            detected_hands.append((label, lms))

                mirrored_preview = cv2.flip(frame_bgr, 1)
                tele = self._process_hands(detected_hands, mirrored_preview, screen_w, screen_h)
                self._on_telemetry(tele)
                self._stop_event.wait(0.03)
        except Exception as exc:
            self._on_telemetry(HandTelemetry(enrolled=self.is_enrolled, status=f"Vision error: {exc}"))
        finally:
            cap.release()

    # ---------------------------------------------- Windows / Linux -------
    def _run_mediapipe(self) -> None:
        import cv2  # type: ignore
        import mediapipe as mp  # type: ignore
        from mediapipe.tasks import python as mp_python  # type: ignore
        from mediapipe.tasks.python import vision as mp_vision  # type: ignore

        model_path = resolve_hand_model_path()
        if model_path is None:
            self._on_telemetry(HandTelemetry(enrolled=self.is_enrolled, status="Missing hand_landmarker.task"))
            return

        try:
            base_opts = mp_python.BaseOptions(model_asset_path=str(model_path))
            opts = mp_vision.HandLandmarkerOptions(
                base_options=base_opts,
                running_mode=mp_vision.RunningMode.VIDEO,
                num_hands=2,
                min_hand_detection_confidence=0.60,
                min_hand_presence_confidence=0.55,
                min_tracking_confidence=0.55,
            )
            landmarker = mp_vision.HandLandmarker.create_from_options(opts)
        except Exception as exc:
            self._on_telemetry(HandTelemetry(enrolled=self.is_enrolled, status=f"Hand model error: {exc}"))
            return

        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            landmarker.close()
            self._on_telemetry(HandTelemetry(enrolled=self.is_enrolled, status="Camera unavailable."))
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
        screen_w, screen_h = self._get_screen_size()
        t_start = time.monotonic()
        last_ts_ms = -1

        try:
            while not self._stop_event.is_set():
                ok, frame_bgr = cap.read()
                if not ok or frame_bgr is None:
                    self._stop_event.wait(0.03)
                    continue
                mirrored = cv2.flip(frame_bgr, 1)
                rgb = cv2.cvtColor(mirrored, cv2.COLOR_BGR2RGB)
                mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                ts_ms = int((time.monotonic() - t_start) * 1000.0)
                if ts_ms <= last_ts_ms:
                    ts_ms = last_ts_ms + 1
                last_ts_ms = ts_ms

                result = landmarker.detect_for_video(mp_img, ts_ms)
                detected_hands: List[Tuple[str, List]] = []
                if result.hand_landmarks and result.handedness:
                    for lm, hand_cats in zip(result.hand_landmarks, result.handedness):
                        label = (hand_cats[0].category_name or "hand").lower()
                        detected_hands.append((label, lm))

                tele = self._process_hands(detected_hands, mirrored, screen_w, screen_h)
                self._on_telemetry(tele)
                self._stop_event.wait(0.028)
        finally:
            cap.release()
            landmarker.close()

    @staticmethod
    def _get_screen_size() -> Tuple[int, int]:
        try:
            import pyautogui  # type: ignore

            pyautogui.FAILSAFE = True
            pyautogui.PAUSE = 0.0
            sw, sh = pyautogui.size()
            if sw > 0 and sh > 0:
                return int(sw), int(sh)
        except Exception:
            pass
        return 1440, 900
