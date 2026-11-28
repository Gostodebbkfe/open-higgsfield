import type { Metadata } from "next";

import { openGraphFor } from "@/site";

import { WifiFilm } from "./wifi-film";

import "./wifi.css";

const TITLE = "Como o Wi-Fi foi inventado";
const DESCRIPTION =
  "Um documentário curto em dez capítulos: o espectro livre de 1985, a ALOHAnet, a patente do CSIRO, o padrão IEEE 802.11 e a marca criada em 1999.";

/* The poster is a frame of the film itself, so the share card and the player
   agree instead of falling back to the studio's generic OG image. */
const POSTER = {
  url: "/wifi/poster.jpg",
  width: 1280,
  height: 720,
  type: "image/jpeg",
  alt: "Arcos de sinal verde-lima saindo de um roteador preto, com o título Como o Wi-Fi foi inventado.",
};

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: "/wifi" },
  openGraph: openGraphFor({ path: "/wifi", title: `${TITLE} — OpenHiggsfield AI`, description: DESCRIPTION, image: POSTER }),
};

export default function WifiPage() {
  return <WifiFilm />;
}
