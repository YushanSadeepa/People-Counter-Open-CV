import React, { useEffect, useMemo, useRef, useState } from "react";
import { createJob, deleteJob, getJobStatus } from "./services/api";
import { JobStatus } from "./types/job";
import { LineEditorCanvas, LineConfig } from "./components/LineEditorCanvas";

const DEFAULT_LINES: LineConfig[] = [
  {
    id: "door_1",
    name: "Door 1",
    x1: 100,
    y1: 360,
    x2: 1180,
    y2: 360,
    in_side: "positive",
    margin_px: 12,
  },
];

export default function App() {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [lines, setLines] = useState<LineConfig[]>(DEFAULT_LINES);

  const [job, setJob] = useState<JobStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [currentTime, setCurrentTime] = useState(0);

  const videoPreviewUrl = useMemo(() => {
    if (!file) return null;
    return URL.createObjectURL(file);
  }, [file]);

  useEffect(() => {
    return () => {
      if (videoPreviewUrl) {
        URL.revokeObjectURL(videoPreviewUrl);
      }
    };
  }, [videoPreviewUrl]);

  const jobId = job?.job_id;
  const jobStatus = job?.status;

  useEffect(() => {
    if (!jobId || jobStatus === "completed" || jobStatus === "failed") return;
    const timer = setInterval(async () => {
      try {
        const updated = await getJobStatus(jobId);
        setJob(updated);
      } catch {
        // retry on next tick
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [jobId, jobStatus]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!file) {
      setError("Please select an MP4 video file (max 200s, 100MB).");
      return;
    }
    if (lines.length === 0) {
      setError("Please draw at least one counting line on the video frame.");
      return;
    }
    if (job) {
      try {
        await deleteJob(job.job_id);
      } catch {
        // ignore cleanup failure on previous job
      }
    }
    setJob(null);
    setCurrentTime(0);

    const primaryLine = lines[0];
    const formData = new FormData();
    formData.append("video", file);
    formData.append("lines_json", JSON.stringify(lines));
    // Backward-compatible fallback fields for single-line backends
    formData.append("x1", String(primaryLine.x1));
    formData.append("y1", String(primaryLine.y1));
    formData.append("x2", String(primaryLine.x2));
    formData.append("y2", String(primaryLine.y2));
    formData.append("in_side", primaryLine.in_side);
    formData.append("margin_px", String(primaryLine.margin_px));

    try {
      const created = await createJob(formData);
      const initial = await getJobStatus(created.job_id);
      setJob(initial);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start processing.");
    }
  };

  const handleReset = async () => {
    if (job) {
      try {
        await deleteJob(job.job_id);
      } catch {
        // ignore cleanup failure
      }
    }
    setJob(null);
    setFile(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
    setLines(DEFAULT_LINES);
    setError(null);
    setCurrentTime(0);
  };

  const liveIn = job ? job.events.filter((ev) => ev.direction === "IN" && ev.timestamp_sec <= currentTime).length : 0;
  const liveOut = job ? job.events.filter((ev) => ev.direction === "OUT" && ev.timestamp_sec <= currentTime).length : 0;

  return (
    <div style={{ maxWidth: 960, margin: "0 auto", padding: "32px 16px" }}>
      <h1 style={{ margin: "0 0 6px" }}>People Detection &amp; Bidirectional Counter</h1>
      <p style={{ color: "#94a3b8", marginTop: 0 }}>YOLO + ByteTrack with multi-line hysteresis crossing</p>

      <form onSubmit={handleSubmit} style={{ background: "#1e293b", padding: 20, borderRadius: 12, marginBottom: 24 }}>
        <div style={{ marginBottom: 14 }}>
          <label style={{ display: "block", marginBottom: 6 }}>Upload MP4 (≤200s, ≤100MB)</label>
          <input
            ref={fileInputRef}
            type="file"
            accept=".mp4,video/mp4"
            onChange={(e) => {
              setFile(e.target.files?.[0] || null);
              setError(null);
            }}
          />
        </div>

        <LineEditorCanvas videoUrl={videoPreviewUrl} lines={lines} onChange={setLines} />

        <div style={{ display: "flex", gap: 10 }}>
          <button type="submit" style={btnPrimary}>Process Video</button>
          <button type="button" onClick={handleReset} style={btnSecondary}>Reset</button>
        </div>

        {error && <p style={{ color: "#f87171", marginBottom: 0 }}>{error}</p>}
      </form>

      {job && (
        <div style={{ background: "#1e293b", padding: 20, borderRadius: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 10 }}>
            <strong>Status: {job.status.toUpperCase()}</strong>
            <span>{job.progress}%</span>
          </div>
          <p style={{ color: "#cbd5e1", marginTop: 0 }}>{job.error || job.message}</p>

          {job.status === "completed" && job.output_video_url && (
            <>
              <video
                src={job.output_video_url}
                controls
                onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
                style={{ width: "100%", borderRadius: 8, background: "#000", marginBottom: 16 }}
              />
              <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 12, marginBottom: 16 }}>
                <div style={statCard}><div style={statLabel}>Live IN</div><div style={{ ...statVal, color: "#4ade80" }}>{liveIn}</div></div>
                <div style={statCard}><div style={statLabel}>Live OUT</div><div style={{ ...statVal, color: "#60a5fa" }}>{liveOut}</div></div>
                <div style={statCard}><div style={statLabel}>Total IN</div><div style={{ ...statVal, color: "#4ade80" }}>{job.in_count}</div></div>
                <div style={statCard}><div style={statLabel}>Total OUT</div><div style={{ ...statVal, color: "#60a5fa" }}>{job.out_count}</div></div>
              </div>
              <p style={{ fontSize: 13, color: "#94a3b8" }}>
                Processing time: <strong>{job.processing_time_sec}s</strong> | Environment: {job.environment}
              </p>
            </>
          )}
        </div>
      )}
    </div>
  );
}

const btnPrimary: React.CSSProperties = {
  background: "#2563eb", color: "#fff", border: "none", padding: "10px 18px", borderRadius: 8, cursor: "pointer", fontWeight: 600
};
const btnSecondary: React.CSSProperties = {
  background: "#334155", color: "#fff", border: "none", padding: "10px 18px", borderRadius: 8, cursor: "pointer"
};
const statCard: React.CSSProperties = {
  background: "#0f172a", padding: 12, borderRadius: 8, textAlign: "center"
};
const statLabel: React.CSSProperties = { fontSize: 12, color: "#94a3b8" };
const statVal: React.CSSProperties = { fontSize: 24, fontWeight: 700, marginTop: 4 };