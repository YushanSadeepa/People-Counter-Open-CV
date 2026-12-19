from typing import List, Tuple
import numpy as np
from ultralytics import YOLO
from app.config import CONF_THRESHOLD, MODEL_NAME, TRACKER_CONFIG


class PersonDetectorTracker:
    """Wraps pretrained YOLO + ByteTrack for person-only detection and tracking."""

    def __init__(self, model_name: str = MODEL_NAME, tracker_cfg: str = TRACKER_CONFIG):
        self.model = YOLO(model_name)
        self.tracker_cfg = tracker_cfg

    def track_frame(
        self, frame: np.ndarray
    ) -> List[Tuple[int, float, float, float, float, float]]:
        """
        Returns list of (track_id, x1, y1, x2, y2, conf) for detected persons (class 0).
        """
        results = self.model.track(
            frame,
            persist=True,
            classes=[0],
            conf=CONF_THRESHOLD,
            tracker=self.tracker_cfg,
            verbose=False,
        )
        detections: List[Tuple[int, float, float, float, float, float]] = []
        if not results or results[0].boxes is None:
            return detections

        boxes = results[0].boxes
        if boxes.id is None:
            return detections

        xyxy = boxes.xyxy.cpu().numpy()
        ids = boxes.id.int().cpu().numpy()
        confs = boxes.conf.cpu().numpy()

        for box, track_id, conf in zip(xyxy, ids, confs):
            detections.append(
                (int(track_id), float(box[0]), float(box[1]), float(box[2]), float(box[3]), float(conf))
            )
        return detections
