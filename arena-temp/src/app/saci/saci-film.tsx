'use client';

import { useEffect, useRef, useState } from 'react';

import {
  CAPTIONS_SRC,
  DOWNLOAD_NAME,
  DOWNLOAD_SRC,
  GITHUB_DOWNLOAD_URL,
  POSTER_SRC,
  VIDEO_SRC,
  chapterAt,
  chapters,
  film,
  formatTime,
  timings,
} from '@/saci/data';

const ITEMS = chapters();

function LinkRow({ label, href, download }: { label: string; href: string; download?: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(href);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2200);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className='saci-row'>
      <span className='saci-row-label'>{label}</span>
      <a href={href} download={download} target={download ? undefined : '_blank'}
         rel={download ? undefined : 'noreferrer'} className='saci-row-url'>
        {href}
      </a>
      <button type='button' className='saci-btn' onClick={() => void copy()}>
        {copied ? 'Copiado ✓' : 'Copiar'}
      </button>
    </div>
  );
}

export function SaciFilm() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [time, setTime] = useState(0);
  const [absolute, setAbsolute] = useState(DOWNLOAD_SRC);
  const [scriptOpen, setScriptOpen] = useState(false);
  const active = chapterAt(time, ITEMS);

  useEffect(() => {
    setAbsolute(new URL(DOWNLOAD_SRC, window.location.origin).toString());
  }, []);

  function seek(to: number) {
    const video = videoRef.current;
    if (!video) return;
    video.currentTime = to;
    setTime(to);
    void video.play().catch(() => undefined);
  }

  return (
    <main className='saci' lang='pt-BR'>
      <header className='saci-head'>
        <a className='saci-back' href='/'><span aria-hidden>←</span> Estúdio</a>
        <span className='saci-kicker'>PAPER CUTOUT · 9:16 · 90 S</span>
        <h1>{film.title}</h1>
        <p className='saci-lede'>{film.style} {film.technique}</p>
      </header>

      <div className='saci-stage'>
        <div className='saci-screen'>
          <video
            ref={videoRef}
            poster={POSTER_SRC}
            preload='metadata'
            controls
            playsInline
            onTimeUpdate={(event) => setTime(event.currentTarget.currentTime)}
          >
            <source src={VIDEO_SRC} type='video/mp4' />
            Seu navegador não reproduz vídeo HTML5. <a href={DOWNLOAD_SRC}>Baixe o MP4</a>.
          </video>
        </div>

        <div className='saci-now'>
          <span>{String(active + 1).padStart(2, '0')} / {String(ITEMS.length).padStart(2, '0')}</span>
          <strong>{ITEMS[active]!.title}</strong>
          <span>{formatTime(time)} / {formatTime(timings.duration)}</span>
        </div>

        <div className='saci-actions'>
          <a className='saci-primary' href={DOWNLOAD_SRC} download={DOWNLOAD_NAME}>Baixar MP4</a>
          <a className='saci-btn' href={CAPTIONS_SRC} download>Legendas .vtt</a>
        </div>

        <LinkRow label='Link direto' href={absolute} download={DOWNLOAD_NAME} />
        <LinkRow label='Permanente' href={GITHUB_DOWNLOAD_URL} />
      </div>

      <section className='saci-section'>
        <div className='saci-section-head'>
          <h2>{ITEMS.length} camadas</h2>
          <span>toque para ir ao ponto</span>
        </div>
        <ol className='saci-steps'>
          {ITEMS.map((chapter, index) => (
            <li key={chapter.id}>
              <button type='button' data-active={index === active} onClick={() => seek(chapter.start)}>
                <span className='saci-step-time'>{formatTime(chapter.start)}</span>
                <span className='saci-step-body'>
                  <span className='saci-step-phase'>{chapter.phase}</span>
                  <strong>{chapter.title}</strong>
                  <span className='saci-step-analogy'>{chapter.analogy}</span>
                  <span className='saci-step-fact'>{chapter.fact}</span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      </section>

      <section className='saci-section'>
        <div className='saci-section-head'>
          <h2>Roteiro</h2>
          <button type='button' className='saci-btn' aria-expanded={scriptOpen}
                  onClick={() => setScriptOpen((open) => !open)}>
            {scriptOpen ? 'Recolher' : 'Expandir'}
          </button>
        </div>
        {scriptOpen && (
          <ol className='saci-script'>
            {ITEMS.map((chapter) => (
              <li key={chapter.id}>
                <button type='button' onClick={() => seek(chapter.voiceStart)}>
                  {formatTime(chapter.voiceStart)} · {chapter.phase}
                </button>
                <div className='saci-dialogue'>
                  {(chapter.lines ?? []).map((line) => (
                    <p key={`${chapter.id}-${line.start}`}>
                      <span>Narração</span>{line.text}
                    </p>
                  ))}
                </div>
              </li>
            ))}
          </ol>
        )}
      </section>

      <footer className='saci-foot'>
        <p>Seis cenas em papel recortado, com fichas de data, trilha de conceitos e recuperação ativa. Sem marcas de texto nos fotogramas.</p>
        <ul>
          {film.sources.map((source) => (
            <li key={source.url}>
              <a href={source.url} target='_blank' rel='noreferrer'>{source.label} ↗</a>
            </li>
          ))}
        </ul>
      </footer>
    </main>
  );
}
