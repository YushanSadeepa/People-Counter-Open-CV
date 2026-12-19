from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class LineConfig(BaseModel):
    id: str = Field(default="door_1")
    name: str = Field(default="Door 1")
    x1: float = Field(..., description="Line start X coordinate (pixels)")
    y1: float = Field(..., description="Line start Y coordinate (pixels)")
    x2: float = Field(..., description="Line end X coordinate (pixels)")
    y2: float = Field(..., description="Line end Y coordinate (pixels)")
    in_side: Literal["positive", "negative"] = Field(
        default="positive",
        description="Which side of the directed line P1->P2 represents IN",
    )
    margin_px: float = Field(default=12.0, ge=2.0, le=100.0)


class LineCountSummary(BaseModel):
    name: str
    in_count: int = 0
    out_count: int = 0


class CrossingEvent(BaseModel):
    frame_idx: int
    timestamp_sec: float
    track_id: int
    direction: Literal["IN", "OUT"]
    line_id: str = "door_1"
    line_name: str = "Door 1"


class VideoMetadata(BaseModel):
    width: int
    height: int
    fps: float
    frame_count: int
    duration_sec: float
    size_mb: float


class JobCreateResponse(BaseModel):
    job_id: str
    status: Literal["queued", "processing", "completed", "failed"]


class JobStatusResponse(BaseModel):
    job_id: str
    status: Literal["queued", "processing", "completed", "failed"]
    progress: float = 0.0
    message: str = ""
    in_count: int = 0
    out_count: int = 0
    counts_by_line: Dict[str, LineCountSummary] = Field(default_factory=dict)
    events: List[CrossingEvent] = Field(default_factory=list)
    line_config: Optional[LineConfig] = None
    lines: List[LineConfig] = Field(default_factory=list)
    video_meta: Optional[VideoMetadata] = None
    output_video_url: Optional[str] = None
    processing_time_sec: Optional[float] = None
    environment: Optional[str] = None
    error: Optional[str] = None