import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union
import cv2
import numpy as np
from app.schemas.job import LineConfig, LineCountSummary
from app.services.crossing_engine import normalize_line_config
from app.utils.geometry import bottom_center, line_normal_unit


def draw_annotations(
    frame: np.ndarray,
    detections: List[Tuple[int, float, float, float, float, float]],
    lines: Union[LineConfig, Sequence[Union[LineConfig, dict, tuple]]],
    in_count: int,
    out_count: int,
    counts_by_line: Optional[Dict[str, LineCountSummary]] = None,
) -> np.ndarray:
    annotated = frame.copy()

    if isinstance(lines, LineConfig):
        raw_lines = [lines]
    elif isinstance(lines, (list, tuple)) and lines and not isinstance(lines[0], (int, float)):
        raw_lines = list(lines)
    else:
        raw_lines = [lines]  # type: ignore[list-item]

    normalized_lines = [normalize_line_config(item, idx) for idx, item in enumerate(raw_lines)]

    for idx, line in enumerate(normalized_lines):
        p1 = (int(line.x1), int(line.y1))
        p2 = (int(line.x2), int(line.y2))
        cv2.line(annotated, p1, p2, (0, 215, 255), 3)

        mid_x = int((line.x1 + line.x2) / 2)
        mid_y = int((line.y1 + line.y2) / 2)
        nx, ny = line_normal_unit(line.x1, line.y1, line.x2, line.y2)
        if line.in_side == "negative":
            nx, ny = -nx, -ny
        arrow_end = (int(mid_x + nx * 42), int(mid_y + ny * 42))
        cv2.arrowedLine(
            annotated, (mid_x, mid_y), arrow_end, (0, 255, 120), 3, tipLength=0.35
        )
        label = line.name or f"Door {idx + 1}"
        cv2.putText(
            annotated,
            f"IN ({label})",
            (arrow_end[0] + 6, arrow_end[1] + 6),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 120),
            2,
        )

    for track_id, x1, y1, x2, y2, _conf in detections:
        cv2.rectangle(
            annotated, (int(x1), int(y1)), (int(x2), int(y2)), (255, 180, 0), 2
        )
        cx, cy = bottom_center(x1, y1, x2, y2)
        cv2.circle(annotated, (int(cx), int(cy)), 4, (0, 0, 255), -1)
        cv2.putText(
            annotated,
            f"ID {track_id}",
            (int(x1), max(20, int(y1) - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (255, 255, 255),
            2,
        )

    hud_height = 86 + (24 * len(counts_by_line) if counts_by_line else 0)
    cv2.rectangle(annotated, (12, 12), (320, hud_height), (20, 24, 32), -1)
    cv2.putText(
        annotated, f"IN:  {in_count}", (24, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 255, 120), 2
    )
    cv2.putText(
        annotated, f"OUT: {out_count}", (24, 74), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (80, 140, 255), 2
    )

    if counts_by_line:
        y = 102
        for line in normalized_lines:
            stats = counts_by_line.get(line.id)
            if stats:
                cv2.putText(
                    annotated,
                    f"{stats.name}: IN {stats.in_count} | OUT {stats.out_count}",
                    (24, y),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (255, 255, 255),
                    2,
                )
                y += 24
    return annotated


def transcode_to_h264(raw_path: Path, final_path: Path) -> Path:
    """Uses ffmpeg to produce a browser-compatible H.264 MP4 when available."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raw_path.replace(final_path)
        return final_path

    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(raw_path),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(final_path),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if proc.returncode == 0 and final_path.exists():
        raw_path.unlink(missing_ok=True)
        return final_path

    raw_path.replace(final_path)
    return final_path