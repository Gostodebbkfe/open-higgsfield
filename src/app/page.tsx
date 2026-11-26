import type { Metadata } from "next";
import localFont from "next/font/local";

import { OpenHiggsfieldApp } from "@/openhiggsfield/openhiggsfield-app";

import "@/openhiggsfield/openhiggsfield.css";

/* Self-hosted Inter: the same variable font the /wifi film is rendered with.
   Keeping it in the repo removes a build-time fetch from Google Fonts, so the
   studio and the screening room build identically offline. */
const inter = localFont({
  src: "../../public/wifi/Inter.ttf",
  variable: "--font-ohf-inter",
  weight: "100 900",
  display: "swap",
});

/* Title, description and the Open Graph block all come from the root, which
   already describes this surface. Only the canonical link is route-specific. */
export const metadata: Metadata = {
  alternates: { canonical: "/" },
};

export default function OpenHiggsfieldPage() {
  return <OpenHiggsfieldApp fontClassName={inter.variable} />;
}
