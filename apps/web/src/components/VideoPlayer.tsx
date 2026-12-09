"use client";

import { useEffect, useImperativeHandle, useRef, forwardRef } from "react";

export type VideoPlayerHandle = {
  seekTo: (seconds: number) => void;
};

type Props = {
  mode: "youtube" | "file";
  youtubeId?: string | null;
  mediaUrl?: string | null;
  activeStartSec?: number | null;
};

declare global {
  interface Window {
    YT?: {
      Player: new (
        el: HTMLElement,
        opts: {
          videoId: string;
          playerVars?: Record<string, number | string>;
          events?: { onReady?: () => void };
        },
      ) => {
        seekTo: (seconds: number, allowSeekAhead: boolean) => void;
        destroy: () => void;
      };
    };
    onYouTubeIframeAPIReady?: () => void;
  }
}

function loadYoutubeApi(): Promise<void> {
  if (typeof window === "undefined") return Promise.resolve();
  if (window.YT?.Player) return Promise.resolve();
  return new Promise((resolve) => {
    const existing = document.querySelector('script[src="https://www.youtube.com/iframe_api"]');
    if (existing) {
      const prev = window.onYouTubeIframeAPIReady;
      window.onYouTubeIframeAPIReady = () => {
        prev?.();
        resolve();
      };
      return;
    }
    window.onYouTubeIframeAPIReady = () => resolve();
    const script = document.createElement("script");
    script.src = "https://www.youtube.com/iframe_api";
    document.body.appendChild(script);
  });
}

export const VideoPlayer = forwardRef<VideoPlayerHandle, Props>(function VideoPlayer(
  { mode, youtubeId, mediaUrl, activeStartSec },
  ref,
) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const ytHostRef = useRef<HTMLDivElement>(null);
  const ytPlayerRef = useRef<{
    seekTo: (seconds: number, allowSeekAhead: boolean) => void;
    destroy: () => void;
  } | null>(null);

  useImperativeHandle(ref, () => ({
    seekTo(seconds: number) {
      if (mode === "file" && videoRef.current) {
        videoRef.current.currentTime = seconds;
        void videoRef.current.play();
        return;
      }
      ytPlayerRef.current?.seekTo(seconds, true);
    },
  }));

  useEffect(() => {
    if (mode !== "youtube" || !youtubeId || !ytHostRef.current) return;
    let cancelled = false;
    void loadYoutubeApi().then(() => {
      if (cancelled || !ytHostRef.current || !window.YT?.Player) return;
      ytPlayerRef.current?.destroy();
      ytPlayerRef.current = new window.YT.Player(ytHostRef.current, {
        videoId: youtubeId,
        playerVars: {
          enablejsapi: 1,
          rel: 0,
          modestbranding: 1,
        },
        events: {
          onReady: () => {
            if (activeStartSec != null) {
              ytPlayerRef.current?.seekTo(activeStartSec, true);
            }
          },
        },
      });
    });
    return () => {
      cancelled = true;
      ytPlayerRef.current?.destroy();
      ytPlayerRef.current = null;
    };
  }, [mode, youtubeId]);

  useEffect(() => {
    if (activeStartSec == null) return;
    if (mode === "file" && videoRef.current) {
      videoRef.current.currentTime = activeStartSec;
      void videoRef.current.play();
    } else {
      ytPlayerRef.current?.seekTo(activeStartSec, true);
    }
  }, [activeStartSec, mode]);

  if (mode === "file") {
    return (
      <video
        ref={videoRef}
        className="player-surface"
        src={mediaUrl || undefined}
        controls
        playsInline
      />
    );
  }

  return <div ref={ytHostRef} className="player-surface yt-host" />;
});
