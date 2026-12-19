from pathlib import Path
import cv2
from app.config import MAX_DURATION_SEC, MAX_FILE_SIZE_BYTES
from app.schemas.job import VideoMetadata


class ValidationError(Exception):
    pass


def validate_video_file(file_path: Path, original_filename: str) -> VideoMetadata:
    if not original_filename.lower().endswith(".mp4"):
        raise ValidationError("Only .mp4 video files are supported.")

    size_bytes = file_path.stat().st_size
    if size_bytes == 0:
        raise ValidationError("Uploaded file is empty.")
    if size_bytes > MAX_FILE_SIZE_BYTES:
        mb = size_bytes / (1024 * 1024)
        raise ValidationError(
            f"File size ({mb:.2f} MB) exceeds the {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB limit."
        )

    cap = cv2.VideoCapture(str(file_path))
    if not cap.isOpened():
        raise ValidationError("Unable to open video file. It may be corrupted or unsupported.")

    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        duration_sec = frame_count / fps if fps > 0 else 0.0
    finally:
        cap.release()

    if width <= 0 or height <= 0 or frame_count <= 0:
        raise ValidationError("Video contains no readable frames.")

    if duration_sec > MAX_DURATION_SEC + 0.5:
        raise ValidationError(
            f"Video duration ({duration_sec:.1f}s) exceeds the {MAX_DURATION_SEC:.0f}s limit."
        )

    return VideoMetadata(
        width=width,
        height=height,
        fps=round(fps, 2),
        frame_count=frame_count,
        duration_sec=round(duration_sec, 2),
        size_mb=round(size_bytes / (1024 * 1024), 2),
    )
