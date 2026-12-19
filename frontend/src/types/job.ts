export interface CrossingEvent {
  frame_idx: number;
  timestamp_sec: number;
  track_id: number;
  direction: "IN" | "OUT";
  line_id?: string;
  line_name?: string;
}

export interface LineCountSummary {
  name: string;
  in_count: number;
  out_count: number;
}

export interface VideoMeta {
  width: number;
  height: number;
  fps: number;
  frame_count: number;
  duration_sec: number;
  size_mb: number;
}

export interface JobStatus {
  job_id: string;
  status: "queued" | "processing" | "completed" | "failed";
  progress: number;
  message: string;
  in_count: number;
  out_count: number;
  counts_by_line?: Record<string, LineCountSummary>;
  events: CrossingEvent[];
  video_meta?: VideoMeta;
  output_video_url?: string;
  processing_time_sec?: number;
  environment?: string;
  error?: string;
}