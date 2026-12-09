export type JobStatus =
  | "queued"
  | "downloading"
  | "uploading"
  | "slicing"
  | "analyzing"
  | "merging"
  | "complete"
  | "failed";

export type Highlight = {
  id: string;
  title: string;
  summary: string;
  startSec: number;
  endSec?: number | null;
  confidence?: number | null;
  sourceChunk: number;
};

export type JobProgress = {
  percent: number;
  chunkIndex: number;
  chunkTotal: number;
  message: string;
};

export type Job = {
  id: string;
  status: JobStatus;
  prompt: string;
  source: "youtube" | "upload";
  youtubeUrl?: string | null;
  youtubeId?: string | null;
  mediaUrl?: string | null;
  durationSec?: number | null;
  progress: JobProgress;
  highlights: Highlight[];
  error?: string | null;
  partial?: boolean;
};

export type Stage = "compose" | "progress" | "results";
