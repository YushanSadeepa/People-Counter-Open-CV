import React, { useEffect, useRef, useState } from "react";

export interface LineConfig {
  id: string;
  name: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  in_side: "positive" | "negative";
  margin_px: number;
}

interface Props {
  videoUrl: string | null;
  lines: LineConfig[];
  onChange: (lines: LineConfig[]) => void;
}

export const LineEditorCanvas: React.FC<Props> = ({ videoUrl, lines, onChange }) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [frameSize, setFrameSize] = useState({ w: 1280, h: 720 });
  const [selectedId, setSelectedId] = useState<string>(lines[0]?.id ?? "");
  const [dragMode, setDragMode] = useState<"none" | "draw" | "move">("none");
  const [dragStart, setDragStart] = useState<{ x: number; y: number } | null>(null);
  const [frameReady, setFrameReady] = useState(false);

  const drawFrameAndLines = () => {
    const canvas = canvasRef.current;
    const video = videoRef.current;
    if (!canvas || !video) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (frameReady && video.readyState >= 2) {
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    } else {
      ctx.fillStyle = "#0f172a";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
    }

    lines.forEach((line, idx) => {
      const isSelected = line.id === selectedId;
      ctx.save();
      ctx.lineWidth = isSelected ? 4 : 3;
      ctx.strokeStyle = isSelected ? "#facc15" : "#38bdf8";

      ctx.beginPath();
      ctx.moveTo(line.x1, line.y1);
      ctx.lineTo(line.x2, line.y2);
      ctx.stroke();

      // Normal vector for IN direction arrow
      const dx = line.x2 - line.x1;
      const dy = line.y2 - line.y1;
      const len = Math.hypot(dx, dy) || 1;
      const sign = line.in_side === "positive" ? 1 : -1;
      const nx = (-dy / len) * sign;
      const ny = (dx / len) * sign;

      const mx = (line.x1 + line.x2) / 2;
      const my = (line.y1 + line.y2) / 2;
      const ax = mx + nx * 36;
      const ay = my + ny * 36;

      ctx.strokeStyle = "#4ade80";
      ctx.beginPath();
      ctx.moveTo(mx, my);
      ctx.lineTo(ax, ay);
      ctx.stroke();

      ctx.fillStyle = "#4ade80";
      ctx.font = "bold 14px sans-serif";
      ctx.fillText(`IN (${line.name || `Door ${idx + 1}`})`, ax + 6, ay);
      ctx.fillStyle = "#f87171";
      ctx.fillText("OUT", mx - nx * 32, my - ny * 32);

      ctx.restore();
    });
  };

  useEffect(() => {
    drawFrameAndLines();
  }, [lines, selectedId, frameReady, frameSize]);

  const toFrameCoords = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current!;
    const rect = canvas.getBoundingClientRect();
    return {
      x: ((e.clientX - rect.left) / rect.width) * canvas.width,
      y: ((e.clientY - rect.top) / rect.height) * canvas.height,
    };
  };

  const handleMouseDown = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const pt = toFrameCoords(e);
    setDragStart(pt);
    if (e.shiftKey && selectedId) {
      setDragMode("move");
    } else {
      const id = `door_${Date.now()}`;
      const newLine: LineConfig = {
        id,
        name: `Door ${lines.length + 1}`,
        x1: pt.x,
        y1: pt.y,
        x2: pt.x + 120,
        y2: pt.y,
        in_side: "positive",
        margin_px: 12,
      };
      setSelectedId(id);
      setDragMode("draw");
      onChange([...lines, newLine]);
    }
  };

  const handleMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (dragMode === "none" || !dragStart || !selectedId) return;
    const pt = toFrameCoords(e);
    onChange(
      lines.map((l) => {
        if (l.id !== selectedId) return l;
        if (dragMode === "draw") {
          return { ...l, x2: pt.x, y2: pt.y };
        }
        const dx = pt.x - dragStart.x;
        const dy = pt.y - dragStart.y;
        return { ...l, x1: l.x1 + dx, y1: l.y1 + dy, x2: l.x2 + dx, y2: l.y2 + dy };
      })
    );
    if (dragMode === "move") setDragStart(pt);
  };

  const handleMouseUp = () => {
    setDragMode("none");
    setDragStart(null);
  };

  const duplicateSelected = () => {
    const target = lines.find((l) => l.id === selectedId) || lines[lines.length - 1];
    if (!target) return;
    const copy: LineConfig = {
      ...target,
      id: `door_${Date.now()}`,
      name: `Door ${lines.length + 1}`,
      y1: Math.min(frameSize.h - 20, target.y1 + 50),
      y2: Math.min(frameSize.h - 20, target.y2 + 50),
    };
    setSelectedId(copy.id);
    onChange([...lines, copy]);
  };

  const flipSelectedSide = () => {
    onChange(
      lines.map((l) =>
        l.id === selectedId ? { ...l, in_side: l.in_side === "positive" ? "negative" : "positive" } : l
      )
    );
  };

  const removeSelected = () => {
    if (lines.length <= 1) return;
    const remaining = lines.filter((l) => l.id !== selectedId);
    setSelectedId(remaining[0]?.id ?? "");
    onChange(remaining);
  };

  return (
    <div style={{ marginBottom: 16 }}>
      {videoUrl && (
        <video
          ref={videoRef}
          src={videoUrl}
          controls
          onLoadedMetadata={() => {
            const v = videoRef.current!;
            const w = v.videoWidth || 1280;
            const h = v.videoHeight || 720;
            setFrameSize({ w, h });
          }}
          onSeeked={() => {
            setFrameReady(true);
            drawFrameAndLines();
          }}
          onLoadedData={() => {
            setFrameReady(true);
            drawFrameAndLines();
          }}
          style={{ width: "100%", maxHeight: 240, borderRadius: 8, marginBottom: 10, background: "#000" }}
        />
      )}

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 8 }}>
        <button type="button" onClick={duplicateSelected}>Duplicate Line</button>
        <button type="button" onClick={flipSelectedSide}>Flip IN / OUT</button>
        <button type="button" onClick={removeSelected} disabled={lines.length <= 1}>Delete Line</button>
        <span style={{ fontSize: 12, color: "#94a3b8", alignSelf: "center" }}>
          Drag = draw line • Shift+Drag = move selected line
        </span>
      </div>

      <canvas
        ref={canvasRef}
        width={frameSize.w}
        height={frameSize.h}
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        style={{ width: "100%", borderRadius: 8, border: "1px solid #475569", cursor: "crosshair" }}
      />
    </div>
  );
};