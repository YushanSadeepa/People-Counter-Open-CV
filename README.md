# People Detection, Tracking & Bidirectional Counting

Web application that detects people in uploaded MP4 footage using **YOLO + ByteTrack**, tracks individual IDs across frames, and accurately counts completed bidirectional crossings (`IN` / `OUT`) across one or more user-defined counting lines.


## 1. Key Features

* **Pretrained YOLO + ByteTrack Pipeline:** Detects `person` class (`classes=[0]`) and assigns persistent track IDs across frames.

* **Visual Multi-Line Editor (`LineEditorCanvas`):** Upload an MP4, seek to any frame, draw one or more counting lines, move them (`Shift + Drag`), duplicate, delete, or flip the `IN` / `OUT` direction arrow.

* **Hysteresis Crossing Engine (`MultiLineCounter`):** Counts only completed crossings across a buffer zone (`margin_px`) with frame-based cooldown to prevent jitter, turn-backs, and double counts.

* **Annotated Video Playback & HUD:** Renders bounding boxes, track IDs, bottom-center anchor points, directed counting lines, and total/per-line `IN` & `OUT` HUD overlays, transcoded to H.264 MP4 (via `ffmpeg` when available) for browser playback.

* **Live Timeline Counts & Fresh Reset:** Displays timeline-synced `Live IN` / `Live OUT` counts alongside final totals, and resets tracking state cleanly on fresh uploads.

* **Validation & Processing Feedback:** Validates file type, duration, and size limits, reports processing progress (`queued` -> `processing` -> `completed` / `failed`), processing time, and environment.

## 2. Architecture & Project Structure

```
people-counter-app/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── routes.py              # REST endpoints (/api/health, /api/jobs, video stream, delete)
│   │   ├── schemas/
│   │   │   └── job.py                 # Pydantic schemas (LineConfig, CrossingEvent, JobStatusResponse)
│   │   ├── services/
│   │   │   ├── crossing_engine.py     # CrossingEngine & MultiLineCounter (hysteresis + cooldown)
│   │   │   ├── detector_tracker.py    # Detector/tracker helper module
│   │   │   ├── job_manager.py         # Background worker thread, YOLO+ByteTrack loop, state tracking
│   │   │   ├── validator.py           # Video format, duration, and file-size validation
│   │   │   └── video_renderer.py      # OpenCV annotations + ffmpeg H.264 transcoding
│   │   ├── utils/
│   │   │   └── geometry.py            # Signed line distance, normal unit vector, bottom-center anchor
│   │   ├── config.py                  # Environment-based configuration & limits
│   │   └── main.py                    # FastAPI app & CORS setup
│   ├── tests/
│   │   └── test_crossing_engine.py    # Unit tests for crossings, turn-backs, jitter, and multi-line
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   └── LineEditorCanvas.tsx   # Frame seek, multi-line draw/move/flip/delete canvas
│   │   ├── services/
│   │   │   └── api.ts                 # API client for job create/poll/delete
│   │   ├── types/
│   │   │   └── job.ts                 # TypeScript interfaces
│   │   └── App.tsx                    # Upload form, progress view, video player & count cards
│   ├── package.json
│   └── vite.config.ts
├── Dockerfile
└── README.md

```

## 3. Model & Tracker Choices

| Component | Choice | Rationale | 
| ----- | ----- | ----- | 
| **Object Detector** | `yolo11n.pt` (configurable via `MODEL_NAME`) | Lightweight pretrained Ultralytics YOLO model; fast enough for CPU-based inference in development and free-tier hosting while maintaining strong person detection accuracy. | 
| **Tracker** | `bytetrack.yaml` (ByteTrack via Ultralytics) | Reliable multi-object tracking that handles short occlusions by associating both high- and low-confidence detections without requiring an external Re-ID model. | 
| **Backend** | FastAPI + Uvicorn + OpenCV + PyTorch | Asynchronous job submission with background worker thread so long videos do not block HTTP requests. | 
| **Frontend** | React + TypeScript + Vite | Lightweight interactive canvas for visual line placement and timeline-synced count display. | 

## 4. Counting Logic & Edge-Case Handling

Each counting line $L$ is defined by endpoints $P_1(x_1, y_1)$ and $P_2(x_2, y_2)$, a directed `in_side` (`"positive"` or `"negative"`), and a hysteresis buffer width `margin_px` (default `12.0` px).

1. **Bottom-Center Anchor:**

   For every tracked bounding box $(x_1, y_1, x_2, y_2)$, we track the bottom-center point (feet/floor level) rather than the box centroid:
   

   $$
   a_x = \frac{x_1 + x_2}{2}, \quad a_y = y_2
   $$

2. **Signed Distance to Line:**

   For each line, we compute the signed perpendicular distance $d$ from $(a_x, a_y)$ to the directed line segment $P_1 \to P_2$.

