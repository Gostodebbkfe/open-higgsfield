/* The projector: renderer, camera, clock, recording and the React handshake.

   Three.js lives here and nowhere else in the app. The React layer only asks for
   play/pause/seek and reads the snapshot that this loop publishes. */

import * as THREE from "three";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";

import { FilmAudio, type MixState } from "./audio";
import { applyFrame, cameraAt, SHOTS, TOTAL_DURATION, VOICE_TRACKS, shotAt } from "./timeline";
import { buildWorld } from "./world";

export type Snapshot = {
  time: number;
  duration: number;
  playing: boolean;
  ready: boolean;
  shotIndex: number;
  shotId: string;
  shotLabel: string;
  steps: number;
  ended: boolean;
  recording: boolean;
  error: string | null;
};

export class FilmPlayer {
  readonly world: ReturnType<typeof buildWorld>;
  readonly audio = new FilmAudio();

  private canvas: HTMLCanvasElement;
  private renderer: THREE.WebGLRenderer;
  private composer: EffectComposer;
  private camera: THREE.PerspectiveCamera;
  private clock = new THREE.Clock();
  private observer: ResizeObserver | null = null;
  private raf = 0;
  private time = 0;
  private playing = false;
  private ready = false;
  private dirty = true;
  private lastEmit = 0;
  private ended = false;
  private disposed = false;
  private recorder: MediaRecorder | null = null;
  private chunks: BlobPart[] = [];
  private recording = false;

