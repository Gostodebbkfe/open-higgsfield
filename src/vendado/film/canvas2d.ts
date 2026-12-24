/* Software fallback for environments without WebGL.

   The film's direction sheet and the set are plain JavaScript: this module
   projects the very same meshes with the very same camera and paints them as
   flat, depth-sorted polygons on a 2D canvas. It is a stylised, low-fi version
   of the short — no bloom, no shadows — but the blocking, the camera moves, the
   performances and the timing are identical, so the story still lands. */

import * as THREE from "three";

import type { CamState, World } from "./world";

type ScreenPoint = { x: number; y: number; depth: number };

type Prim = {
  points: ScreenPoint[];
  fill: string;
  alpha: number;
  depth: number;
  static: boolean;
};

const GRADE: Record<string, { light: number; tint: [number, number, number] }> = {
  abertura: { light: 0.95, tint: [0.74, 0.87, 1] },
  ruido: { light: 0.8, tint: [1, 0.84, 0.66] },
  alerta: { light: 1.1, tint: [0.82, 0.9, 1] },
  venda: { light: 1.05, tint: [1, 0.9, 0.76] },
  passos: { light: 0.8, tint: [0.74, 0.86, 1] },
  agua: { light: 0.85, tint: [0.78, 0.92, 1] },
  passaros: { light: 0.9, tint: [0.7, 0.85, 1] },
  silencio: { light: 0.55, tint: [0.55, 0.7, 0.95] },
  fim: { light: 0.4, tint: [0.55, 0.62, 0.8] },
};

const ROOM: Record<string, [string, string]> = {
  abertura: ["#070b12", "#020306"],
  ruido: ["#0d0a08", "#030203"],
  alerta: ["#0a0f17", "#04050a"],
  venda: ["#0d0b09", "#040303"],
  passos: ["#080b11", "#030407"],
  agua: ["#07101a", "#02050a"],
  passaros: ["#08111c", "#010409"],
  silencio: ["#05080e", "#010204"],
  fim: ["#05060a", "#010102"],
};

const HULL_EPS = 1e-4;

function convexHull(points: ScreenPoint[]) {
  if (points.length < 3) return points;
  const sorted = [...points].sort((a, b) => (a.x === b.x ? a.y - b.y : a.x - b.x));
  const cross = (o: ScreenPoint, a: ScreenPoint, b: ScreenPoint) =>
    (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);
  const lower: ScreenPoint[] = [];
  for (const point of sorted) {
    while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], point) <= HULL_EPS) {
      lower.pop();
    }
    lower.push(point);
  }
  const upper: ScreenPoint[] = [];
  for (let i = sorted.length - 1; i >= 0; i -= 1) {
    const point = sorted[i];
    while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], point) <= HULL_EPS) {
      upper.pop();
    }
    upper.push(point);
  }
  lower.pop();
  upper.pop();
  return lower.concat(upper);
}

function toCss(r: number, g: number, b: number, alpha: number) {
  const clamp = (v: number) => Math.max(0, Math.min(255, Math.round(v)));
  return `rgba(${clamp(r)},${clamp(g)},${clamp(b)},${alpha.toFixed(3)})`;
}

export class CanvasFilm {
  private ctx: CanvasRenderingContext2D;
  private camera = new THREE.PerspectiveCamera(42, 9 / 16, 0.05, 70);
  private view = new THREE.Matrix4();
  private corner = new THREE.Vector3();
  private projected = new THREE.Vector3();
  private shell: Set<THREE.Material>;
  private staticCanvas: HTMLCanvasElement | null = null;
  private staticImage: ImageData | null = null;
  private grain: HTMLCanvasElement | null = null;
  /** Brightness trim, shared with the WebGL exposure control. */
  exposure = 1;

  constructor(ctx: CanvasRenderingContext2D, world: World) {
    this.ctx = ctx;
    /* Only the shells that can enclose the lens are dropped: a wall the camera
       stands next to projects a hull over the whole frame. Floors and ceilings
       stay, because they give the props something to sit on. */
    this.shell = new Set([world.mat.wall, world.mat.wallDark]);
    this.grain = this.makeGrain();
  }

