import os
import platform
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import cv2

from app.config import (
    CONF_THRESHOLD,
    COOLDOWN_FRAMES,
    MODEL_NAME,
    OUTPUT_DIR,
    TRACKER_CONFIG,
)
from app.schemas.job import JobStatusResponse, LineConfig, VideoMetadata
from app.services.crossing_engine import MultiLineCounter, normalize_line_config
from app.services.video_renderer import draw_annotations, transcode_to_h264
from app.utils.geometry import bottom_center


def _detect_environment() -> str:
    custom = os.getenv("APP_ENVIRONMENT")
    if custom:
        return custom
    device = "CPU"
    try:
        import torch

        if torch.cuda.is_available():
            device = f"GPU ({torch.cuda.get_device_name(0)})"
    except Exception:
        pass
    cpu_count = os.cpu_count() or 1
    return (
        f"{platform.system()} {platform.release()} "
        f"({platform.machine()}, {cpu_count} vCPU, {device})"
    )


def _reset_tracker(model) -> None:
    """Clear Ultralytics ByteTrack state so every job starts from a clean slate."""
    predictor = getattr(model, "predictor", None)
    if predictor is not None:
        trackers = getattr(predictor, "trackers", None) or []
        for tracker in trackers:
            if hasattr(tracker, "reset"):
                tracker.reset()
        model.predictor = None


def _prepare_lines(lines_or_cfg: Union[LineConfig, List[LineConfig]]) -> List[LineConfig]:
    raw_items = lines_or_cfg if isinstance(lines_or_cfg, list) else [lines_or_cfg]
    return [normalize_line_config(item, idx) for idx, item in enumerate(raw_items)]


