import type { Metadata } from "next";

import { VendadoFilm } from "@/vendado/vendado-film";

import "@/vendado/vendado.css";

export const metadata: Metadata = {
  title: "Mundo Vendado — Ep. 1 (curta 3D)",
  description:
    "Releitura em animação 3D de um suspense de olhos vendados: nove planos, câmera em tempo real e som sintetizado no navegador.",
  alternates: { canonical: "/vendado" },
  openGraph: {
    title: "Mundo Vendado — Ep. 1 (curta 3D)",
    description:
      "Nove planos, uma câmera e nenhum arquivo de vídeo: cenário, personagem e luz construídos em Three.js a cada quadro.",
    url: "/vendado",
  },
};

export default function VendadoPage() {
  return <VendadoFilm />;
}