  private makeGrain() {
    const canvas = document.createElement("canvas");
    canvas.width = 96;
    canvas.height = 96;
    const ctx = canvas.getContext("2d");
    if (!ctx) return null;
    const image = ctx.createImageData(96, 96);
    for (let i = 0; i < image.data.length; i += 4) {
      const value = Math.random() * 255;
      image.data[i] = value;
      image.data[i + 1] = value;
      image.data[i + 2] = value;
      image.data[i + 3] = 26;
    }
    ctx.putImageData(image, 0, 0);
    return canvas;
  }

  render(
    world: World,
    cam: CamState,
    shotId: string,
    time: number,
    width: number,
    height: number,
    scale = 1,
  ) {
    const ctx = this.ctx;
    const grade = GRADE[shotId] ?? GRADE.abertura;
    const [skyTop, skyBottom] = ROOM[shotId] ?? ROOM.abertura;

    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.globalAlpha = 1;
    const backdrop = ctx.createLinearGradient(0, 0, 0, height);
    backdrop.addColorStop(0, skyTop);
    backdrop.addColorStop(1, skyBottom);
    ctx.fillStyle = backdrop;
    ctx.fillRect(0, 0, width, height);

    this.camera.fov = cam.fov;
    this.camera.aspect = width / height;
    this.camera.position.copy(cam.position);
    this.camera.lookAt(cam.target);
    this.camera.updateMatrixWorld(true);
    this.camera.updateProjectionMatrix();
    this.view.copy(this.camera.matrixWorldInverse);

    world.scene.updateMatrixWorld(true);

    const prims: Prim[] = [];

    world.scene.traverse((object) => {
      const mesh = object as THREE.Mesh;
      if (!mesh.isMesh) return;
      const material = mesh.material as THREE.Material | undefined;
      if (!material || this.shell.has(material)) return;

      let node: THREE.Object3D | null = mesh;
      while (node) {
        if (!node.visible) return;
        node = node.parent;
      }

      const geometry = mesh.geometry as THREE.BufferGeometry;
      if (!geometry.boundingBox) geometry.computeBoundingBox();
      const bounds = geometry.boundingBox;
      if (!bounds) return;

      const points: ScreenPoint[] = [];
      let minDepth = Infinity;
      let maxDepth = -Infinity;
      for (let i = 0; i < 8; i += 1) {
        this.corner.set(
          i & 1 ? bounds.max.x : bounds.min.x,
          i & 2 ? bounds.max.y : bounds.min.y,
          i & 4 ? bounds.max.z : bounds.min.z,
        );
        this.corner.applyMatrix4(mesh.matrixWorld);
        const e = this.view.elements;
        const depth = -(
          e[2] * this.corner.x + e[6] * this.corner.y + e[10] * this.corner.z + e[14]
        );
        minDepth = Math.min(minDepth, depth);
        maxDepth = Math.max(maxDepth, depth);
        if (depth <= 0.08) continue;
        this.projected.copy(this.corner).project(this.camera);
        points.push({
          x: (this.projected.x * 0.5 + 0.5) * width,
          y: (-this.projected.y * 0.5 + 0.5) * height,
          depth,
        });
      }
      if (points.length < 3 || maxDepth <= 0.1) return;

      // Anything enclosing the lens would paint over the whole frame.
      const hull = convexHull(points);
      if (hull.length < 3) return;
      let area = 0;
      for (let i = 0; i < hull.length; i += 1) {
        const a = hull[i];
        const b = hull[(i + 1) % hull.length];
        area += a.x * b.y - b.x * a.y;
      }
      area = Math.abs(area) / 2;
      if (area > width * height * 0.82) return;

      const depth = (minDepth + maxDepth) / 2;
      const falloff = Math.max(0, Math.min(1, 1 - depth / 20));
      const standard = material as THREE.MeshStandardMaterial;
      const base = standard.color ?? new THREE.Color(0x808080);
      const emissive = standard.emissive ?? new THREE.Color(0x000000);
      const emissivePower = (standard.emissiveIntensity ?? 1) * (emissive.getHex() === 0 ? 0 : 1);
      const light = (0.16 + grade.light * (0.22 + falloff * 0.9)) * this.exposure;
      const tint = grade.tint;

      const r = base.r * 255 * light * tint[0] + emissive.r * 255 * emissivePower * 3.2;
      const g = base.g * 255 * light * tint[1] + emissive.g * 255 * emissivePower * 3.2;
      const b = base.b * 255 * light * tint[2] + emissive.b * 255 * emissivePower * 3.2;
      const alpha = material.transparent ? Math.max(0.12, standard.opacity ?? 1) : 1;

      const isScreen = mesh === world.tv.screen;
      prims.push({
        points: hull,
        fill: toCss(r, g, b, alpha),
        alpha,
        depth,
        static: isScreen,
      });
    });

    prims.sort((a, b) => b.depth - a.depth);

    for (const prim of prims) {
      ctx.globalAlpha = prim.alpha;
      ctx.beginPath();
      ctx.moveTo(prim.points[0].x, prim.points[0].y);
      for (let i = 1; i < prim.points.length; i += 1) ctx.lineTo(prim.points[i].x, prim.points[i].y);
      ctx.closePath();

      if (prim.static) {
        ctx.fillStyle = "#d9e6ff";
        ctx.fill();
        this.paintStatic(world, prim);
        continue;
      }

      ctx.fillStyle = prim.fill;
      ctx.fill();
    }
    ctx.globalAlpha = 1;

    // A soft lens vignette, then grain — the same treatment the 3D version gets.
    const vignette = ctx.createRadialGradient(
      width * 0.5,
      height * 0.48,
      Math.min(width, height) * 0.28,
      width * 0.5,
      height * 0.5,
      Math.max(width, height) * 0.78,
    );
    vignette.addColorStop(0, "rgba(0,0,0,0)");
    vignette.addColorStop(1, "rgba(0,0,0,0.72)");
    ctx.fillStyle = vignette;
    ctx.fillRect(0, 0, width, height);

    if (this.grain) {
      ctx.globalAlpha = 0.09;
      const offsetX = (time * 53) % 96;
      const offsetY = (time * 37) % 96;
      for (let y = -96; y < height + 96; y += 96) {
        for (let x = -96; x < width + 96; x += 96) {
          ctx.drawImage(this.grain, x - offsetX, y - offsetY);
        }
      }
      ctx.globalAlpha = 1;
    }

  }

