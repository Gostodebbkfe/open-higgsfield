/* The projector: renderer, camera, clock, recording and the React handshake.

   Three.js lives here and nowhere else in the app. The React layer only asks for
   play/pause/seek and reads the snapshot that this loop publishes.

   Two renderers ship: WebGL (the full version, with bloom and shadows) and a
   Canvas 2D fallback that projects the same set and the same camera as flat,
   depth-sorted polygons. The fallback exists because a preview sandbox, a remote
   desktop or a browser with the GPU disabled can refuse to hand out a WebGL
   context — and the film should still play there. */

import * as THREE from "three";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";

import { FilmAudio, type MixState } from "./audio";
import { CanvasFilm } from "./canvas2d";
import { applyFrame, cameraAt, SHOTS, TOTAL_DURATION, VOICE_TRACKS, shotAt } from "./timeline";
import { buildWorld } from "./world";

export type RenderMode = "webgl" | "canvas2d";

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
  mode: RenderMode;
  note: string | null;
  error: string | null;
};

export class FilmPlayer {
  readonly world: ReturnType<typeof buildWorld>;
  readonly audio = new FilmAudio();

  private host: HTMLElement;
  private canvas!: HTMLCanvasElement;
  private mode: RenderMode = "webgl";
  private renderer: THREE.WebGLRenderer | null = null;
  private composer: EffectComposer | null = null;
  private two: CanvasFilm | null = null;
  private camera = new THREE.PerspectiveCamera(42, 9 / 16, 0.05, 70);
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
  private note: string | null = null;
  private audioStarting = false;
  private frames = 0;
  private fps = 0;
  private fpsAt = 0;
  private glLabel = "WebGL";
  private exposure = 1.35;
  private keyBasis = new THREE.Vector3();
  private charBasis = new THREE.Vector3();
  private keyUp = new THREE.Vector3();

  constructor(
    host: HTMLElement,
    private onSnapshot: (snapshot: Snapshot) => void,
    options: { force2D?: boolean } = {},
  ) {
    this.host = host;

    /* The canvas belongs to the player, not to React. A remount (React strict
       mode does one on every load in development) must get a brand new canvas:
       a WebGL context that has been disposed cannot be handed out again, and
       reusing the element would leave the film permanently black. */
    this.world = buildWorld();
    this.canvas = this.spawnCanvas();

    const renderer = options.force2D
      ? null
      : this.createRenderer(this.canvas, { antialias: true, powerPreference: "high-performance" });
    if (options.force2D) {
      this.startFallback("Modo 2D pedido no link.");
    } else if (renderer) {
      this.adopt(renderer);
    } else {
      this.canvas.remove();
      this.canvas = this.spawnCanvas();
      const retry = this.createRenderer(this.canvas, { antialias: false, powerPreference: "default" });
      if (retry) this.adopt(retry);
      else this.startFallback("WebGL indisponível neste navegador.");
    }

    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(host);

    try {
      this.resize();
      this.render(0, 0);
      if (this.mode === "webgl" && this.renderer) {
        const render = this.renderer.info.render;
        if (render.calls === 0 && render.triangles === 0) {
          this.startFallback("O WebGL abriu mas não desenhou nada.");
        }
      }
    } catch (error) {
      if (this.mode === "webgl") {
        this.startFallback(`Falha ao desenhar em WebGL: ${this.describe(error)}`);
        this.resize();
        this.render(0, 0);
      } else {
        throw error;
      }
    }

    this.emit(true);
    this.raf = requestAnimationFrame(this.tick);
  }

  private describe(error: unknown) {
    return error instanceof Error ? error.message : String(error);
  }

  private spawnCanvas() {
    const canvas = document.createElement("canvas");
    canvas.className = "vd-canvas";
    canvas.setAttribute("aria-label", "Curta 3D Mundo Vendado");
    this.host.append(canvas);
    return canvas;
  }

  private createRenderer(
    canvas: HTMLCanvasElement,
    options: { antialias: boolean; powerPreference: WebGLPowerPreference },
  ) {
    try {
      return new THREE.WebGLRenderer({ canvas, alpha: false, ...options });
    } catch {
      return null;
    }
  }

