from flask import Flask, render_template, Response, jsonify, request, send_file
import cv2
import os
import threading
import time
from datetime import datetime

from vehicle_ambulance_detector import detect_from_frame
from traffic_controller import TrafficController, INTERSECTION_ZONE

from modules.config import (
    AUTHORIZATION_MODE,
    SIREN_SAMPLE_RATE,
    SIREN_BLOCK_SIZE,
    SIREN_MIN_FREQUENCY,
    SIREN_MAX_FREQUENCY,
    SIREN_RMS_THRESHOLD,
    SIREN_BAND_RATIO_THRESHOLD,
    SIREN_CONFIRM_CHUNKS,
    SIREN_RELEASE_CHUNKS,
    SIREN_HOLD_SECONDS,
    SIREN_INPUT_DEVICE,
)
from modules.siren_detector import SirenDetector
from modules.event_logger import EventLogger


BASE_DIR = os.path.abspath(os.path.dirname(__file__))

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "..", "templates"),
    static_folder=os.path.join(BASE_DIR, "..", "static")
)


# ---------------------------------------------------------
# Camera
# ---------------------------------------------------------

camera = cv2.VideoCapture(0)

if not camera.isOpened():
    raise RuntimeError("Cannot open webcam")


# ---------------------------------------------------------
# Siren detector
# ---------------------------------------------------------

siren_detector = SirenDetector(
    sample_rate=SIREN_SAMPLE_RATE,
    block_size=SIREN_BLOCK_SIZE,
    min_frequency=SIREN_MIN_FREQUENCY,
    max_frequency=SIREN_MAX_FREQUENCY,
    rms_threshold=SIREN_RMS_THRESHOLD,
    band_ratio_threshold=SIREN_BAND_RATIO_THRESHOLD,
    confirm_chunks=SIREN_CONFIRM_CHUNKS,
    release_chunks=SIREN_RELEASE_CHUNKS,
    hold_seconds=SIREN_HOLD_SECONDS,
    input_device=SIREN_INPUT_DEVICE,
)


# ---------------------------------------------------------
# Event logger
# ---------------------------------------------------------

event_logger = EventLogger()


# ---------------------------------------------------------
# Shared application state
# ---------------------------------------------------------

VALID_AUTHORIZATION_MODES = {
    "VISUAL_ONLY",
    "VISUAL_AND_SIREN",
}

authorization_mode = (
    AUTHORIZATION_MODE
    if AUTHORIZATION_MODE in VALID_AUTHORIZATION_MODES
    else "VISUAL_AND_SIREN"
)

lock = threading.Lock()
latest_frame = None
controller = TrafficController()

previous_mode = controller.get_status()["mode"]
visual_detected_at = None

status_snapshot = {
    "ambulance": False,
    "visual_detected": False,
    "siren_detected": False,
    "emergency_authorized": False,
    "authorization_mode": authorization_mode,
    "authorization_status": "WAITING_FOR_VISUAL",

    "lane": "None",
    "mode": "NORMAL",

    "signals": {
        "NORTH": "RED",
        "SOUTH": "RED",
        "EAST": "RED",
        "WEST": "RED"
    },

    "emergency_lane": None,
    "buzzer": False,
    "intersection_clear": True,

    "microphone_running": False,
    "microphone_error": "",
    "siren_confidence": 0.0,
    "siren_peak_frequency": 0.0,
    "siren_rms": 0.0,
    "siren_band_ratio": 0.0,

    "voice_active": False,
    "voice_key": "",
    "voice_message": "",
    "voice_status": "Voice announcement system ready",

    "current_event_id": None,
    "event_status": "IDLE",
}


# ---------------------------------------------------------
# Intersection checking and drawing
# ---------------------------------------------------------

def check_intersection_clear(frame_shape, all_bboxes):
    height, width = frame_shape[:2]

    zone_x1 = int(INTERSECTION_ZONE["x1"] * width)
    zone_x2 = int(INTERSECTION_ZONE["x2"] * width)
    zone_y1 = int(INTERSECTION_ZONE["y1"] * height)
    zone_y2 = int(INTERSECTION_ZONE["y2"] * height)

    for box_x1, box_y1, box_x2, box_y2 in all_bboxes:
        overlaps = (
            box_x2 > zone_x1
            and box_x1 < zone_x2
            and box_y2 > zone_y1
            and box_y1 < zone_y2
        )

        if overlaps:
            return False

    return True


