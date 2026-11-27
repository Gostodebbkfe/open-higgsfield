import storyboard from "./storyboard.json";
import timeline from "./timeline.json";

/* The Short's storyboard is read by both the page and the Python renderer;
   timeline.json is generated from the real narration clips. */

export type Scene = {
  id: string;
  phase: string;
  title: string;
  analogy: string;
  fact: string;
  geometry: string;
  image: string;
  narration: string;
  quiz?: { label: string; question: string; answer: string };
};

export type Timing = {
  id: string;
  phase: string;
  start: number;
  end: number;
  voiceStart: number;
  voiceEnd: number;
  lines?: { voice: string; text: string; start: number; end: number }[];
  captions: { start: number; end: number; text: string }[];
};

export type Chapter = Scene & Timing;

export const film: {
  id: string;
  title: string;
  format: string;
  language: string;
  duration: number;
  width: number;
  height: number;
  fps: number;
  technique: string;
  keywords: string[];
  scenes: Scene[];
  sources: { label: string; url: string }[];
} = storyboard;

export const timings: {
  duration: number;
  fps: number;
  width: number;
  height: number;
  scenes: Timing[];
} = timeline;

export const VIDEO_SRC = "/shorts/wifi-90s-shorts.mp4";
export const POSTER_SRC = "/shorts/poster.jpg";
export const CAPTIONS_SRC = "/shorts/legendas.vtt";
export const DOWNLOAD_SRC = "/shorts/download";
export const DOWNLOAD_NAME = "wifi-90s-shorts.mp4";

export const GITHUB_DOWNLOAD_URL =
  "https://github.com/Gostodebbkfe/open-higgsfield/raw/refs/heads/arena/cfa9aa45-open-higgsfield/public/shorts/wifi-90s-shorts.mp4";

export function chapters(): Chapter[] {
  return film.scenes.map((scene, index) => ({ ...scene, ...timings.scenes[index]! }));
}

export function chapterAt(seconds: number, list: Chapter[]): number {
  const index = list.findIndex((chapter) => seconds >= chapter.start && seconds < chapter.end);
  return index < 0 ? list.length - 1 : index;
}

export function formatTime(seconds: number): string {
  const safe = Math.max(0, Math.round(seconds));
  return `${Math.floor(safe / 60)}:${String(safe % 60).padStart(2, "0")}`;
}