  constructor(canvas: HTMLCanvasElement, private onSnapshot: (snapshot: Snapshot) => void) {
    this.canvas = canvas;
    this.world = buildWorld();

    this.renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: false,
      powerPreference: "high-performance",
    });
    this.renderer.setPixelRatio(Math.min(1.75, window.devicePixelRatio || 1));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.35;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;

    this.camera = new THREE.PerspectiveCamera(42, 9 / 16, 0.05, 70);

    const size = this.measure();
    this.renderer.setSize(size.width, size.height, false);
    this.composer = new EffectComposer(this.renderer);
    this.composer.setSize(size.width, size.height);
    this.composer.addPass(new RenderPass(this.world.scene, this.camera));
    const bloom = new UnrealBloomPass(new THREE.Vector2(size.width, size.height), 0.62, 0.6, 0.58);
    this.composer.addPass(bloom);
    this.composer.addPass(new OutputPass());

    this.observer = new ResizeObserver(() => this.resize());
    if (canvas.parentElement) this.observer.observe(canvas.parentElement);

    this.render(0, 0);
    this.emit(true);
    this.raf = requestAnimationFrame(this.tick);
  }

  private measure() {
    const parent = this.canvas.parentElement;
    const rect = parent?.getBoundingClientRect();
    return {
      width: Math.max(1, Math.round(rect?.width || 360)),
      height: Math.max(1, Math.round(rect?.height || 640)),
    };
  }

  private resize() {
    const { width, height } = this.measure();
    this.renderer.setPixelRatio(Math.min(1.75, window.devicePixelRatio || 1));
    this.renderer.setSize(width, height, false);
    this.composer.setSize(width, height);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.dirty = true;
  }

  /** Opens the audio graph; must be called from a user gesture. */
  private async ensureAudio() {
    if (this.audio.ready) return;
    try {
      await this.audio.start(VOICE_TRACKS.map((track) => ({ src: track.src, start: track.start })));
      this.ready = true;
    } catch {
      this.ready = false;
    }
    this.emit(true);
  }

  private mixState(shotId: string, local: number, tv: number, radio: number, water: number, birds: number): MixState {
    return {
      shotId,
      local,
      tv,
      radio,
      water,
      birds,
      wind: 1,
      muted: false,
    };
  }

  private render(time: number, prev: number) {
    const info = applyFrame(this.world, time);
    const cam = cameraAt(time);
    this.camera.position.copy(cam.position);
    this.camera.fov = cam.fov;
    this.camera.lookAt(cam.target);
    this.camera.updateProjectionMatrix();

    if (this.playing && this.ready) {
      const w = this.world;
      const birdsAlive = w.kitchen.birds.some((bird) => bird.visible) ? 1 : 0;
      this.audio.update(
        this.mixState(
          info.shot.id,
          info.local,
          w.tv.screenMat.emissiveIntensity,
          w.radio.light.intensity,
          w.kitchen.water.visible ? 1 : 0,
          birdsAlive,
        ),
        time,
        prev,
      );
    }

    this.composer.render();
    this.dirty = false;
  }

  private emit(force = false) {
    const now = performance.now();
    if (!force && now - this.lastEmit < 90) return;
    this.lastEmit = now;
    const info = shotAt(this.time);
    this.onSnapshot({
      time: this.time,
      duration: TOTAL_DURATION,
      playing: this.playing,
      ready: this.ready,
      shotIndex: info.index,
      shotId: info.shot.id,
      shotLabel: info.shot.label,
      steps: this.world.hud.steps,
      ended: this.ended,
      recording: this.recording,
      error: null,
    });
  }

  private tick = () => {
    if (this.disposed) return;
    const dt = Math.min(0.06, this.clock.getDelta());
    if (this.playing) {
      const prev = this.time;
      this.time += dt;
      if (this.time >= TOTAL_DURATION) {
        this.time = TOTAL_DURATION - 0.02;
        this.stopPlayback(true);
      }
      this.render(this.time, prev);
      this.emit();
    } else if (this.dirty) {
      this.render(this.time, this.time);
    }
    this.raf = requestAnimationFrame(this.tick);
  };

  async play() {
    await this.ensureAudio();
    if (this.ended || this.time >= TOTAL_DURATION - 0.05) {
      this.time = 0;
      this.ended = false;
      this.audio.silence();
    }
    this.playing = true;
    this.clock.getDelta();
    this.audio.setMuted(false);
    this.emit(true);
  }

  pause() {
    this.playing = false;
    this.audio.suspend();
    this.emit(true);
  }

  private stopPlayback(finished: boolean) {
    this.playing = false;
    if (finished) this.ended = true;
    this.audio.suspend();
    this.emit(true);
  }

  seek(time: number) {
    this.time = Math.max(0, Math.min(TOTAL_DURATION - 0.02, time));
    this.ended = false;
    this.audio.silence();
    this.dirty = true;
    this.emit(true);
  }

  seekShot(index: number) {
    const start = SHOTS.slice(0, index).reduce((sum, shot) => sum + shot.duration, 0);
    this.seek(start + 0.01);
  }

  async toggle() {
    if (this.playing) this.pause();
    else await this.play();
  }

  setMuted(muted: boolean) {
    this.audio.setMuted(muted);
  }

  canRecord() {
    return typeof MediaRecorder !== "undefined" && typeof this.canvas.captureStream === "function";
  }

  async startRecording() {
    if (this.recording || !this.canRecord()) return false;
    await this.ensureAudio();
    const video = this.canvas.captureStream(30);
    const audioStream = this.audio.stream;
    const tracks: MediaStreamTrack[] = [...video.getVideoTracks()];
    if (audioStream) tracks.push(...audioStream.getAudioTracks());
    const stream = new MediaStream(tracks);
    const candidates = ["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"];
    const mimeType = candidates.find((type) => MediaRecorder.isTypeSupported(type)) ?? "";
    try {
      this.recorder = new MediaRecorder(stream, { mimeType, videoBitsPerSecond: 9_000_000 });
    } catch {
      return false;
    }
    this.chunks = [];
    this.recorder.ondataavailable = (event) => {
      if (event.data.size > 0) this.chunks.push(event.data);
    };
    this.recorder.start(500);
    this.recording = true;
    this.seek(0);
    await this.play();
    this.emit(true);
    return true;
  }

  stopRecording() {
    if (!this.recorder) return;
    const recorder = this.recorder;
    this.recorder = null;
    const done = new Promise<Blob | null>((resolve) => {
      recorder.onstop = () => resolve(this.chunks.length ? new Blob(this.chunks, { type: "video/webm" }) : null);
      recorder.stop();
    });
    this.recording = false;
    this.emit(true);
    return done;
  }

  get isRecording() {
    return this.recording;
  }

  dispose() {
    this.disposed = true;
    cancelAnimationFrame(this.raf);
    this.observer?.disconnect();
    this.audio.dispose();
    this.composer.dispose();
    this.renderer.forceContextLoss();
    this.renderer.dispose();
    this.world.scene.traverse((object) => {
      const mesh = object as THREE.Mesh;
      mesh.geometry?.dispose?.();
      const material = mesh.material;
      if (Array.isArray(material)) material.forEach((m) => m.dispose());
      else material?.dispose?.();
    });
  }
}
