import json
import uuid
from typing import List, Optional
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import ValidationError as PydanticValidationError

from app.config import OUTPUT_DIR, UPLOAD_DIR
from app.schemas.job import JobCreateResponse, JobStatusResponse, LineConfig
from app.services.crossing_engine import normalize_line_config
from app.services.job_manager import job_manager
from app.services.validator import ValidationError, validate_video_file

router = APIRouter(prefix="/api")


def _parse_lines(
    lines_json: Optional[str],
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    in_side: str,
    margin_px: float,
) -> List[LineConfig]:
    if lines_json:
        try:
            raw = json.loads(lines_json)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid lines_json: {exc}") from exc

        if not isinstance(raw, list) or not raw:
            raise HTTPException(status_code=400, detail="lines_json must be a non-empty list.")

        parsed: List[LineConfig] = []
        for idx, item in enumerate(raw):
            if not isinstance(item, dict):
                raise HTTPException(status_code=400, detail=f"Invalid line at index {idx}.")
            side = item.get("in_side", in_side)
            if side not in ("positive", "negative"):
                raise HTTPException(
                    status_code=400, detail="in_side must be 'positive' or 'negative'."
                )
            try:
                parsed.append(normalize_line_config(item, idx))
            except (KeyError, TypeError, ValueError, PydanticValidationError) as exc:
                raise HTTPException(
                    status_code=400, detail=f"Line validation failed: {exc}"
                ) from exc
        return parsed

    if in_side not in ("positive", "negative"):
        raise HTTPException(
            status_code=400, detail="in_side must be 'positive' or 'negative'."
        )
    return [
        LineConfig(
            id="door_1",
            name="Door 1",
            x1=x1,
            y1=y1,
            x2=x2,
            y2=y2,
            in_side=in_side,
            margin_px=margin_px,
        )
    ]


@router.get("/health")
def health_check():
    return {"status": "ok"}


@router.post("/jobs", response_model=JobCreateResponse)
async def create_job(
    video: UploadFile = File(...),
    lines_json: Optional[str] = Form(default=None),
    x1: float = Form(100.0),
    y1: float = Form(360.0),
    x2: float = Form(1180.0),
    y2: float = Form(360.0),
    in_side: str = Form("positive"),
    margin_px: float = Form(12.0),
):
    lines = _parse_lines(lines_json, x1, y1, x2, y2, in_side, margin_px)

    temp_path = UPLOAD_DIR / f"{uuid.uuid4().hex}.mp4"
    try:
        content = await video.read()
        temp_path.write_bytes(content)
        video_meta = validate_video_file(temp_path, video.filename or "")
    except ValidationError as exc:
        temp_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc))

    # NOTE: Ensure job_manager.create_job accepts `lines` (List[LineConfig])
    job_id = job_manager.create_job(temp_path, lines, video_meta)
    return JobCreateResponse(job_id=job_id, status="queued")


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
def get_job_status(job_id: str):
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@router.get("/jobs/{job_id}/video")
def get_job_video(job_id: str):
    video_path = OUTPUT_DIR / f"{job_id}.mp4"
    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Annotated video not ready.")
    return FileResponse(
        video_path, media_type="video/mp4", filename=f"annotated_{job_id}.mp4"
    )


@router.delete("/jobs/{job_id}")
def delete_job(job_id: str):
    job_manager.delete_job(job_id)
    return {"deleted": True}