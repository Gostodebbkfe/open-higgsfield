"use client";

import { useEffect, useRef, useState } from "react";

import {
  CAPTIONS_SRC,
  DOWNLOAD_NAME,
  DOWNLOAD_SRC,
  POSTER_SRC,
  VIDEO_SRC,
  chapterAt,
  chapters,
  film,
  formatTime,
  timings,
} from "@/wifi/data";

const ITEMS = chapters();

export function WifiFilm() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(timings.duration);
  const [transcriptOpen, setTranscriptOpen] = useState(false);
  const [promptsOpen, setPromptsOpen] = useState(false);
  /* Resolved after mount so server and client render identical markup. */
  const [absoluteDownload, setAbsoluteDownload] = useState(DOWNLOAD_SRC);
  const [copied, setCopied] = useState(false);
  const active = chapterAt(time, ITEMS);

  useEffect(() => {
    setAbsoluteDownload(new URL(DOWNLOAD_SRC, window.location.origin).toString());
  }, []);

  function seek(to: number) {
    const video = videoRef.current;
    if (!video) return;
    video.currentTime = to;
    setTime(to);
    void video.play().catch(() => undefined);
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(absoluteDownload);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2200);
    } catch {
      /* The URL stays visible below for manual copying. */
      setCopied(false);
    }
  }

  return (
    <main className="wifi" lang="pt-BR">
      <div className="wifi-noise" aria-hidden />

      <header className="wifi-head">
        <div className="wifi-row">
          <a className="wifi-back" href="/">
            <span aria-hidden>←</span> Voltar ao estúdio
          </a>
          <span className="wifi-brand">
            <i aria-hidden /> OPENHIGGSFIELD AI
          </span>
        </div>

        <p className="wifi-eyebrow">DOCUMENTÁRIO · 10 CAPÍTULOS · PT-BR · {film.year}</p>
        <h1>{film.title}</h1>
        <p className="wifi-lede">
          <strong>{film.subtitle}.</strong> {film.synopsis}
        </p>

        <dl className="wifi-meta">
          <div>
            <dt>Duração</dt>
            <dd>{formatTime(timings.duration)}</dd>
          </div>
          <div>
            <dt>Formato</dt>
            <dd>1280 × 720 · 24 fps</dd>
          </div>
          <div>
            <dt>Legendas</dt>
            <dd>Gravadas + .vtt</dd>
          </div>
          <div>
            <dt>Idioma</dt>
            <dd>Português (BR)</dd>
          </div>
        </dl>
      </header>

      <section className="wifi-stage" aria-label="Player do documentário">
        <div className="wifi-screen">
          <video
            ref={videoRef}
            className="wifi-video"
            poster={POSTER_SRC}
            preload="metadata"
            controls
            playsInline
            onTimeUpdate={(event) => setTime(event.currentTarget.currentTime)}
            onLoadedMetadata={(event) => setDuration(event.currentTarget.duration || timings.duration)}
            onEnded={() => setTime(timings.duration)}
          >
            <source src={VIDEO_SRC} type="video/mp4" />
            Seu navegador não reproduz vídeo HTML5. <a href={DOWNLOAD_SRC}>Baixe o MP4</a>.
          </video>
        </div>

        <div className="wifi-timeline" role="group" aria-label="Linha do tempo dos capítulos">
          {ITEMS.map((chapter, index) => (
            <button
              key={chapter.id}
              type="button"
              className="wifi-tick"
              data-active={index === active}
              style={{ flexGrow: chapter.end - chapter.start }}
              onClick={() => seek(chapter.start)}
              title={`${formatTime(chapter.start)} · ${chapter.year} — ${chapter.title}`}
              aria-label={`Ir para o capítulo ${index + 1}: ${chapter.title}`}
            >
              <span className="wifi-tick-fill" style={{ width: `${Math.min(100, Math.max(0, ((time - chapter.start) / (chapter.end - chapter.start)) * 100))}%` }} />
            </button>
          ))}
        </div>

        <div className="wifi-now">
          <span className="wifi-now-index">{String(active + 1).padStart(2, "0")} / {String(ITEMS.length).padStart(2, "0")}</span>
          <div className="wifi-now-copy">
            <span className="wifi-now-year">{ITEMS[active]!.year}</span>
            <h2>{ITEMS[active]!.title}</h2>
            <p>{ITEMS[active]!.kicker}</p>
          </div>
          <span className="wifi-now-time">{formatTime(time)} / {formatTime(duration)}</span>
        </div>

        <div className="wifi-actions">
          <a className="wifi-primary" href={DOWNLOAD_SRC} download={DOWNLOAD_NAME}>
            Baixar MP4
          </a>
          <a className="wifi-quiet" href={CAPTIONS_SRC} download>
            Legendas .vtt
          </a>
          <a className="wifi-quiet" href="/shorts/wifi">
            A invenção em 90 s
          </a>
          <span className="wifi-actions-note">As legendas já estão gravadas no vídeo.</span>
        </div>

        <div className="wifi-direct">
          <span className="wifi-direct-label">Link direto</span>
          <a className="wifi-direct-url" href={DOWNLOAD_SRC} download={DOWNLOAD_NAME}>
            {absoluteDownload}
          </a>
          <button type="button" className="wifi-toggle" onClick={() => void copyLink()}>
            {copied ? "Copiado ✓" : "Copiar link"}
          </button>
        </div>
      </section>

      <section className="wifi-section" aria-labelledby="wifi-chapters-title">
        <div className="wifi-section-head">
          <h2 id="wifi-chapters-title">Capítulos</h2>
          <span>Clique para ir ao ponto exato</span>
        </div>
        <ol className="wifi-chapter-grid">
          {ITEMS.map((chapter, index) => (
            <li key={chapter.id}>
              <button
                type="button"
                className="wifi-chapter"
                data-active={index === active}
                onClick={() => seek(chapter.start)}
              >
                <span className="wifi-thumb">
                  {/* Generated stills are already sized for the timeline; no image pipeline needed. */}
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={`/wifi/scenes/${chapter.image}`} alt="" loading="lazy" width={1280} height={720} />
                  <span className="wifi-thumb-time">{formatTime(chapter.start)}</span>
                </span>
                <span className="wifi-chapter-body">
                  <span className="wifi-chapter-top">
                    <span className="wifi-chapter-year">{chapter.year}</span>
                    <span className="wifi-chapter-no">{String(index + 1).padStart(2, "0")}</span>
                  </span>
                  <strong>{chapter.title}</strong>
                  <span className="wifi-chapter-kicker">{chapter.kicker}</span>
                  <span className="wifi-chapter-fact">{chapter.fact}</span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      </section>

      <section className="wifi-section" aria-labelledby="wifi-script-title">
        <div className="wifi-section-head">
          <h2 id="wifi-script-title">Roteiro completo</h2>
          <button
            type="button"
            className="wifi-toggle"
            aria-expanded={transcriptOpen}
            aria-controls="wifi-transcript"
            onClick={() => setTranscriptOpen((open) => !open)}
          >
            {transcriptOpen ? "Recolher" : "Expandir"}
          </button>
        </div>
        {transcriptOpen && (
          <ol className="wifi-transcript" id="wifi-transcript">
            {ITEMS.map((chapter) => (
              <li key={chapter.id}>
                <button type="button" onClick={() => seek(chapter.voiceStart)}>
                  <span>{formatTime(chapter.voiceStart)}</span>
                  <span className="wifi-transcript-year">{chapter.year}</span>
                </button>
                <p>{chapter.narration}</p>
              </li>
            ))}
          </ol>
        )}
      </section>

      <section className="wifi-section" aria-labelledby="wifi-making-title">
        <div className="wifi-section-head">
          <h2 id="wifi-making-title">Como foi feito</h2>
          <button
            type="button"
            className="wifi-toggle"
            aria-expanded={promptsOpen}
            aria-controls="wifi-prompts"
            onClick={() => setPromptsOpen((open) => !open)}
          >
            {promptsOpen ? "Ocultar prompts" : "Ver os 10 prompts"}
          </button>
        </div>
        <p className="wifi-copy">
          Um prompt por capítulo gerou uma imagem; um roteiro em português virou narração; o
          renderizador compôs fotogramas, legendas e áudio com Pillow, NumPy e ffmpeg. Tudo de que
          o build precisa está versionado aqui — nenhum serviço externo é chamado para montar o
          filme. A identidade é a do estúdio: fundo <code>#0a0a0b</code>, acento <code>#d1fe17</code>,
          Inter.
        </p>
        <pre className="wifi-command">.venv/bin/python scripts/wifi-video/render.py</pre>
        {promptsOpen && (
          <ol className="wifi-prompts" id="wifi-prompts">
            {ITEMS.map((chapter) => (
              <li key={chapter.id}>
                <span>{chapter.year}</span>
                <p>{chapter.prompt}</p>
              </li>
            ))}
          </ol>
        )}
      </section>

      <section className="wifi-section" aria-labelledby="wifi-sources-title">
        <div className="wifi-section-head">
          <h2 id="wifi-sources-title">Fontes</h2>
          <span>{film.sources.length} referências</span>
        </div>
        <ul className="wifi-sources">
          {film.sources.map((source) => (
            <li key={source.url}>
              <a href={source.url} target="_blank" rel="noreferrer">
                <span aria-hidden>↗</span> {source.label}
              </a>
            </li>
          ))}
        </ul>
        <p className="wifi-copy wifi-small">
          A cronologia do Wi-Fi tem mais de um marco defendido por fontes diferentes (a patente de
          Lamarr é precursora, não componente direto; o WaveLAN é descrito ora em 1988, ora em
          1990–91). O roteiro adota as datas mais citadas e mantém a autoria coletiva.
        </p>
      </section>

      <footer className="wifi-foot">
        <span className="wifi-brand">
          <i aria-hidden /> OPENHIGGSFIELD AI
        </span>
        <ul>
          {film.credits.map((credit) => (
            <li key={credit}>{credit}</li>
          ))}
        </ul>
      </footer>
    </main>
  );
}
