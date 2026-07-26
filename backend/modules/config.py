# -----------------------------
# YOLO configuration
# -----------------------------

MODEL_PATH = "ambulance_brain.pt"

# Increase this value to reduce weak false detections.
# Reduce it to 0.65 if the real ambulance is missed.
YOLO_CONFIDENCE = 0.70


# -----------------------------
# Visual detection confirmation
# -----------------------------

DETECTION_CONFIRM_FRAMES = 6
DETECTION_RELEASE_FRAMES = 20

MIN_BOX_AREA_RATIO = 0.003
MAX_BOX_AREA_RATIO = 0.55


# -----------------------------
# Performance configuration
# -----------------------------

FRAME_SKIP = 3
MISS_FRAME_LIMIT = 5


# -----------------------------
# Emergency authorization mode
# -----------------------------

# Available values:
# "VISUAL_ONLY"
# "VISUAL_AND_SIREN"
AUTHORIZATION_MODE = "VISUAL_AND_SIREN"


# -----------------------------
# Siren detector configuration
# -----------------------------

SIREN_SAMPLE_RATE = 44100
SIREN_BLOCK_SIZE = 2048

SIREN_MIN_FREQUENCY = 650
SIREN_MAX_FREQUENCY = 1800

# Raise this value when normal room sound triggers detection.
# Lower it slightly when a siren played from a phone is not detected.
SIREN_RMS_THRESHOLD = 0.015

# Minimum percentage of sound energy that must lie in the siren band.
SIREN_BAND_RATIO_THRESHOLD = 0.35

SIREN_CONFIRM_CHUNKS = 4
SIREN_RELEASE_CHUNKS = 12
SIREN_HOLD_SECONDS = 1.5

# Leave as None to use the default Windows microphone.
SIREN_INPUT_DEVICE = None


# -----------------------------
# Traffic signal timings
# -----------------------------

COUNTDOWN_TIME = 5

YELLOW_SIGNAL_TIME = 3
ALL_RED_TIME = 2

VOICE_WARNING_TIME = 5

YELLOW_DURATION = 3
ALL_RED_DURATION = 2

EMERGENCY_GREEN_TIME = 10