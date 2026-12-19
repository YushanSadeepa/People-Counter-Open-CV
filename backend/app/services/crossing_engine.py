from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional, Sequence, Union
from app.schemas.job import CrossingEvent, LineConfig, LineCountSummary
from app.utils.geometry import signed_distance_to_line


def normalize_line_config(
    item: Union[LineConfig, dict, Sequence[object]],
    index: int = 0,
) -> LineConfig:
    if isinstance(item, LineConfig):
        return item
    if isinstance(item, dict):
        side = item.get("in_side", "positive")
        in_side: Literal["positive", "negative"] = (
            "negative" if side == "negative" else "positive"
        )
        return LineConfig(
            id=str(item.get("id") or item.get("line_id") or f"door_{index + 1}"),
            name=str(item.get("name") or item.get("line_name") or f"Door {index + 1}"),
            x1=float(item["x1"]),
            y1=float(item["y1"]),
            x2=float(item["x2"]),
            y2=float(item["y2"]),
            in_side=in_side,
            margin_px=float(item.get("margin_px", 12.0)),
        )
    if isinstance(item, (list, tuple)) and len(item) >= 4:
        x1, y1, x2, y2 = item[:4]
        raw_side = item[4] if len(item) > 4 else "positive"
        in_side = "negative" if raw_side == "negative" else "positive"
        margin_px = float(item[5]) if len(item) > 5 and item[5] is not None else 12.0
        return LineConfig(
            id=f"door_{index + 1}",
            name=f"Door {index + 1}",
            x1=float(x1),
            y1=float(y1),
            x2=float(x2),
            y2=float(y2),
            in_side=in_side,
            margin_px=margin_px,
        )
    raise TypeError(f"Unsupported line configuration type: {type(item).__name__}")


@dataclass
class TrackState:
    stable_side: Optional[Literal["pos", "neg"]] = None
    last_counted_frame: int = -10_000
    last_counted_dir: Optional[Literal["IN", "OUT"]] = None


@dataclass
class CrossingEngine:
    line: LineConfig
    cooldown_frames: int = 20
    in_count: int = 0
    out_count: int = 0
    events: List[CrossingEvent] = field(default_factory=list)
    _tracks: Dict[int, TrackState] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.line = normalize_line_config(self.line)

    def _side_from_distance(self, d: float) -> Optional[Literal["pos", "neg"]]:
        if d > self.line.margin_px:
            return "pos"
        if d < -self.line.margin_px:
            return "neg"
        return None

    def update(
        self,
        track_id: int,
        anchor_x: float,
        anchor_y: float,
        frame_idx: int,
        fps: float,
    ) -> Optional[CrossingEvent]:
        d = signed_distance_to_line(
            anchor_x,
            anchor_y,
            self.line.x1,
            self.line.y1,
            self.line.x2,
            self.line.y2,
        )
        side = self._side_from_distance(d)
        state = self._tracks.setdefault(track_id, TrackState())

        if side is None:
            return None
        if state.stable_side is None:
            state.stable_side = side
            return None
        if side == state.stable_side:
            return None

        moved_neg_to_pos = state.stable_side == "neg" and side == "pos"
        if self.line.in_side == "positive":
            direction: Literal["IN", "OUT"] = "IN" if moved_neg_to_pos else "OUT"
        else:
            direction = "OUT" if moved_neg_to_pos else "IN"

        state.stable_side = side

        if frame_idx - state.last_counted_frame < self.cooldown_frames:
            return None

        state.last_counted_frame = frame_idx
        state.last_counted_dir = direction

        if direction == "IN":
            self.in_count += 1
        else:
            self.out_count += 1

        event = CrossingEvent(
            frame_idx=frame_idx,
            timestamp_sec=round(frame_idx / fps, 2) if fps > 0 else 0.0,
            track_id=track_id,
            direction=direction,
            line_id=self.line.id,
            line_name=self.line.name,
        )
        self.events.append(event)
        return event


class MultiLineCounter:
    def __init__(self, lines: List[LineConfig], cooldown_frames: int = 20):
        self.lines = [normalize_line_config(line, idx) for idx, line in enumerate(lines)]
        self.engines: Dict[str, CrossingEngine] = {
            line.id: CrossingEngine(line=line, cooldown_frames=cooldown_frames)
            for line in self.lines
        }
        self.events: List[CrossingEvent] = []

    @property
    def in_count(self) -> int:
        return sum(eng.in_count for eng in self.engines.values())

    @property
    def out_count(self) -> int:
        return sum(eng.out_count for eng in self.engines.values())

    def counts_by_line(self) -> Dict[str, LineCountSummary]:
        summary: Dict[str, LineCountSummary] = {}
        for line in self.lines:
            eng = self.engines[line.id]
            summary[line.id] = LineCountSummary(
                name=line.name,
                in_count=eng.in_count,
                out_count=eng.out_count,
            )
        return summary

    def update(
        self,
        track_id: int,
        anchor_x: float,
        anchor_y: float,
        frame_idx: int,
        fps: float,
    ) -> List[CrossingEvent]:
        triggered: List[CrossingEvent] = []
        for line in self.lines:
            ev = self.engines[line.id].update(
                track_id, anchor_x, anchor_y, frame_idx, fps
            )
            if ev is not None:
                self.events.append(ev)
                triggered.append(ev)
        return triggered