import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BASE_DIR / "storage"
UPLOAD_DIR = STORAGE_DIR / "uploads"
OUTPUT_DIR = STORAGE_DIR / "outputs"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

MODEL_NAME = os.getenv("MODEL_NAME", "yolo11n.pt")
TRACKER_CONFIG = os.getenv("TRACKER_CONFIG", "bytetrack.yaml")
MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "100"))
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
MAX_DURATION_SEC = float(os.getenv("MAX_DURATION_SEC", "200"))
HYSTERESIS_MARGIN_PX = float(os.getenv("HYSTERESIS_MARGIN_PX", "12"))
COOLDOWN_FRAMES = int(os.getenv("COOLDOWN_FRAMES", "20"))
CONF_THRESHOLD = float(os.getenv("CONF_THRESHOLD", "0.35"))
