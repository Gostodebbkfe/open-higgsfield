import type { Metadata } from 'next';

import { openGraphFor } from '@/site';

import { KwidFilm } from './kwid-film';

import './kwid.css';

const TITLE = 'Como funciona o motor do Kwid em 10 segundos?';
const DESCRIPTION =
  'Animação técnica 3D do motor 1.0 SCe B4D do Renault Kwid 2020: três pistões, bielas, virabrequim, corrente de distribuição e 12 válvulas.';

const POSTER = {
  url: '/kwid/poster.jpg',
  width: 1080,
  height: 1920,
  type: 'image/jpeg' as const,
  alt: 'Motor B4D reconstruído em 3D, com tampa preta nervurada e portas circulares no cabeçote.',
};

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/kwid' },
  openGraph: openGraphFor({ path: '/kwid', title: TITLE, description: DESCRIPTION, image: POSTER }),
};

export default function KwidPage() {
  return <KwidFilm />;
}