  private adopt(renderer: THREE.WebGLRenderer) {
    this.renderer = renderer;
    this.mode = "webgl";
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = this.exposure;
    renderer.outputColorSpace = THREE.SRGBColorSpace;

    try {
      const context = renderer.getContext();
      const info = context.getExtension("WEBGL_debug_renderer_info");
      const gpu = info ? String(context.getParameter(info.UNMASKED_RENDERER_WEBGL) ?? "") : "";
      this.glLabel = `${renderer.capabilities.isWebGL2 ? "WebGL2" : "WebGL"}${gpu ? ` · ${gpu}` : ""}`;
    } catch {
      this.glLabel = "WebGL";
    }

    this.canvas.addEventListener("webglcontextlost", this.handleContextLost, false);

    // Post-processing is optional polish: if the driver refuses float targets,
    // the film still renders straight through the renderer.
    try {
      const size = this.measure();
      const composer = new EffectComposer(renderer);
      composer.setSize(size.width, size.height);
      composer.addPass(new RenderPass(this.world.scene, this.camera));
      composer.addPass(new UnrealBloomPass(new THREE.Vector2(size.width, size.height), 0.72, 0.62, 0.52));
      composer.addPass(new OutputPass());
      this.composer = composer;
    } catch {
      this.composer = null;
    }
  }

  /** Swap to the software renderer, keeping time, audio and recording intact. */
  private startFallback(reason: string) {
    this.canvas.removeEventListener("webglcontextlost", this.handleContextLost);
    this.composer = null;
    if (this.renderer) {
      this.renderer.dispose();
      this.renderer = null;
    }
    if (!this.canvas.isConnected) {
      /* Caller already replaced the canvas. */
    } else {
      this.canvas.remove();
      this.canvas = this.spawnCanvas();
    }

    const ctx = this.canvas.getContext("2d", { alpha: false });
    if (!ctx) {
      this.errorMessage = "Este navegador não abriu nem WebGL nem Canvas 2D — não há como desenhar o filme.";
      this.emit(true);
      return;
    }
    this.mode = "canvas2d";
    this.two = new CanvasFilm(ctx, this.world);
    this.glLabel = "Canvas 2D";
    this.note = `${reason} Esta é a versão sem WebGL: mesma montagem, mesmo som, pintada em Canvas 2D.`;
    this.errorMessage = null;
    this.resize();
    this.render(this.time, this.time);
    this.emit(true);
  }

  private measure() {
    const rect = this.host.getBoundingClientRect();
    return {
      width: Math.max(1, Math.round(rect.width || 360)),
      height: Math.max(1, Math.round(rect.height || 640)),
    };
  }

  private pixelRatio() {
    return Math.min(2, window.devicePixelRatio || 1);
  }

  private resize() {
    const { width, height } = this.measure();
    if (this.mode === "webgl" && this.renderer) {
      this.renderer.setPixelRatio(Math.min(1.75, this.pixelRatio()));
      this.renderer.setSize(width, height, false);
      this.composer?.setSize(width, height);
      this.camera.aspect = width / height;
      this.camera.updateProjectionMatrix();
    } else {
      const ratio = this.pixelRatio();
      this.canvas.width = Math.max(1, Math.round(width * ratio));
      this.canvas.height = Math.max(1, Math.round(height * ratio));
    }
    this.dirty = true;
  }

  /** Opens the audio graph; never blocks the picture. */
  private async ensureAudio() {
    if (this.audio.ready || this.audioStarting) return;
    this.audioStarting = true;
    try {
      await Promise.race([
        this.audio.start(VOICE_TRACKS.map((track) => ({ src: track.src, start: track.start }))),
        new Promise((_, reject) => setTimeout(() => reject(new Error("audio timeout")), 8000)),
      ]);
    } catch {
      /* Silence is allowed: the film plays, the transport says so. */
    } finally {
      this.audioStarting = false;
      this.ready = this.audio.ready;
      this.emit(true);
    }
  }

  private updateMix(shotId: string, local: number, time: number, prev: number) {
    if (!this.audio.ready) return;
    const w = this.world;
    const birdsAlive = w.kitchen.birds.some((bird) => bird.visible) ? 1 : 0;
    const mix: MixState = {
      shotId,
      local,
      tv: w.tv.screenMat.emissiveIntensity,
      radio: w.radio.light.intensity,
      water: w.kitchen.water.visible ? 1 : 0,
      birds: birdsAlive,
      wind: 1,
      muted: false,
    };
    this.audio.update(mix, time, prev);
  }

