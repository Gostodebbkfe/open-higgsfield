import type { Metadata } from "next";
import localFont from "next/font/local";

import { OpenHiggsfieldApp } from "@/openhiggsfield/openhiggsfield-app";

import "@/openhiggsfield/openhiggsfield.css";

/* Fonte auto-hospedada (antes vinha de next/font/google, que falhava em
   ambientes sem acesso a fonts.googleapis.com e caía no fallback). */
const inter = localFont({
  src: "./fonts/inter-latin.woff2",
  variable: "--font-ohf-inter",
  display: "swap",
  fallback: ["ui-sans-serif", "system-ui", "sans-serif"],
});

/* Title, description and the Open Graph block all come from the root, which
   already describes this surface. Only the canonical link is route-specific. */
export const metadata: Metadata = {
  alternates: { canonical: "/" },
};

export default function OpenHiggsfieldPage() {
  return <OpenHiggsfieldApp fontClassName={inter.variable} />;
}