def draw_intersection_zone(frame, clear):
    height, width = frame.shape[:2]

    zone_x1 = int(INTERSECTION_ZONE["x1"] * width)
    zone_x2 = int(INTERSECTION_ZONE["x2"] * width)
    zone_y1 = int(INTERSECTION_ZONE["y1"] * height)
    zone_y2 = int(INTERSECTION_ZONE["y2"] * height)

    color = (0, 255, 0) if clear else (0, 0, 255)
    label = "ZONE: CLEAR" if clear else "ZONE: OCCUPIED"

    cv2.rectangle(
        frame,
        (zone_x1, zone_y1),
        (zone_x2, zone_y2),
        color,
        2
    )

    cv2.putText(
        frame,
        label,
        (zone_x1 + 5, zone_y1 + 22),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.52,
        color,
        2
    )

    return frame


# ---------------------------------------------------------
# Authorization
# ---------------------------------------------------------

def build_authorization_status(
    visual_detected,
    siren_detected,
    current_authorization_mode
):
    if not visual_detected:
        return False, "WAITING_FOR_VISUAL"

    if current_authorization_mode == "VISUAL_ONLY":
        return True, "GRANTED_VISUAL_ONLY"

    if siren_detected:
        return True, "GRANTED"

    return False, "WAITING_FOR_SIREN"


# ---------------------------------------------------------
# Voice announcement messages
# ---------------------------------------------------------

def build_voice_payload(
    mode,
    detected_lane,
    emergency_lane,
    intersection_clear
):
    """
    Return both English and Hindi public-address messages.
    """

    lane = emergency_lane or detected_lane
    lane_text = lane if lane else "approaching"

    lane_hindi = {
        "NORTH": "उत्तर",
        "SOUTH": "दक्षिण",
        "EAST": "पूर्व",
        "WEST": "पश्चिम",
    }.get(lane, "संबंधित")

    default_payload = {
        "voice_active": False,
        "voice_key": "",
        "voice_message": "",
        "voice_message_en": "",
        "voice_message_hi": "",
        "voice_status": "Voice announcement system ready"
    }

    if mode == "ALL_RED_CLEARING":
        english_message = (
            f"Attention. An ambulance is approaching from the "
            f"{lane_text.lower()} side. All vehicles must stop "
            "and keep the intersection clear."
        )

        hindi_message = (
            f"सावधान। {lane_hindi} दिशा से एम्बुलेंस आ रही है। "
            "सभी वाहन रुकें और चौराहा खाली रखें।"
        )

        return {
            "voice_active": True,
            "voice_key": f"ALL_RED_CLEARING:{lane_text}",
            "voice_message": english_message,
            "voice_message_en": english_message,
            "voice_message_hi": hindi_message,
            "voice_status": (
                f"Announcing all-stop instruction for {lane_text}"
            )
        }

    if mode == "INTERSECTION_CHECK" and not intersection_clear:
        english_message = (
            "The intersection is occupied. All vehicles must "
            "remain stopped until the junction is clear."
        )

        hindi_message = (
            "चौराहा व्यस्त है। चौराहा खाली होने तक "
            "सभी वाहन रुके रहें।"
        )

        return {
            "voice_active": True,
            "voice_key": f"INTERSECTION_BLOCKED:{lane_text}",
            "voice_message": english_message,
            "voice_message_en": english_message,
            "voice_message_hi": hindi_message,
            "voice_status": (
                "Announcing intersection-clearance instruction"
            )
        }

    if mode == "AMBULANCE_GREEN":
        english_message = (
            f"The emergency corridor is now active for the "
            f"{lane_text.lower()} approach. All other traffic "
            "must remain stopped and give way to the ambulance."
        )

        hindi_message = (
            f"{lane_hindi} दिशा के लिए आपातकालीन ग्रीन कॉरिडोर "
            "सक्रिय है। अन्य सभी वाहन रुके रहें और "
            "एम्बुलेंस को रास्ता दें।"
        )

        return {
            "voice_active": True,
            "voice_key": f"AMBULANCE_GREEN:{lane_text}",
            "voice_message": english_message,
            "voice_message_en": english_message,
            "voice_message_hi": hindi_message,
            "voice_status": (
                f"Announcing active {lane_text} emergency corridor"
            )
        }

    if mode == "AMBULANCE_EXIT":
        return {
            "voice_active": False,
            "voice_key": "",
            "voice_message": "",
            "voice_message_en": "",
            "voice_message_hi": "",
            "voice_status": "Ambulance is clearing the junction"
        }

    if mode == "RESUME_CLEAR":
        english_message = (
            "The ambulance has cleared the junction. Normal "
            "traffic signal operation will resume shortly. "
            "Please follow the traffic lights."
        )

        hindi_message = (
            "एम्बुलेंस चौराहा पार कर चुकी है। सामान्य यातायात "
            "संकेत शीघ्र शुरू होंगे। कृपया ट्रैफिक सिग्नल का "
            "पालन करें।"
        )

        return {
            "voice_active": True,
            "voice_key": "RESUME_CLEAR",
            "voice_message": english_message,
            "voice_message_en": english_message,
            "voice_message_hi": hindi_message,
            "voice_status": (
                "Announcing return to normal traffic operation"
            )
        }

    return default_payload


