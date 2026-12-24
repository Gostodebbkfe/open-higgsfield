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
  fps: number;
  gl: string;
  error: string | null;
};

export class FilmPlayer {
  readonly world: ReturnType<typeof buildWorld>;
  readonly audio = new FilmAudio();

  private canvas: HTMLCanvasElement;
  private host: HTMLElement;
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
  private errorMessage: string | null = null;
  private audioStarting = false;
  private frames = 0;
  private fps = 0;
  private fpsAt = 0;
  private glLabel = "WebGL";

  constructor(host: HTMLElement, private onSnapshot: (snapshot: Snapshot) => void) {
    this.host = host;

    /* The canvas belongs to the player, not to React. A remount (React strict
       mode does one on every load in development) must get a brand new canvas:
       a WebGL context that has been disposed cannot be handed out again, and
       reusing the element would leave the film permanently black. */
    const canvas = document.createElement("canvas");
    canvas.className = "vd-canvas";
    canvas.setAttribute("aria-label", "Curta 3D Mundo Vendado");
    host.append(canvas);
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

    const context = this.renderer.getContext();
    const debugInfo = context.getExtension("WEBGL_debug_renderer_info");
    const gpu = debugInfo ? String(context.getParameter(debugInfo.UNMASKED_RENDERER_WEBGL) ?? "") : "";
    this.glLabel = `${this.renderer.capabilities.isWebGL2 ? "WebGL2" : "WebGL"}${gpu ? ` · ${gpu}` : ""}`;
    canvas.addEventListener("webglcontextlost", this.handleContextLost, false);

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
    this.observer.observe(host);

    this.render(0, 0);
    this.emit(true);
    this.raf = requestAnimationFrame(this.tick);
  }

  private measure() {
    const rect = this.host.getBoundingClientRect();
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
    if (this.audio.ready || this.audioStarting) return;
    this.audioStarting = true;
    try {
      await Promise.race([
        this.audio.start(VOICE_TRACKS.map((track) => ({ src: track.src, start: track.start }))),
        new Promise((_, reject) => setTimeout(() => reject(new Error("audio timeout")), 8000)),
      ]);
    } catch {
      /* Silence is allowed. The film still plays; the transport says so. */
    } finally {
      this.audioStarting = false;
      this.ready = this.audio.ready;
      this.emit(true);
    }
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

    if (this.playing && this.audio.ready) {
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
      fps: this.fps,
      gl: this.glLabel,
      error: this.errorMessage,
    });
  }

  private tick = () => {
    if (this.disposed) return;
    try {
      this.frame();
    } catch (error) {
      /* A throw inside the loop would otherwise stop scheduling frames and
         freeze the picture with no explanation. Surface it instead. */
      this.playing = false;
      this.errorMessage = `Falha ao desenhar o quadro: ${error instanceof Error ? error.message : String(error)}`;
      this.emit(true);
    }
    this.raf = requestAnimationFrame(this.tick);
  };

  private frame() {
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

    this.frames += 1;
    const now = performance.now();
    if (now - this.fpsAt > 500) {
      this.fps = Math.round((this.frames * 1000) / (now - this.fpsAt));
      this.frames = 0;
      this.fpsAt = now;
    }
  }

  async play() {
    if (this.ended || this.time >= TOTAL_DURATION - 0.05) {
      this.time = 0;
      this.ended = false;
      this.audio.silence();
    }
    /* Picture first. Loading nine narration takes must never be able to hold
       the film at frame zero; the mix joins as soon as it is decoded. */
    this.playing = true;
    this.clock.getDelta();
    this.audio.setMuted(false);
    this.emit(true);
    void this.ensureAudio();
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

  private handleContextLost = (event: Event) => {
    event.preventDefault();
    this.playing = false;
    this.errorMessage =
      "A GPU perdeu o contexto WebGL (driver ou memória de vídeo). Recarregue a página para retomar o filme.";
    this.audio.suspend();
    this.emit(true);
  };

  dispose() {
    this.disposed = true;
    cancelAnimationFrame(this.raf);
    this.canvas.removeEventListener("webglcontextlost", this.handleContextLost);
    this.observer?.disconnect();
    this.audio.dispose();
    this.canvas.remove();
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
