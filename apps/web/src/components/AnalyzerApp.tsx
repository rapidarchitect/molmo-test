"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import {
  createUploadJob,
  createYoutubeJob,
  mediaAbsoluteUrl,
  subscribeJob,
} from "@/lib/api";
import type { Highlight, Job, Stage } from "@/lib/types";
import { HighlightList } from "./HighlightList";
import { VideoPlayer, type VideoPlayerHandle } from "./VideoPlayer";

type SourceMode = "youtube" | "upload";

export function AnalyzerApp() {
  const [stage, setStage] = useState<Stage>("compose");
  const [sourceMode, setSourceMode] = useState<SourceMode>("youtube");
  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [prompt, setPrompt] = useState(
    "List the key highlights and scoring plays with brief descriptions.",
  );
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [seekSec, setSeekSec] = useState<number | null>(null);
  const playerRef = useRef<VideoPlayerHandle>(null);

  useEffect(() => {
    if (!job || stage !== "progress") return;
    const stop = subscribeJob(
      job.id,
      (next) => {
        setJob(next);
        if (next.status === "complete") {
          setStage("results");
        }
        if (next.status === "failed") {
          setError(next.error || "Analysis failed");
          setStage("compose");
        }
      },
      (err) => setError(err.message),
    );
    return stop;
  }, [job?.id, stage]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      let created: Job;
      if (sourceMode === "youtube") {
        created = await createYoutubeJob(prompt.trim(), youtubeUrl.trim());
      } else {
        if (!file) throw new Error("Choose a video file to upload");
        created = await createUploadJob(prompt.trim(), file);
      }
      setJob(created);
      setActiveId(null);
      setSeekSec(null);
      setStage("progress");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setSubmitting(false);
    }
  }

  function onSelectHighlight(highlight: Highlight) {
    setActiveId(highlight.id);
    setSeekSec(highlight.startSec);
    playerRef.current?.seekTo(highlight.startSec);
  }

  function reset() {
    setStage("compose");
    setJob(null);
    setError(null);
    setActiveId(null);
    setSeekSec(null);
  }

  return (
    <main className="shell">
      <div className="atmosphere" aria-hidden />
      <header className="topbar">
        <p className="brand">Framecut</p>
        {stage !== "compose" ? (
          <button type="button" className="ghost-btn" onClick={reset}>
            New analysis
          </button>
        ) : null}
      </header>

      {stage === "compose" ? (
        <section className="compose stage-enter">
          <div className="hero-copy">
            <h1 className="brand-hero">Framecut</h1>
            <p className="lede">
              Drop a YouTube link or upload footage. Ask for highlights. Jump straight to the
              moments that matter.
            </p>
          </div>

          <form className="compose-form" onSubmit={onSubmit}>
            <div className="mode-toggle" role="tablist" aria-label="Source">
              <button
                type="button"
                role="tab"
                aria-selected={sourceMode === "youtube"}
                className={sourceMode === "youtube" ? "on" : ""}
                onClick={() => setSourceMode("youtube")}
              >
                YouTube
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={sourceMode === "upload"}
                className={sourceMode === "upload" ? "on" : ""}
                onClick={() => setSourceMode("upload")}
              >
                Upload
              </button>
            </div>

            {sourceMode === "youtube" ? (
              <label className="field">
                <span>YouTube URL</span>
                <input
                  value={youtubeUrl}
                  onChange={(e) => setYoutubeUrl(e.target.value)}
                  placeholder="https://www.youtube.com/watch?v=…"
                  required
                />
              </label>
            ) : (
              <label className="field file-field">
                <span>Video file</span>
                <input
                  type="file"
                  accept="video/*"
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                  required
                />
                {file ? <em>{file.name}</em> : <em>MP4, WebM, or MOV up to ~1 hour</em>}
              </label>
            )}

            <label className="field">
              <span>Prompt</span>
              <textarea
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                rows={4}
                required
              />
            </label>

            {error ? <p className="error">{error}</p> : null}

            <button className="cta" type="submit" disabled={submitting}>
              {submitting ? "Starting…" : "Analyze video"}
            </button>
          </form>
        </section>
      ) : null}

      {stage === "progress" && job ? (
        <section className="progress-panel stage-enter">
          <h2>Working the tape</h2>
          <p className="progress-message">{job.progress.message || "Queued"}</p>
          <div className="meter" aria-hidden>
            <div className="meter-fill" style={{ width: `${job.progress.percent}%` }} />
          </div>
          <p className="progress-meta">
            {Math.round(job.progress.percent)}%
            {job.progress.chunkTotal > 0
              ? ` · Chunk ${job.progress.chunkIndex}/${job.progress.chunkTotal}`
              : null}
          </p>
        </section>
      ) : null}

      {stage === "results" && job ? (
        <section className="results stage-enter">
          <div className="results-head">
            <div>
              <h2>Highlights</h2>
              <p className="muted">{job.prompt}</p>
            </div>
            {job.partial ? <p className="warn">Partial results — some chunks failed.</p> : null}
          </div>
          <div className="results-grid">
            <div className="player-wrap">
              <VideoPlayer
                ref={playerRef}
                mode={job.source === "youtube" ? "youtube" : "file"}
                youtubeId={job.youtubeId}
                mediaUrl={mediaAbsoluteUrl(job.mediaUrl)}
                activeStartSec={seekSec}
              />
            </div>
            <div className="list-wrap">
              <HighlightList job={job} activeId={activeId} onSelect={onSelectHighlight} />
            </div>
          </div>
        </section>
      ) : null}
    </main>
  );
}
