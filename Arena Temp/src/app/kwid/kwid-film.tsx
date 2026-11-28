'use client';

import { useEffect, useRef, useState, type ChangeEvent } from 'react';

import {
  CAPTIONS_SRC,
  DOWNLOAD_NAME,
  DOWNLOAD_SRC,
  GITHUB_DOWNLOAD_URL,
  POSTER_SRC,
  VIDEO_SRC,
  film,
  formatTime,
  timings,
} from '@/kwid/data';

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
    <div className='kwid-row'>
      <span className='kwid-row-label'>{label}</span>
      <a href={href} download={download} target={download ? undefined : '_blank'} rel={download ? undefined : 'noreferrer'} className='kwid-row-url'>
        {href}
      </a>
      <button type='button' className='kwid-btn' onClick={() => void copy()}>
        {copied ? 'Copiado ✓' : 'Copiar'}
      </button>
    </div>
  );
}

export function KwidFilm() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const audioRef = useRef<HTMLAudioElement>(null);
  const objectUrlRef = useRef<string | null>(null);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState<number | null>(null);
  const [status, setStatus] = useState('Carregando metadados do MP4…');
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [audioName, setAudioName] = useState<string | null>(null);
  const [absolute, setAbsolute] = useState(DOWNLOAD_SRC);
  const [notesOpen, setNotesOpen] = useState(false);

  useEffect(() => {
    setAbsolute(new URL(DOWNLOAD_SRC, window.location.origin).toString());
    return () => {
      if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
    };
  }, []);

  function syncAudio() {
    const video = videoRef.current;
    const audio = audioRef.current;
    if (!video || !audio || !audioUrl) return;
    if (Math.abs(audio.currentTime - video.currentTime) > 0.12) audio.currentTime = video.currentTime;
  }

  function seek(to: number) {
    const video = videoRef.current;
    const audio = audioRef.current;
    if (!video) return;
    video.currentTime = to;
    if (audio && audioUrl) audio.currentTime = to;
    setTime(to);
    void video.play().catch(() => undefined);
    if (audio && audioUrl) void audio.play().catch(() => undefined);
  }

  function importNarration(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
    const url = URL.createObjectURL(file);
    objectUrlRef.current = url;
    setAudioUrl(url);
    setAudioName(file.name);
    const video = videoRef.current;
    if (video) {
      video.pause();
      video.currentTime = 0;
      video.muted = true;
    }
    setTime(0);
    setStatus(`Narração importada: ${file.name}. Validando duração e decodificação…`);
    event.target.value = '';
  }

  function clearImportedAudio() {
    if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
    objectUrlRef.current = null;
    setAudioUrl(null);
    setAudioName(null);
    const video = videoRef.current;
    if (video) {
      video.muted = false;
      video.pause();
      video.currentTime = 0;
    }
    setTime(0);
    setStatus('Áudio embutido restaurado; Reprodução reiniciada no zero.');
  }

  async function testPlayback() {
    const video = videoRef.current;
    if (!video) return;
    try {
      await video.play();
      setStatus('Reprodução permitida pelo navegador.');
    } catch (error) {
      const name = error instanceof DOMException ? error.name : '';
      setStatus(name === 'NotAllowedError'
        ? 'Reprodução bloqueada pelo navegador (autoplay/política de gesto). Use o play nativo.'
        : 'Falha de decodificação ou arquivo de vídeo ausente.');
    }
  }

  return (
    <main className='kwid' lang='pt-BR'>
      <header className='kwid-head'>
        <a className='kwid-back' href='/'><span aria-hidden>←</span> Estúdio</a>
        <span className='kwid-kicker'>3D TÉCNICO · 9:16 · 10,000 S</span>
        <h1>{film.title}</h1>
        <p className='kwid-lede'>{film.style} {film.technique}</p>
      </header>

      <div className='kwid-stage'>
        <div className='kwid-screen'>
          <video
            ref={videoRef}
            poster={POSTER_SRC}
            preload='metadata'
            controls
            playsInline
            onLoadedMetadata={(event) => {
              const d = event.currentTarget.duration;
              setDuration(d);
              setStatus(Math.abs(d - timings.duration) < 0.05
                ? `Áudio embutido carregado · ${d.toFixed(3)} s · ${timings.audio.samples} amostras`
                : `Atenção: duração ${d.toFixed(3)} s difere dos 10,000 s esperados.`);
            }}
            onError={() => setStatus('Arquivo de vídeo ausente ou não decodificável.')}
            onTimeUpdate={(event) => {
              setTime(event.currentTarget.currentTime);
              syncAudio();
            }}
            onSeeked={syncAudio}
            onPlay={() => {
              const audio = audioRef.current;
              if (audio && audioUrl) void audio.play().catch(() => setStatus('Áudio importado bloqueado pelo navegador.'));
            }}
            onPause={() => audioRef.current?.pause()}
          >
            <source src={VIDEO_SRC} type='video/mp4' />
            <track kind='captions' src={CAPTIONS_SRC} srcLang='pt-BR' label='Português' default />
            Seu navegador não reproduz vídeo HTML5. <a href={DOWNLOAD_SRC}>Baixe o MP4</a>.
          </video>
          {audioUrl && (
            <audio
              ref={audioRef}
              src={audioUrl}
              preload='metadata'
              onLoadedMetadata={(event) => {
                const d = event.currentTarget.duration;
                setStatus(Math.abs(d - timings.duration) < 0.25
                  ? `Narração importada · ${d.toFixed(3)} s · sincronizada ao vídeo`
                  : `Atenção: narração importada tem ${d.toFixed(3)} s; o vídeo tem 10,000 s.`);
              }}
              onError={() => setStatus('Arquivo de narração não decodificável (MP3/WAV).')}
            />
          )}
        </div>

        <div className='kwid-status' data-ready={duration !== null}>
          <span className='kwid-dot' aria-hidden />
          <span>{status}</span>
        </div>

        <div className='kwid-now'>
          <span>{formatTime(time)} / {formatTime(timings.duration)}</span>
          <span>{timings.frames} quadros · {timings.fps} fps</span>
        </div>

        <div className='kwid-audio-tools'>
          <label className='kwid-btn kwid-import'>
            Importar narração (MP3/WAV)
            <input type='file' accept='.mp3,.wav,audio/mpeg,audio/wav,audio/*' onChange={importNarration} />
          </label>
          {audioName && <button type='button' className='kwid-btn' onClick={clearImportedAudio}>Usar áudio embutido</button>}
          <button type='button' className='kwid-btn' onClick={() => void testPlayback()}>Testar reprodução</button>
          {audioName && <span className='kwid-audio-name'>{audioName}</span>}
        </div>

        <div className='kwid-actions'>
          <a className='kwid-primary' href={DOWNLOAD_SRC} download={DOWNLOAD_NAME}>Baixar MP4</a>
          <a className='kwid-btn' href={CAPTIONS_SRC} download>Legendas .vtt</a>
        </div>

        <LinkRow label='Link direto' href={absolute} download={DOWNLOAD_NAME} />
        <LinkRow label='Permanente' href={GITHUB_DOWNLOAD_URL} />
      </div>

      <section className='kwid-section'>
        <div className='kwid-section-head'>
          <h2>Fases medidas pela narração</h2>
          <span>toque para buscar</span>
        </div>
        <ol className='kwid-steps'>
          {timings.phrases.map((phrase, index) => (
            <li key={phrase.id}>
              <button type='button' onClick={() => seek(phrase.start)}>
                <span className='kwid-step-time'>{formatTime(phrase.start)}</span>
                <span className='kwid-step-body'>
                  <span className='kwid-step-phase'>FRASE {String(index + 1).padStart(2, '0')}</span>
                  <strong>{phrase.text}</strong>
                </span>
              </button>
            </li>
          ))}
        </ol>
      </section>

      <section className='kwid-section'>
        <div className='kwid-section-head'>
          <h2>Ficha técnica e limites</h2>
          <button type='button' className='kwid-btn' aria-expanded={notesOpen} onClick={() => setNotesOpen((open) => !open)}>
            {notesOpen ? 'Recolher' : 'Expandir'}
          </button>
        </div>
        {notesOpen && (
          <div className='kwid-notes'>
            <p>{film.identification}</p>
            <p>{film.specs.displacement_cm3} cm³ · {film.specs.cylinders} cilindros em linha · {film.specs.valves} válvulas · {film.specs.valvetrain} · {film.specs.timing}.</p>
            <p>Ordem de ignição {film.specs.firing_order}; cilindro 1 contado do lado da {film.specs.cylinder_1_side}. Movimento desacelerado para leitura, não RPM real.</p>
            <p>{film.caveat}</p>
          </div>
        )}
      </section>

      <footer className='kwid-foot'>
        <p>Narração exata, limites de frase medidos por energia RMS e WAV mestre de 480.000 amostras. Sem marcas de texto sobre agente, ferramenta ou modelo nos fotogramas.</p>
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