class JobManager:
    def __init__(self) -> None:
        self._jobs: Dict[str, JobStatusResponse] = {}
        self._job_lines: Dict[str, List[LineConfig]] = {}
        self._lock = threading.Lock()
        self._model = None
        self._inference_lock = threading.Lock()

    def _get_model(self):
        if self._model is None:
            from ultralytics import YOLO

            self._model = YOLO(MODEL_NAME)
        return self._model

    def create_job(
        self,
        video_path: Path,
        lines_or_cfg: Union[LineConfig, List[LineConfig]],
        video_meta: VideoMetadata,
    ) -> str:
        normalized_lines = _prepare_lines(lines_or_cfg)
        job_id = video_path.stem

        status = JobStatusResponse(
            job_id=job_id,
            status="queued",
            progress=0.0,
            message="Queued for processing",
            in_count=0,
            out_count=0,
            counts_by_line={},
            events=[],
            line_config=normalized_lines[0] if normalized_lines else None,
            lines=normalized_lines,
            video_meta=video_meta,
            environment=os.getenv("APP_ENVIRONMENT", platform.system()),
        )
        with self._lock:
            self._jobs[job_id] = status
            self._job_lines[job_id] = normalized_lines

        worker = threading.Thread(
            target=self._process_job,
            args=(job_id, video_path, normalized_lines, video_meta),
            daemon=True,
        )
        worker.start()
        return job_id

    def get_job(self, job_id: str) -> Optional[JobStatusResponse]:
        with self._lock:
            return self._jobs.get(job_id)

    def delete_job(self, job_id: str) -> None:
        with self._lock:
            self._jobs.pop(job_id, None)
            self._job_lines.pop(job_id, None)
        output_path = OUTPUT_DIR / f"{job_id}.mp4"
        output_path.unlink(missing_ok=True)

    def _process_job(
        self,
        job_id: str,
        video_path: Path,
        lines: List[LineConfig],
        video_meta: VideoMetadata,
    ) -> None:
        start_ts = time.perf_counter()
        cap = cv2.VideoCapture(str(video_path))
        raw_out = OUTPUT_DIR / f"{job_id}_raw.mp4"
        final_out = OUTPUT_DIR / f"{job_id}.mp4"
        writer: Optional[cv2.VideoWriter] = None

        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                cap.release()
                return
            job.status = "processing"
            job.message = "Loading YOLO + ByteTrack model..."

        try:
            if not cap.isOpened():
                raise RuntimeError(f"Failed to open video: {video_path}")

            fps = float(cap.get(cv2.CAP_PROP_FPS) or video_meta.fps or 25.0)
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or video_meta.width or 1280)
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or video_meta.height or 720)
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or video_meta.frame_count or 0)

            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            writer = cv2.VideoWriter(str(raw_out), fourcc, fps, (width, height))
            if not writer.isOpened():
                raise RuntimeError("Failed to initialize VideoWriter.")

            with self._inference_lock:
                model = self._get_model()
                _reset_tracker(model)
                env_info = _detect_environment()
                with self._lock:
                    if job_id in self._jobs:
                        self._jobs[job_id].environment = env_info
                counter = MultiLineCounter(lines=lines, cooldown_frames=COOLDOWN_FRAMES)

                frame_idx = 0
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break

                    results = model.track(
                        frame,
                        persist=True,
                        classes=[0],
                        conf=CONF_THRESHOLD,
                        tracker=TRACKER_CONFIG,
                        verbose=False,
                    )

                    detections: List[Tuple[int, float, float, float, float, float]] = []
                    if results and results[0].boxes is not None and results[0].boxes.id is not None:
                        boxes = results[0].boxes
                        xyxy = boxes.xyxy.cpu().numpy()
                        ids = boxes.id.cpu().numpy().astype(int)
                        confs = (
                            boxes.conf.cpu().numpy()
                            if boxes.conf is not None
                            else [1.0] * len(ids)
                        )

                        for box, track_id, conf in zip(xyxy, ids, confs):
                            x1, y1, x2, y2 = float(box[0]), float(box[1]), float(box[2]), float(box[3])
                            conf_val = float(conf)
                            detections.append((int(track_id), x1, y1, x2, y2, conf_val))
                            cx, cy = bottom_center(x1, y1, x2, y2)
                            counter.update(int(track_id), cx, cy, frame_idx, fps)

                    counts_summary = counter.counts_by_line()
                    annotated = draw_annotations(
                        frame=frame,
                        detections=detections,
                        lines=lines,
                        in_count=counter.in_count,
                        out_count=counter.out_count,
                        counts_by_line=counts_summary,
                    )
                    writer.write(annotated)

                    frame_idx += 1
                    if frame_idx % 10 == 0 or (total_frames > 0 and frame_idx >= total_frames):
                        pct = (
                            min(95.0, round((frame_idx / total_frames) * 95.0, 1))
                            if total_frames > 0
                            else 50.0
                        )
                        with self._lock:
                            if job_id in self._jobs:
                                self._jobs[job_id].progress = pct
                                self._jobs[job_id].message = f"Processing frame {frame_idx}..."
                                self._jobs[job_id].in_count = counter.in_count
                                self._jobs[job_id].out_count = counter.out_count
                                self._jobs[job_id].counts_by_line = counts_summary
                                self._jobs[job_id].events = list(counter.events)

                _reset_tracker(model)

            writer.release()
            writer = None
            cap.release()
            cap = None

            with self._lock:
                if job_id in self._jobs:
                    self._jobs[job_id].progress = 97.0
                    self._jobs[job_id].message = "Transcoding MP4 for browser playback..."

            transcode_to_h264(raw_out, final_out)

            with self._lock:
                if job_id in self._jobs:
                    job_ref = self._jobs[job_id]
                    job_ref.in_count = counter.in_count
                    job_ref.out_count = counter.out_count
                    job_ref.counts_by_line = counter.counts_by_line()
                    job_ref.events = list(counter.events)
                    job_ref.output_video_url = f"/api/jobs/{job_id}/video"
                    job_ref.processing_time_sec = round(time.perf_counter() - start_ts, 2)
                    job_ref.progress = 100.0
                    job_ref.status = "completed"
                    job_ref.message = "Completed"
        except Exception as exc:
            with self._lock:
                if job_id in self._jobs:
                    self._jobs[job_id].status = "failed"
                    self._jobs[job_id].error = str(exc)
                    self._jobs[job_id].message = str(exc)
        finally:
            if writer is not None:
                writer.release()
            if cap is not None:
                cap.release()
            raw_out.unlink(missing_ok=True)
            video_path.unlink(missing_ok=True)


job_manager = JobManager()