3. **Hysteresis Band (No-Count Zone):**

   * If $d > \text{margin\_px}$, the track is stably on the `"pos"` side.

   * If $d < -\text{margin\_px}$, the track is stably on the `"neg"` side.

   * If $\vert{}d\vert{} \le \text{margin\_px}$, the track is inside the buffer zone and **no event is triggered**.

4. **Completed Crossing Rule:**

   * A crossing is counted **only** when a track moves from one stable side (`"neg"` or `"pos"`) all the way across the buffer to the opposite stable side.

   * If a person enters the buffer zone and turns back to the same side, **no crossing is counted**.

   * If `in_side == "positive"`, moving `"neg" -> "pos"` counts as `IN` and `"pos" -> "neg"` counts as `OUT` (reversed when `in_side == "negative"`).

   * **Re-entry Behavior:** A person who exits (`OUT`) and later re-enters (`IN`) contributes **one event to each direction** (counts are never subtracted/neutralized).

5. **Cooldown Guard:**

   After a track ID triggers a crossing on a line, subsequent crossings by that same `(track_id, line_id)` within `COOLDOWN_FRAMES` (default `20` frames) are ignored to prevent oscillation or rapid duplicate events.

6. **Multi-Line Isolation:**

   `MultiLineCounter` maintains an independent `CrossingEngine` state dictionary per `line_id`, so crossings on Door 1 and Door 2 are tracked separately.

## 5. Configuration & Limits

Default settings in `backend/app/config.py` (all overridable via environment variables):

| Variable | Default | Description | 
| ----- | ----- | ----- | 
| `MODEL_NAME` | `yolo11n.pt` | Pretrained Ultralytics YOLO weights | 
| `TRACKER_CONFIG` | `bytetrack.yaml` | ByteTrack configuration file | 
| `MAX_FILE_SIZE_MB` | `100` | Maximum uploaded MP4 size (exceeds the 25 MB minimum requirement) | 
| `MAX_DURATION_SEC` | `200` | Maximum uploaded MP4 duration (exceeds the 15 s minimum requirement) | 
| `HYSTERESIS_MARGIN_PX` | `12` | Half-width of the buffer band around each line (px) | 
| `COOLDOWN_FRAMES` | `20` | Minimum frames between two counted events for the same `(track_id, line_id)` | 
| `CONF_THRESHOLD` | `0.35` | YOLO person detection confidence threshold | 

## 6. Setup & Running Locally

### Prerequisites

* Python 3.10+ (tested on Python 3.12 in WSL2 Ubuntu)

* Node.js 18+ (LTS recommended) & npm

* `ffmpeg` (optional, recommended for browser-compatible H.264 MP4 output)

### Backend Setup

```
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # optional: customize limits or model

```

Run unit tests:

```
python -m pytest

```

Start the FastAPI server:

```
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

```

Health check: `GET http://localhost:8000/api/health` -> `{"status": "ok"}`

### Frontend Setup

```
cd frontend
npm install
npm run dev -- --host 0.0.0.0

```

Open `http://localhost:5173` in your browser.

### Type Check & Verification Commands

```
# Backend syntax check
cd backend && source .venv/bin/activate
python -m py_compile app/schemas/job.py app/api/routes.py app/services/crossing_engine.py app/services/video_renderer.py app/services/job_manager.py app/main.py

# Frontend TypeScript check (WSL Linux shell)
cd frontend && ./node_modules/.bin/tsc --noEmit

```

## 7. Usage Instructions

1. Upload an MP4 video file ($\le 200\text{s}$, $\le 100\text{MB}$).

2. Use the video preview scrubber to seek to a frame where the entrance/exit floor area is clearly visible.

3. Draw a counting line at **foot/floor level** (where the red bottom-center anchor points cross) by dragging on the canvas:

   * **Drag:** Draw a new counting line.

   * **Shift + Drag:** Move the selected line.

   * **Duplicate Line:** Clone the selected line for a second door/entrance.

   * **Flip IN / OUT:** Reverse which side of the line counts as `IN`.

   * **Delete Line:** Remove the selected line.

4. Click **Process Video** and wait for status to move from `QUEUED` -> `PROCESSING` -> `COMPLETED`.

5. Play back the annotated video and inspect **Live IN / OUT** (synced to playback timestamp) and **Total IN / OUT** counts.

6. Click **Reset** to clear the current job and upload a fresh video.

## 8. Test Summary (Fill with Your Final Measured Numbers)

> Replace the placeholder values below with your actual measured runs on at least two authorized/reference clips before final submission.

| Clip | Resolution / Duration / Size | Expected IN | Actual IN | Expected OUT | Actual OUT | Processing Time | Environment | Observations | 
| ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- | 
| Clip 1 (`The CCTV People Demo 2.mp4`) |  1280x720 / 61.7s / 16.3 MB | `6` | `6` | `7` | `3` | `51.58 s` | WSL2 Ubuntu (CPU) | Note ny ID switches, missed crossings, or line placement tweaks. | 
| Clip 2 (`People Walking Free Stock Footage, Royalty-Free No Copyright Content.mp4`) | 1280x720 / 116s / 27.3 MB | `60` | `54` | `76` | `62` | `157.35s` | WSL2 Ubuntu (GPU) | Note crowding, occlusion, or fast-moving subjects. | 

