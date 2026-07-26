import cv2

from modules.config import (
    MODEL_PATH,
    YOLO_CONFIDENCE,
    DETECTION_CONFIRM_FRAMES,
    DETECTION_RELEASE_FRAMES,
    MIN_BOX_AREA_RATIO,
    MAX_BOX_AREA_RATIO,
)
from modules.detector import AmbulanceDetector
from modules.tracker import AmbulanceTracker
from modules.zone_detector import ZoneDetector


# ---------------------------------------
# Module objects
# ---------------------------------------

detector = AmbulanceDetector(
    model_path=MODEL_PATH,
    confidence=YOLO_CONFIDENCE
)

tracker = AmbulanceTracker()
zone_detector = ZoneDetector()


# ---------------------------------------
# Detection confirmation state
# ---------------------------------------

confirmation_count = 0
missing_count = 0

emergency_confirmed = False
active_lane = None


VALID_LANES = {
    "NORTH",
    "SOUTH",
    "EAST",
    "WEST",
}


def detect_from_frame(frame):
    """
    Detects, verifies and tracks an ambulance.

    Returns:
        processed_frame
        confirmed_detection
        locked_approach_lane
        accepted_bounding_boxes
    """

    global confirmation_count
    global missing_count
    global emergency_confirmed
    global active_lane

    frame_height, frame_width = frame.shape[:2]
    frame_area = frame_width * frame_height

    best_box = None
    best_confidence = 0.0
    accepted_boxes = []

    # ---------------------------------------
    # YOLO detection
    # ---------------------------------------

    results = detector.detect(frame)

    for result in results:
        for box in result.boxes:
            confidence = float(box.conf[0])

            if confidence < YOLO_CONFIDENCE:
                continue

            x1, y1, x2, y2 = map(int, box.xyxy[0])

            box_width = max(0, x2 - x1)
            box_height = max(0, y2 - y1)
            box_area = box_width * box_height

            area_ratio = box_area / frame_area

            # Ignore very small noise and very large body-sized detections.
            if area_ratio < MIN_BOX_AREA_RATIO:
                continue

            if area_ratio > MAX_BOX_AREA_RATIO:
                continue

            current_box = (x1, y1, x2, y2)
            accepted_boxes.append(current_box)

            if confidence > best_confidence:
                best_confidence = confidence
                best_box = current_box

    raw_detection = best_box is not None

    # Tracker is used for the visual tracking ID.
    track_id, _ = tracker.update(best_box)

    # ---------------------------------------
    # Confirmation and release logic
    # ---------------------------------------

    if raw_detection:
        missing_count = 0

        if not emergency_confirmed:
            confirmation_count += 1

            if confirmation_count >= DETECTION_CONFIRM_FRAMES:
                detected_lane = zone_detector.update(
                    best_box,
                    frame_width,
                    frame_height
                )

                # Start emergency mode only when a valid road is known.
                if detected_lane in VALID_LANES:
                    active_lane = detected_lane
                    emergency_confirmed = True

        else:
            # Keep the original approach lane locked.
            locked_lane = zone_detector.update(
                best_box,
                frame_width,
                frame_height
            )

            if locked_lane in VALID_LANES:
                active_lane = locked_lane

    else:
        confirmation_count = 0
        missing_count += 1

        # Inform ZoneDetector that the ambulance is temporarily missing.
        locked_lane = zone_detector.update(
            None,
            frame_width,
            frame_height
        )

        if emergency_confirmed and locked_lane in VALID_LANES:
            active_lane = locked_lane

        if missing_count >= DETECTION_RELEASE_FRAMES:
            emergency_confirmed = False
            active_lane = None
            missing_count = DETECTION_RELEASE_FRAMES

    detected = emergency_confirmed
    lane = active_lane if emergency_confirmed else None

    # ---------------------------------------
    # Draw road zones
    # ---------------------------------------

    frame = zone_detector.draw(frame)

    # ---------------------------------------
    # Draw current YOLO detection
    # ---------------------------------------

    if best_box is not None:
        x1, y1, x2, y2 = best_box

        if emergency_confirmed:
            color = (0, 255, 0)
            label = (
                f"AMBULANCE CONFIRMED | "
                f"ID:{track_id} | "
                f"{lane} | "
                f"{best_confidence * 100:.0f}%"
            )
        else:
            color = (0, 165, 255)
            progress = min(
                confirmation_count,
                DETECTION_CONFIRM_FRAMES
            )

            label = (
                f"VERIFYING AMBULANCE "
                f"{progress}/{DETECTION_CONFIRM_FRAMES} | "
                f"{best_confidence * 100:.0f}%"
            )

        cv2.rectangle(
            frame,
            (x1, y1),
            (x2, y2),
            color,
            3
        )

        text_y = max(30, y1 - 12)

        cv2.putText(
            frame,
            label,
            (x1, text_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            color,
            2
        )

    return frame, detected, lane, accepted_boxes