  private render(time: number, prev: number) {
    const info = applyFrame(this.world, time);
    const cam = cameraAt(time);
    // A little cool light on the lens axis keeps silhouettes readable.
    this.world.lights.fill.position.copy(cam.position);
    this.world.lights.fill.position.y += 0.25;

    if (this.mode === "webgl" && this.renderer) {
      this.camera.position.copy(cam.position);
      this.camera.fov = cam.fov;
      this.camera.lookAt(cam.target);
      this.camera.updateProjectionMatrix();
      this.camera.updateMatrixWorld(true);

      /* The key sits just off the lens, up and to the left, so the actor is
         modelled wherever the shot puts him. It fades out at 5 m, which keeps
         the far walls in the dark where the story wants them. */
      const basis = this.camera.matrixWorld.elements;
      this.keyBasis.set(basis[0], basis[1], basis[2]).normalize();
      const up = this.keyUp.set(basis[4], basis[5], basis[6]).normalize();
      this.world.lights.key.position
        .copy(cam.position)
        .addScaledVector(this.keyBasis, -0.85)
        .addScaledVector(up, 0.75);

      // keep the contact shadow under him, and only while he is on screen
      const actor = this.world.character.root;
      this.world.contactShadow.visible = actor.visible;
      const charFill = this.world.lights.charFill;
      if (actor.visible) {
        this.world.contactShadow.position.set(actor.position.x, 0.012, actor.position.z);
        /* Warm bounce from the lens side, a little above his chest: it is what
           makes the sculpt read as a body instead of a silhouette. */
        this.charBasis.subVectors(cam.position, actor.position).setY(0).normalize();
        charFill.position
          .copy(actor.position)
          .addScaledVector(this.charBasis, 0.95)
          .setY(0.86);
        charFill.intensity = 0.5;
      } else {
        charFill.intensity = 0;
      }
      if (this.playing) this.updateMix(info.shot.id, info.local, time, prev);
      if (this.composer) this.composer.render();
      else this.renderer.render(this.world.scene, this.camera);
    } else if (this.two) {
      const { width, height } = this.measure();
      this.two.exposure = this.exposure;
      this.two.render(this.world, cam, info.shot.id, time, width, height, this.pixelRatio());
      if (this.playing) this.updateMix(info.shot.id, info.local, time, prev);
    }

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
      mode: this.mode,
      note: this.note,
      error: this.errorMessage,
    });
  }

  private tick = () => {
    if (this.disposed) return;
    try {
      this.frame();
    } catch (error) {
      this.playing = false;
      this.errorMessage = `Falha ao desenhar o quadro: ${this.describe(error)}`;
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

  /** Brightness trim: display gamma varies wildly across machines. */
  setExposure(value: number) {
    this.exposure = Math.max(0.5, Math.min(2.6, value));
    if (this.renderer) this.renderer.toneMappingExposure = this.exposure;
    this.dirty = true;
  }

  canRecord() {
    return typeof MediaRecorder !== "undefined" && typeof this.canvas.captureStream === "function";
  }

  async startRecording() {
    if (this.recording || !this.canRecord()) return false;
    void this.ensureAudio();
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
    this.audio.suspend();
    this.startFallback("A GPU perdeu o contexto WebGL.");
  };

  dispose() {
    this.disposed = true;
    cancelAnimationFrame(this.raf);
    this.canvas.removeEventListener("webglcontextlost", this.handleContextLost);
    this.observer?.disconnect();
    this.audio.dispose();
    this.composer?.dispose();
    if (this.renderer) {
      this.renderer.forceContextLoss();
      this.renderer.dispose();
      this.renderer = null;
    }
    this.world.scene.traverse((object) => {
      const mesh = object as THREE.Mesh;
      mesh.geometry?.dispose?.();
      const material = mesh.material;
      if (Array.isArray(material)) material.forEach((entry) => entry.dispose());
      else material?.dispose?.();
    });
    this.canvas.remove();
  }
}
