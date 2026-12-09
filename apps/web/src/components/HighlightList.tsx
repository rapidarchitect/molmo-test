"use client";

import { useState } from "react";
import {
  formatTimestamp,
  uploadTimestampHash,
  youtubeTimestampUrl,
} from "@/lib/api";
import type { Highlight, Job } from "@/lib/types";

type Props = {
  job: Job;
  activeId: string | null;
  onSelect: (highlight: Highlight) => void;
};

export function HighlightList({ job, activeId, onSelect }: Props) {
  const [copiedId, setCopiedId] = useState<string | null>(null);

  async function copyLink(highlight: Highlight) {
    let link = "";
    if (job.source === "youtube" && job.youtubeUrl) {
      link = youtubeTimestampUrl(job.youtubeUrl, highlight.startSec);
    } else if (typeof window !== "undefined") {
      link = `${window.location.origin}${window.location.pathname}?job=${job.id}${uploadTimestampHash(highlight.startSec)}`;
    }
    try {
      await navigator.clipboard.writeText(link);
      setCopiedId(highlight.id);
      setTimeout(() => setCopiedId(null), 1400);
    } catch {
      setCopiedId(null);
    }
  }

  if (!job.highlights.length) {
    return (
      <div className="empty-highlights">
        <p>No highlights matched this prompt.</p>
        {job.partial ? <p className="muted">Some chunks failed during analysis.</p> : null}
      </div>
    );
  }

  return (
    <ul className="highlight-list">
      {job.highlights.map((h, index) => {
        const active = h.id === activeId;
        return (
          <li
            key={h.id}
            className={`highlight-item ${active ? "active" : ""}`}
            style={{ animationDelay: `${index * 45}ms` }}
          >
            <button type="button" className="highlight-main" onClick={() => onSelect(h)}>
              <span className="time-badge">{formatTimestamp(h.startSec)}</span>
              <span className="highlight-copy">
                <span className="highlight-title">{h.title}</span>
                <span className="highlight-summary">{h.summary}</span>
              </span>
            </button>
            <button
              type="button"
              className="copy-btn"
              onClick={() => void copyLink(h)}
              aria-label="Copy timestamp link"
            >
              {copiedId === h.id ? "Copied" : "Copy link"}
            </button>
          </li>
        );
      })}
    </ul>
  );
}
