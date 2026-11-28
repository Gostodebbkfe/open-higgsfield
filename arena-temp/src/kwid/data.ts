import storyboard from './storyboard.json';
import timeline from './timeline.json';

export const film = storyboard;
export const timings = timeline;

export const VIDEO_SRC = '/kwid/kwid-10s.mp4';
export const POSTER_SRC = '/kwid/poster.jpg';
export const CAPTIONS_SRC = '/kwid/legendas.vtt';
export const DOWNLOAD_SRC = '/kwid/download';
export const DOWNLOAD_NAME = 'kwid-10s.mp4';

export const GITHUB_DOWNLOAD_URL =
  'https://github.com/Gostodebbkfe/open-higgsfield/raw/refs/heads/arena/cfa9aa45-open-higgsfield/public/kwid/kwid-10s.mp4';

export function formatTime(seconds: number): string {
  const safe = Math.max(0, seconds);
  const whole = Math.floor(safe);
  const tenths = Math.floor((safe - whole) * 10);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}.${tenths}`;
}