# ---------------------------------------------------------
# Event transition logging
# ---------------------------------------------------------

def process_event_transition(
    old_mode,
    new_mode,
    lane,
    visual_detected,
    siren_status,
    current_authorization_mode,
    first_visual_detection_time
):
    if old_mode == new_mode:
        return

    if new_mode == "ALL_RED_CLEARING":
        event_id = event_logger.start_event(
            lane=lane,
            visual_confirmed=visual_detected,
            siren_detected=siren_status["detected"],
            siren_confidence=siren_status["confidence"],
            authorization_mode=current_authorization_mode,
            detected_at=first_visual_detection_time,
        )

        print(f"Event started: {event_id}")

    elif new_mode == "AMBULANCE_GREEN":
        event_logger.mark_green()
        print("Event updated: green corridor active")

    elif new_mode == "AMBULANCE_EXIT":
        event_logger.mark_exit()
        print("Event updated: ambulance exit detected")

    elif (
        new_mode == "NORMAL"
        and old_mode == "RESUME_CLEAR"
    ):
        completed_event = event_logger.complete_event(
            status="COMPLETED"
        )

        if completed_event:
            print(
                "Event completed:",
                completed_event["event_id"]
            )


# ---------------------------------------------------------
# Detection thread
# ---------------------------------------------------------

def detection_loop():
    global latest_frame
    global status_snapshot
    global previous_mode
    global visual_detected_at

    while True:
        success, frame = camera.read()

        if not success:
            time.sleep(0.02)
            continue

        frame = cv2.resize(frame, (640, 480))

        try:
            result = detect_from_frame(frame)

            if len(result) == 4:
                processed_frame, visual_detected, lane, all_bboxes = result
            else:
                processed_frame, visual_detected, lane = result
                all_bboxes = []

        except Exception as error:
            print("Detection error:", error)
            time.sleep(0.02)
            continue

        if visual_detected and visual_detected_at is None:
            visual_detected_at = datetime.now()

        intersection_clear = check_intersection_clear(
            frame.shape,
            all_bboxes
        )

        processed_frame = draw_intersection_zone(
            processed_frame,
            intersection_clear
        )

        siren_status = siren_detector.get_status()

        with lock:
            current_authorization_mode = authorization_mode

            (
                emergency_authorized,
                authorization_status
            ) = build_authorization_status(
                visual_detected=visual_detected,
                siren_detected=siren_status["detected"],
                current_authorization_mode=current_authorization_mode
            )

            controller.update(
                emergency_authorized,
                lane if emergency_authorized else None,
                intersection_clear
            )

            controller_status = controller.get_status()
            current_mode = controller_status["mode"]

            process_event_transition(
                old_mode=previous_mode,
                new_mode=current_mode,
                lane=(
                    controller_status["emergency_lane"]
                    or lane
                ),
                visual_detected=visual_detected,
                siren_status=siren_status,
                current_authorization_mode=current_authorization_mode,
                first_visual_detection_time=visual_detected_at,
            )

            previous_mode = current_mode

            if (
                current_mode == "NORMAL"
                and not visual_detected
            ):
                visual_detected_at = None

            voice_payload = build_voice_payload(
                mode=current_mode,
                detected_lane=lane,
                emergency_lane=controller_status["emergency_lane"],
                intersection_clear=intersection_clear
            )

            current_event = event_logger.get_current_event()

            latest_frame = processed_frame

            status_snapshot = {
                "ambulance": visual_detected,
                "visual_detected": visual_detected,
                "siren_detected": siren_status["detected"],
                "emergency_authorized": emergency_authorized,
                "authorization_mode": current_authorization_mode,
                "authorization_status": authorization_status,

                "lane": lane if lane else "None",
                "mode": current_mode,
                "signals": controller_status["signals"],
                "emergency_lane": controller_status["emergency_lane"],
                "buzzer": controller_status["buzzer"],
                "intersection_clear": intersection_clear,

                "microphone_running": siren_status["running"],
                "microphone_error": siren_status["error"],
                "siren_confidence": siren_status["confidence"],
                "siren_peak_frequency": siren_status["peak_frequency"],
                "siren_rms": siren_status["rms"],
                "siren_band_ratio": siren_status["band_ratio"],

                "current_event_id": (
                    current_event["event_id"]
                    if current_event
                    else None
                ),
                "event_status": (
                    current_event["status"]
                    if current_event
                    else "IDLE"
                ),

                **voice_payload
            }