**Unit Tests (`backend/tests/test_crossing_engine.py`):**

* Completed `IN` and `OUT` crossings

* Turn-back inside hysteresis buffer (not counted)

* Stationary jitter across line (not counted)

* `MultiLineCounter` normalization (dict/tuple/`LineConfig`) and per-line isolation

## 9. Known Limitations & Failure Modes

* **Free-Tier Hosting RAM Limit (Render):** On the Render Free Tier (512 MB RAM / 0.1 vCPU), the web UI, API endpoints, file upload validation, and interactive `LineEditorCanvas` load and work normally, but full video inference (PyTorch + Ultralytics `yolo11n.pt` + ByteTrack + OpenCV + `ffmpeg` transcoding) exceeds the 512 MB RAM limit and fails to complete processing. End-to-end processing runs reliably locally (WSL2 Ubuntu) and on higher-RAM free CPU containers such as Hugging Face Spaces (CPU Basic, 16 GB RAM).

* **Two People Walking Closely Together / Passing Through a Door Simultaneously (Under-Counting):** When two people walk side-by-side or pass very close together right at the doorway, their bounding boxes heavily overlap. Due to object-detector Non-Maximum Suppression (NMS) and partial occlusion—especially with the lightweight `yolo11n.pt` model—the detector may suppress or merge them into a single detection (detecting only one person instead of two). As a result, only one crossing is registered, causing the reported `IN` or `OUT` counts to be lower than the actual count.

* **Line Placement Sensitivity:** Because crossing checks use the **bottom-center (feet)** anchor point, placing the counting line at head/shoulder height instead of floor level can cause missed crossings.

* **Occlusion & ID Switching:** In dense crowds or when people briefly disappear behind pillars/other people, ByteTrack may assign a new `track_id`. If an ID switches mid-crossing inside the buffer zone, the crossing may be missed or delayed.

* **In-Memory Job Storage:** Job states are kept in memory inside `JobManager`. Restarting the backend clears active job IDs (causing `404` responses if a browser tab keeps polling an old job).

* **CPU Inference Speed:** Running YOLO + ByteTrack frame-by-frame on CPU is slower than real-time on long or high-FPS videos.

* **No Persistent Auth/Database:** Intentionally out of scope per assessment guidelines.

## 10. Deployment Notes

* **Hosted URL:** https://people-counter-open-cv.onrender.com

* **Repository URL:** https://github.com/YushanSadeepa/People-Counter-Open-CV.git

* **Screen Recording (2–3 min):** https://drive.google.com/file/d/1nHbipQ0IIUX9E87LhlHR2eRgAFNZau-v/view?usp=sharing

* **Deployment Status & Hosting Limitation:** Deployed on **Render Free Tier** (Docker, 512 MB RAM / 0.1 vCPU). The frontend UI, interactive counting-line editor, health check (`/api/health`), file validation, and API routing are live and working. However, video inference fails to complete on Render Free due to the 512 MB RAM ceiling when running PyTorch, YOLO (`yolo11n.pt`), ByteTrack, OpenCV, and `ffmpeg` in the same container (note also a 30–60s cold-start delay after 15 minutes of inactivity).

* **Local End-to-End Verification:** Full video processing, annotated H.264 playback, live timeline-synced counts, and fresh-upload state resets run cleanly in WSL2 Ubuntu (see Section 8 and the 2–3 minute screen recording above). A live local demo can be provided during verification if required; the Docker setup (`EXPOSE 7860`) is also ready for higher-memory hosting (e.g., Hugging Face Spaces CPU Basic with 16 GB RAM).

* Reference assessment footage is **not** committed to this repository, and no credentials/secrets are included.

## 11. AI Tools & External Code Disclosure

In accordance with the assessment guidelines:

* **Pretrained Model & Libraries:** Ultralytics (`yolo11n.pt`, ByteTrack), OpenCV, FastAPI, Pydantic, React, TypeScript, Vite, and `ffmpeg`.

* **AI Assistance:** Used an AI coding assistant (Gemini) for architecture guidance, debugging Pydantic/FastAPI schema validation errors, extending the counting engine to support multiple lines (`MultiLineCounter`), creating the interactive `LineEditorCanvas` component, updating unit tests, and drafting this README.

* **Candidate Verification & Modifications:** Integrated the code in WSL2 Ubuntu, resolved frontend/backend integration issues (`lines_json` parsing, `JobStatusResponse` list vs. single `LineConfig` validation, background worker threading), verified compilation (`py_compile`, `tsc --noEmit`), and tested end-to-end video processing.