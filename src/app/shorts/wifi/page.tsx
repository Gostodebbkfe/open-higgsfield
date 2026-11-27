import type { Metadata } from "next";

import { openGraphFor } from "@/site";

import { ShortFilm } from "./short-film";

import "./short.css";

const TITLE = "Wi-Fi em 90 segundos";
const DESCRIPTION =
  "Um Short vertical de 90 segundos: pergunta, três ideias com analogia, trilha de conceitos e uma pergunta de recuperação. Geometria 3D animada e legendas cinéticas.";

const POSTER = {
  url: "/shorts/poster.jpg",
  width: 1080,
  height: 1920,
  type: "image/jpeg",
  alt: "Short vertical sobre Wi-Fi com ondas de rádio verde-lima em 3D.",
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
