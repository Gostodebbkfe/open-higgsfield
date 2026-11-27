import type { Metadata } from "next";

import { openGraphFor } from "@/site";

import { ShortFilm } from "./short-film";

import "./short.css";

const TITLE = "A invenção do Wi-Fi em 90 segundos";
const DESCRIPTION =
  "Quem inventou o Wi-Fi? Um Short vertical reconstrói cinco marcos: ALOHAnet, faixas ISM, a patente do CSIRO, o IEEE 802.11 e o nome Wi-Fi. Diálogo em duas vozes, geometria 3D e recuperação ativa.";

const POSTER = {
  url: "/shorts/poster.jpg",
  width: 1080,
  height: 1920,
  type: "image/jpeg",
  alt: "Linha do tempo luminosa verde-lima sobre a invenção do Wi-Fi.",
};

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: "/shorts/wifi" },
  openGraph: openGraphFor({ path: "/shorts/wifi", title: TITLE, description: DESCRIPTION, image: POSTER }),
};

export default function ShortWifiPage() {
  return <ShortFilm />;
}