  /** The CRT's noise field, painted inside the screen's silhouette. */
  private paintStatic(world: World, prim: Prim) {
    const source = world.tv.staticMap.texture.image as { data: Uint8Array; width: number; height: number } | undefined;
    const ctx = this.ctx;
    if (!source?.data) return;
    if (!this.staticCanvas) {
      this.staticCanvas = document.createElement("canvas");
      this.staticCanvas.width = source.width;
      this.staticCanvas.height = source.height;
    }
    const canvas = this.staticCanvas;
    const paint = canvas.getContext("2d");
    if (!paint) return;
    if (!this.staticImage || this.staticImage.width !== source.width) {
      this.staticImage = paint.createImageData(source.width, source.height);
    }
    const target = this.staticImage.data;
    const data = source.data;
    if (target.length === data.length) target.set(data);
    paint.putImageData(this.staticImage, 0, 0);

    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const point of prim.points) {
      minX = Math.min(minX, point.x);
      maxX = Math.max(maxX, point.x);
      minY = Math.min(minY, point.y);
      maxY = Math.max(maxY, point.y);
    }

    ctx.save();
    ctx.beginPath();
    ctx.moveTo(prim.points[0].x, prim.points[0].y);
    for (let i = 1; i < prim.points.length; i += 1) ctx.lineTo(prim.points[i].x, prim.points[i].y);
    ctx.closePath();
    ctx.clip();
    ctx.globalAlpha = Math.min(1, 0.35 + world.tv.screenMat.emissiveIntensity * 0.5);
    ctx.drawImage(canvas, minX, minY, Math.max(1, maxX - minX), Math.max(1, maxY - minY));
    ctx.restore();
    ctx.globalAlpha = 1;
  }
}