# ---------------------------------------------------------
# MJPEG streaming
# ---------------------------------------------------------

def generate_frames():
    while True:
        with lock:
            frame = (
                None
                if latest_frame is None
                else latest_frame.copy()
            )

        if frame is None:
            time.sleep(0.02)
            continue

        success, buffer = cv2.imencode(".jpg", frame)

        if not success:
            continue

        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n"
            + buffer.tobytes()
            + b"\r\n"
        )


# ---------------------------------------------------------
# Flask routes
# ---------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/video_feed")
def video_feed():
    return Response(
        generate_frames(),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )


@app.route("/status")
def status():
    with lock:
        return jsonify(status_snapshot)


@app.route("/events")
def events():
    try:
        limit = int(request.args.get("limit", 20))
    except (TypeError, ValueError):
        limit = 20

    return jsonify({
        "events": event_logger.get_recent_events(limit)
    })




@app.route("/analytics")
def analytics():
    return jsonify(
        event_logger.get_analytics(recent_limit=8)
    )


@app.route("/download_events")
def download_events():
    return send_file(
        event_logger.csv_path,
        mimetype="text/csv",
        as_attachment=True,
        download_name="neuroflow_emergency_events.csv"
    )


@app.route("/authorization_mode", methods=["POST"])
def set_authorization_mode():
    global authorization_mode

    payload = request.get_json(silent=True) or {}
    requested_mode = str(
        payload.get("mode", "")
    ).strip().upper()

    if requested_mode not in VALID_AUTHORIZATION_MODES:
        return jsonify({
            "ok": False,
            "error": (
                "Mode must be VISUAL_ONLY "
                "or VISUAL_AND_SIREN"
            )
        }), 400

    with lock:
        if controller.get_status()["mode"] != "NORMAL":
            return jsonify({
                "ok": False,
                "error": (
                    "Authorization mode cannot be changed "
                    "during an active emergency."
                )
            }), 409

        authorization_mode = requested_mode

    return jsonify({
        "ok": True,
        "mode": requested_mode
    })


# ---------------------------------------------------------
# Start application
# ---------------------------------------------------------

if __name__ == "__main__":
    print("Smart Traffic System Running...")

    microphone_started = siren_detector.start()

    if microphone_started:
        print("Microphone siren detector running.")
    else:
        print(
            "Microphone siren detector could not start:",
            siren_detector.get_status()["error"]
        )

    detection_thread = threading.Thread(
        target=detection_loop,
        daemon=True
    )

    detection_thread.start()

    try:
        app.run(
            host="0.0.0.0",
            port=5000,
            debug=True,
            use_reloader=False
        )
    finally:
        event_logger.abort_event(
            status="APPLICATION_STOPPED"
        )
        siren_detector.stop()
        camera.release()