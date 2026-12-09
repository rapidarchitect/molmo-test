import type { Job } from "./types";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8080";

export function mediaAbsoluteUrl(path: string | null | undefined): string | null {
  if (!path) return null;
  if (path.startsWith("http")) return path;
  return `${API_URL}${path}`;
}

export async function createYoutubeJob(prompt: string, youtubeUrl: string): Promise<Job> {
  const res = await fetch(`${API_URL}/jobs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ prompt, youtubeUrl }),
  });
  if (!res.ok) {
    const detail = await safeDetail(res);
    throw new Error(detail || "Failed to create job");
  }
  return res.json();
}

export async function createUploadJob(prompt: string, file: File): Promise<Job> {
  const form = new FormData();
  form.append("prompt", prompt);
  form.append("file", file);
  const res = await fetch(`${API_URL}/jobs/upload`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const detail = await safeDetail(res);
    throw new Error(detail || "Failed to upload video");
  }
  return res.json();
}

export async function getJob(jobId: string): Promise<Job> {
  const res = await fetch(`${API_URL}/jobs/${jobId}`);
  if (!res.ok) {
    throw new Error("Failed to load job");
  }
  return res.json();
}

export function subscribeJob(
  jobId: string,
  onUpdate: (job: Job) => void,
  onError?: (err: Error) => void,
): () => void {
  const url = `${API_URL}/jobs/${jobId}/events`;
  let source: EventSource | null = new EventSource(url);
  let pollTimer: ReturnType<typeof setTimeout> | null = null;
  let stopped = false;

  const stopPoll = () => {
    if (pollTimer) {
      clearTimeout(pollTimer);
      pollTimer = null;
    }
  };

  const startPoll = () => {
    const tick = async () => {
      if (stopped) return;
      try {
        const job = await getJob(jobId);
        onUpdate(job);
        if (job.status === "complete" || job.status === "failed") return;
        pollTimer = setTimeout(tick, 1500);
      } catch (err) {
        onError?.(err instanceof Error ? err : new Error("Poll failed"));
      }
    };
    void tick();
  };

  source.onmessage = (event) => {
    try {
      const job = JSON.parse(event.data) as Job;
      onUpdate(job);
      if (job.status === "complete" || job.status === "failed") {
        source?.close();
      }
    } catch (err) {
      onError?.(err instanceof Error ? err : new Error("Bad SSE payload"));
    }
  };

  source.onerror = () => {
    source?.close();
    source = null;
    startPoll();
  };

  return () => {
    stopped = true;
    source?.close();
    stopPoll();
  };
}

export function formatTimestamp(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const rem = s % 60;
  if (h > 0) {
    return `${h}:${String(m).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
  }
  return `${m}:${String(rem).padStart(2, "0")}`;
}

export function youtubeTimestampUrl(youtubeUrl: string, startSec: number): string {
  try {
    const parsed = new URL(youtubeUrl);
    if (parsed.hostname.includes("youtu.be")) {
      const id = parsed.pathname.replace("/", "");
      return `https://www.youtube.com/watch?v=${id}&t=${Math.floor(startSec)}s`;
    }
    const id = parsed.searchParams.get("v");
    if (id) {
      return `https://www.youtube.com/watch?v=${id}&t=${Math.floor(startSec)}s`;
    }
  } catch {
    /* ignore */
  }
  return `${youtubeUrl}${youtubeUrl.includes("?") ? "&" : "?"}t=${Math.floor(startSec)}s`;
}

export function uploadTimestampHash(startSec: number): string {
  return `#t=${Math.floor(startSec)}`;
}

async function safeDetail(res: Response): Promise<string | null> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
    return JSON.stringify(data);
  } catch {
    return null;
  }
}
