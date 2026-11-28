import type { Metadata } from 'next';

import { openGraphFor } from '@/site';

import { SaciFilm } from './saci-film';

import './saci.css';

const TITLE = 'A história do Saci em 90 segundos';
const DESCRIPTION =
  'Um vídeo vertical em paper cutout que reconstrói a história do Saci-Pererê: raiz guarani, matriz africana, gorro europeu, Monteiro Lobato e o Dia do Saci.';

const POSTER = {
  url: '/saci/poster.jpg',
  width: 1080,
  height: 1920,
  type: 'image/jpeg',
  alt: 'Saci em redemoinho de folhas de papel recortado.',
};

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/saci' },
  openGraph: openGraphFor({ path: '/saci', title: TITLE, description: DESCRIPTION, image: POSTER }),
};

export default function SaciPage() {
  return <SaciFilm />;
}
