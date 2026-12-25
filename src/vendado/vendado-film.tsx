"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { FilmPlayer, type Snapshot } from "./film/player";
import { SHOTS, TOTAL_DURATION, shotAt, stepCount } from "./film/timeline";

/* Bumped by hand whenever the picture changes, so a stale tab is obvious. */
const FILM_REVISION = "rev 8 · low poly";

/* Dev only: an open tab keeps its already-built scene graph, because the player
   builds the world once inside an effect. Accepting the film modules here makes
   an edit reload the page instead of leaving a stale set on screen. */
const hot = (import.meta as unknown as { hot?: { accept: (deps: string[], cb: () => void) => void } }).hot;
if (hot && typeof window !== "undefined") {
  hot.accept(["./film/world", "./film/timeline", "./film/textures", "./film/player", "./film/canvas2d"], () => {
    window.location.reload();
  });
}

const INITIAL: Snapshot = {
  time: 0,
  duration: TOTAL_DURATION,
  playing: false,
  ready: false,
  shotIndex: 0,
  shotId: SHOTS[0].id,
  shotLabel: SHOTS[0].label,
  steps: 0,
  ended: false,
  recording: false,
  fps: 0,
  gl: "WebGL",
  mode: "webgl",
  note: null,
  error: null,
};

function clock(seconds: number) {
  const safe = Math.max(0, seconds);
  const m = Math.floor(safe / 60);
  const s = Math.floor(safe % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

/** Word timings are proportional to word length — close enough to the take. */
function captionWords(text: string, progress: number) {
  const words = text.split(/\s+/).filter(Boolean);
  const weights = words.map((word) => Math.max(2, word.replace(/[^\p{L}\p{N}]/gu, "").length + 1));
  const total = weights.reduce((a, b) => a + b, 0) || 1;
  let acc = 0;
  const ends = weights.map((weight) => {
    acc += weight;
    return acc / total;
  });
  let started = false;
  return words.map((word, index) => {
    const done = progress >= ends[index];
    const active = !done && !started && (index === 0 || progress >= ends[index - 1]);
    if (active) started = true;
    return { word, state: done ? "done" : active ? "active" : "idle" };
  });
}

function clamp01(value: number) {
  return Math.max(0, Math.min(1, value));
}

function Overlays({
  time,
  captions,
  mode,
}: {
  time: number;
  captions: boolean;
  mode: "webgl" | "canvas2d";
}) {
  const { shot, local } = shotAt(time);
  const cue = shot.overlays.find((entry) => local >= entry.from && local < entry.to);
  const fade = (from: number, to: number) => clamp01(Math.min((local - from) / 0.45, (to - local) / 0.6));

  const voice = shot.voice;
  const captionFrom = voice ? Math.max(0, voice.at - 0.15) : (shot.caption?.from ?? 0);
  const captionTo = voice ? voice.at + voice.length - 0.15 : (shot.caption?.to ?? 0);
  const captionVisible =
    captions && shot.caption && local >= captionFrom && local <= captionTo + 0.25;
  const progress = (local - captionFrom) / Math.max(0.001, captionTo - captionFrom);
  const words = shot.caption ? captionWords(shot.caption.text, progress) : [];

  return (
    <div className="vd-overlays" aria-hidden="true">
      {cue && cue.kind === "title" ? (
        <div className="vd-titlecard" style={{ opacity: fade(cue.from, cue.to) }}>
          <span className="vd-titlecard__kicker">curta 3d · episódio 1</span>
          <strong>{cue.title}</strong>
          <span className="vd-titlecard__sub">{cue.subtitle}</span>
        </div>
      ) : null}

      {cue && cue.kind === "crt" && mode === "canvas2d" ? (
        <div className="vd-crt" style={{ opacity: fade(cue.from, cue.to) }}>
          <span className="vd-crt__kicker">transmissão de emergência</span>
          <strong className="vd-crt__main" data-text={cue.text}>
            {cue.text}
          </strong>
          {cue.sub ? <span className="vd-crt__sub">{cue.sub}</span> : null}
        </div>
      ) : null}

      {cue && cue.kind === "steps" ? (
        <div className="vd-steps" style={{ opacity: fade(cue.from, cue.to) }}>
          <span className="vd-steps__label">passos</span>
          <span className="vd-steps__value">{String(stepCount(local)).padStart(2, "0")}</span>
          <span className="vd-steps__total">/ 12</span>
          <span className="vd-steps__bars">
            {Array.from({ length: 12 }, (_, i) => (
              <i key={i} className={i < stepCount(local) ? "is-hit" : undefined} />
            ))}
          </span>
        </div>
      ) : null}

      {cue && cue.kind === "endcard" ? (
        <div className="vd-endcard" style={{ opacity: fade(cue.from, cue.to) }}>
          <span className="vd-endcard__kicker">continua</span>
          <strong>{cue.title}</strong>
          <span className="vd-endcard__line">{cue.line}</span>
        </div>
      ) : null}

      {shot.id === "fim" ? (
        <div className="vd-blackout" style={{ opacity: Math.min(0.82, clamp01((local - 4.4) / 2.2)) }} />
      ) : null}
      {shot.id === "abertura" ? (
        <div className="vd-blackout" style={{ opacity: 1 - clamp01(local / 2.4) }} />
      ) : null}

      {captionVisible ? (
        <p className="vd-caption" aria-live="polite">
          {words.map((entry, index) => (
            <span key={`${entry.word}-${index}`} className={`vd-caption__word is-${entry.state}`}>
              {entry.word}{" "}
            </span>
          ))}
        </p>
      ) : null}
    </div>
  );
}

export function VendadoFilm() {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const playerRef = useRef<FilmPlayer | null>(null);
  const startedRef = useRef(false);
  const [snapshot, setSnapshot] = useState<Snapshot>(INITIAL);
  const [started, setStarted] = useState(false);
  const [muted, setMuted] = useState(false);
  const [captions, setCaptions] = useState(true);
  const [failure, setFailure] = useState<string | null>(null);
  const [recording, setRecording] = useState(false);
  const [saving, setSaving] = useState(false);
  const [exposure, setExposure] = useState(1.35);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    let player: FilmPlayer | null = null;
    try {
      const force2D = new URLSearchParams(window.location.search).has("2d");
      player = new FilmPlayer(host, setSnapshot, { force2D });
    } catch {
      setFailure(
        "Seu navegador não conseguiu abrir o WebGL, que é o que desenha o filme. Tente Chrome, Edge, Firefox ou Safari atualizados.",
      );
      return;
    }
    playerRef.current = player;
    return () => {
      player?.dispose();
      playerRef.current = null;
    };
  }, []);

  useEffect(() => {
    playerRef.current?.setMuted(muted);
  }, [muted]);

  const finishRecording = useCallback(async () => {
    const player = playerRef.current;
    if (!player || !player.isRecording) return;
    setSaving(true);
    const blob = await player.stopRecording();
    setSaving(false);
    setRecording(false);
    if (!blob) return;
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "mundo-vendado-ep1.webm";
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  }, []);

  useEffect(() => {
    if (snapshot.ended && playerRef.current?.isRecording) void finishRecording();
  }, [snapshot.ended, finishRecording]);

  const start = useCallback(async () => {
    startedRef.current = true;
    setStarted(true);
    await playerRef.current?.play();
  }, []);

  const toggle = useCallback(async () => {
    const player = playerRef.current;
    if (!player) return;
    if (!startedRef.current) {
      await start();
      return;
    }
    if (snapshot.ended) {
      player.seek(0);
      await player.play();
      return;
    }
    await player.toggle();
  }, [snapshot.ended, start]);

  const seek = useCallback((time: number) => {
    playerRef.current?.seek(time);
  }, []);

  const seekShot = useCallback((index: number) => {
    playerRef.current?.seekShot(index);
  }, []);

  const record = useCallback(async () => {
    const player = playerRef.current;
    if (!player) return;
    if (!player.canRecord()) {
      setFailure("Este navegador não permite gravar o canvas em vídeo. Chrome e Edge gravam em .webm.");
      return;
    }
    const ok = await player.startRecording();
    if (!ok) return;
    setRecording(true);
    setStarted(true);
    startedRef.current = true;
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA")) return;
      if (event.code === "Space") {
        event.preventDefault();
        void toggle();
      } else if (event.code === "ArrowRight") {
        seek(Math.min(TOTAL_DURATION - 0.1, snapshot.time + 5));
      } else if (event.code === "ArrowLeft") {
        seek(Math.max(0, snapshot.time - 5));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [seek, snapshot.time, toggle]);

  const progressPercent = (snapshot.time / snapshot.duration) * 100;

  return (
    <main className="vd">
      <header className="vd-head">
        <div className="vd-head__brand">
          <span className="vd-dot" />
          openhiggsfield <span className="vd-head__sep">/</span> curta 3d
        </div>
        <h1>
          Mundo Vendado <em>Ep. 1</em>
        </h1>
        <p className="vd-head__sub">
          Sombra, rádio e tacto: uma releitura em 3D do suspense de olhos vendados. Cena gerada em tempo
          real, som sintetizado no navegador.
        </p>
      </header>

      <div className="vd-body">
        <section className="vd-stagewrap">
          <div className="vd-stage">
            <div ref={hostRef} className="vd-canvas-host" />

            <div className="vd-grade" aria-hidden="true" />
            <div className="vd-vignette" aria-hidden="true" />
            <div className="vd-grain" aria-hidden="true" />

            <Overlays time={snapshot.time} captions={captions} mode={snapshot.mode} />

            {!started ? (
              <div className="vd-poster">
                <span className="vd-poster__kicker">curta 3d · 1:25 · pt-br</span>
                <strong className="vd-poster__title">Mundo Vendado</strong>
                <span className="vd-poster__sub">Episódio 1 — O Início</span>
                <button type="button" className="vd-playbig" onClick={start} disabled={Boolean(failure)}>
                  <PlayIcon />
                  <span>{failure ? "WebGL indisponível" : "Assistir com som"}</span>
                </button>
                <span className="vd-poster__note">use fones — o filme é quase todo silêncio</span>
              </div>
            ) : null}

            {recording ? (
              <div className="vd-rec">
                <span /> gravando
              </div>
            ) : null}

            {failure || snapshot.error ? (
              <p className="vd-failure">{failure ?? snapshot.error}</p>
            ) : null}

            {snapshot.mode === "canvas2d" ? (
              <p className="vd-compat" title={snapshot.note ?? undefined}>
                modo compatibilidade · sem WebGL · {FILM_REVISION}
              </p>
            ) : null}
          </div>

          <div className="vd-transport">
            <button
              type="button"
              className="vd-iconbtn"
              onClick={toggle}
              aria-label={snapshot.playing ? "Pausar" : "Reproduzir"}
            >
              {snapshot.playing ? <PauseIcon /> : <PlayIcon />}
            </button>

            <div className="vd-track">
              <div className="vd-track__ticks" aria-hidden="true">
                {SHOTS.map((shot, index) => (
                  <i
                    key={shot.id}
                    className={index === snapshot.shotIndex ? "is-current" : undefined}
                    style={{
                      left: `${(SHOTS.slice(0, index).reduce((sum, entry) => sum + entry.duration, 0) / TOTAL_DURATION) * 100}%`,
                      width: `${(shot.duration / TOTAL_DURATION) * 100}%`,
                    }}
                  />
                ))}
              </div>
              <input
                className="vd-range"
                type="range"
                min={0}
                max={snapshot.duration}
                step={0.05}
                value={snapshot.time}
                onChange={(event) => seek(Number(event.target.value))}
                aria-label="Linha do tempo do filme"
                style={{ ["--vd-progress" as string]: `${progressPercent}%` }}
              />
            </div>

            <span className="vd-time">
              {clock(snapshot.time)} <i>/</i> {clock(snapshot.duration)}
            </span>

            <button
              type="button"
              className="vd-chip"
              onClick={() => setCaptions((value) => !value)}
              aria-pressed={captions}
            >
              CC
            </button>
            <button
              type="button"
              className="vd-chip"
              onClick={() => setMuted((value) => !value)}
              aria-pressed={!muted}
              aria-label={muted ? "Ativar som" : "Silenciar"}
            >
              {muted ? "som off" : snapshot.ready ? "som on" : "som…"}
            </button>
            <button
              type="button"
              className="vd-chip vd-chip--record"
              onClick={record}
              disabled={recording || saving}
            >
              {saving ? "salvando" : recording ? "gravando…" : "gravar vídeo"}
            </button>
          </div>
        </section>

        <aside className="vd-side">
          <div className="vd-side__now">
            <span className="vd-side__label">plano {String(snapshot.shotIndex + 1).padStart(2, "0")}</span>
            <strong>{snapshot.shotLabel}</strong>
          </div>

          <ol className="vd-chapters">
            {SHOTS.map((shot, index) => (
              <li key={shot.id}>
                <button
                  type="button"
                  className={index === snapshot.shotIndex ? "is-active" : undefined}
                  onClick={() => seekShot(index)}
                >
                  <span className="vd-chapters__index">{String(index + 1).padStart(2, "0")}</span>
                  <span className="vd-chapters__name">{shot.label}</span>
                  <span className="vd-chapters__time">
                    {clock(SHOTS.slice(0, index).reduce((sum, entry) => sum + entry.duration, 0))}
                  </span>
                </button>
              </li>
            ))}
          </ol>

          <div className="vd-bright">
            <label htmlFor="vd-bright">brilho</label>
            <input
              id="vd-bright"
              type="range"
              min={0.6}
              max={2.4}
              step={0.05}
              value={exposure}
              onChange={(event) => {
                const value = Number(event.target.value);
                setExposure(value);
                playerRef.current?.setExposure(value);
              }}
            />
            <span>{exposure.toFixed(2)}×</span>
          </div>

          <div className="vd-side__note">
            <p>
              Nove planos, uma câmera e nenhum arquivo de vídeo: o cenário, o personagem e a luz são
              construídos em Three.js a cada quadro. A trilha é ruído e oscilador em WebAudio.
            </p>
            <p className="vd-side__status" aria-live="polite">
              <span data-on={snapshot.playing || undefined} />
              {snapshot.gl} · {snapshot.fps || "—"} fps · som {snapshot.ready ? "pronto" : "carregando"} ·{" "}
              {FILM_REVISION}
            </p>
            <p className="vd-side__hint">
              <kbd>espaço</kbd> play/pause · <kbd>←</kbd> <kbd>→</kbd> 5s ·{" "}
              <a href="?2d">forçar modo 2D</a>
            </p>
          </div>
        </aside>
      </div>
    </main>
  );
}

function PlayIcon() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
      <path d="M8 5.5v13l11-6.5-11-6.5Z" fill="currentColor" />
    </svg>
  );
}

function PauseIcon() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
      <path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z" fill="currentColor" />
    </svg>
  );
}
