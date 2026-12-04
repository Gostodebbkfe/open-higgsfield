import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Assistir: Desafio do Bloco (3D, 90s)",
  description:
    "Curta animado 3D estilo Roblox, 90 segundos, vertical, com sons ambientes e legendas em português.",
};

const VIDEOS = [
  {
    id: "full",
    label: "1080×1920 · 90s · melhor qualidade",
    src: "/roblox-infantil/roblox-infantil-90s.mp4",
    bytes: "31 MB",
    download: "roblox-infantil-90s.mp4",
  },
  {
    id: "light",
    label: "720×1280 · 90s · carrega mais rápido",
    src: "/roblox-infantil/roblox-infantil-90s-720p.mp4",
    bytes: "11 MB",
    download: "roblox-infantil-90s-720p.mp4",
  },
] as const;

export default function AssistirPage() {
  return (
    <main className="watch">
      <header className="watch-head">
        <p className="watch-kicker">Animação 3D · estilo Roblox</p>
        <h1>Desafio do Bloco</h1>
        <p className="watch-sub">
          90 segundos, vertical (9:16), só sons ambientes e legendas em português. Seis fases: obby,
          martelo, trampolim, chuva de hambúrguer, foguete e pódio.
        </p>
      </header>

      <div className="watch-stage">
        {/* eslint-disable-next-line jsx-a11y/media-has-caption */}
        <video
          className="watch-video"
          src={VIDEOS[1].src}
          poster="/roblox-infantil/poster.jpg"
          controls
          playsInline
          preload="metadata"
        />
      </div>

      <div className="watch-actions">
        {VIDEOS.map((v) => (
          <a key={v.id} className="watch-btn" href={v.src} download={v.download}>
            <span>Baixar MP4</span>
            <small>{v.label}</small>
          </a>
        ))}
      </div>

      <p className="watch-note">
        Se o player acima não iniciar, use “Baixar MP4” — o arquivo também abre direto na galeria do
        celular.
      </p>

      <style>{`
        .watch {
          min-height: 100dvh;
          margin: 0 auto;
          padding: 32px 20px 56px;
          max-width: 560px;
          display: flex;
          flex-direction: column;
          gap: 20px;
          background:
            radial-gradient(120% 70% at 50% 0%, #1b3a63 0%, #0a1120 55%, #060a12 100%);
          color: #eef4ff;
          font-family: var(--font-ohf-inter), ui-sans-serif, system-ui, sans-serif;
        }
        .watch-head h1 {
          margin: 6px 0 8px;
          font-size: clamp(28px, 8vw, 38px);
          line-height: 1.05;
          letter-spacing: -0.02em;
        }
        .watch-kicker {
          margin: 0;
          font-size: 12px;
          letter-spacing: 0.16em;
          text-transform: uppercase;
          color: #7fd7a2;
          font-weight: 600;
        }
        .watch-sub {
          margin: 0;
          font-size: 15px;
          line-height: 1.55;
          color: #a9bad2;
        }
        .watch-stage {
          border-radius: 20px;
          overflow: hidden;
          background: #000;
          border: 1px solid rgba(255, 255, 255, 0.12);
          box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55);
          aspect-ratio: 9 / 16;
        }
        .watch-video {
          display: block;
          width: 100%;
          height: 100%;
          object-fit: contain;
          background: #000;
        }
        .watch-actions {
          display: grid;
          gap: 10px;
        }
        .watch-btn {
          display: flex;
          flex-direction: column;
          gap: 2px;
          padding: 14px 18px;
          border-radius: 14px;
          text-decoration: none;
          color: #08111f;
          background: linear-gradient(180deg, #8ef0b0, #3fd07f);
          font-weight: 700;
          font-size: 15px;
          transition: transform 120ms ease, filter 120ms ease;
        }
        .watch-btn:nth-child(2) {
          background: linear-gradient(180deg, #ffffff, #d5e0ee);
        }
        .watch-btn:hover {
          transform: translateY(-1px);
          filter: brightness(1.04);
        }
        .watch-btn small {
          font-weight: 500;
          font-size: 12px;
          opacity: 0.72;
        }
        .watch-note {
          margin: 0;
          font-size: 13px;
          line-height: 1.5;
          color: #8ea3bd;
        }
      `}</style>
    </main>
  );
}
