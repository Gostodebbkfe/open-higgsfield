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
  /** rgb kept apart so the painter can build a shaded gradient per polygon */
  rgb: [number, number, number];
  alpha: number;
  depth: number;
  /** screen-space direction the surface faces, used to aim that gradient */
  lightX: number;
  lightY: number;
  static: boolean;
};

const GRADE: Record<string, { light: number; tint: [number, number, number] }> = {
  abertura: { light: 0.95, tint: [0.74, 0.87, 1] },
  ruido: { light: 0.8, tint: [1, 0.84, 0.66] },
  alerta: { light: 1.1, tint: [0.82, 0.9, 1] },
  venda: { light: 1.05, tint: [1, 0.9, 0.76] },
  passos: { light: 0.95, tint: [0.74, 0.86, 1] },
  agua: { light: 1.0, tint: [0.78, 0.92, 1] },
  passaros: { light: 1.05, tint: [0.7, 0.85, 1] },
  silencio: { light: 0.8, tint: [0.62, 0.76, 1] },
  fim: { light: 0.5, tint: [0.6, 0.68, 0.86] },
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
const NEAR_PLANE = 0.08;

/** Direction towards the film's key light (upper front-left). */
const KEY_LIGHT = new THREE.Vector3(-0.42, 0.74, 0.53).normalize();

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
  private eye = new THREE.Vector3();
  private center = new THREE.Vector3();
  private viewDir = new THREE.Vector3();
  private faceNormal = new THREE.Vector3();
  private shadeNormal = new THREE.Vector3();
  private projected = new THREE.Vector3();
  private shell: Set<THREE.Material>;
  /* The hair is a cap wrapped around the skull: its convex hull and the
     skull's are the same circle, so the painter would bury it. A small depth
     bias keeps the hair on the near side of the head, where it belongs. */
  private hairMaterial: THREE.Material | null = null;
  private staticCanvas: HTMLCanvasElement | null = null;
  private staticImage: ImageData | null = null;
  private grain: HTMLCanvasElement | null = null;
  /** Brightness trim, shared with the WebGL exposure control. */
  exposure = 1;
  /** How many polygons the last frame painted (handy when debugging framing). */
  prims = 0;

  constructor(ctx: CanvasRenderingContext2D, world: World) {
    this.ctx = ctx;
    /* Only the shells that can enclose the lens are dropped: a wall the camera
       stands next to projects a hull over the whole frame. Floors and ceilings
       stay, because they give the props something to sit on. */
    this.shell = new Set([world.mat.wall, world.mat.wallDark]);
    this.hairMaterial = world.mat.hair;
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
      // The broadcast plate is painted straight into the screen silhouette.
      if (mesh === world.tv.broadcast.mesh) return;

      let node: THREE.Object3D | null = mesh;
      while (node) {
        if (!node.visible) return;
        node = node.parent;
      }

      const geometry = mesh.geometry as THREE.BufferGeometry;
      if (!geometry.boundingBox) geometry.computeBoundingBox();
      const bounds = geometry.boundingBox;
      if (!bounds) return;

      /* The silhouette comes from the mesh's own vertices, not from its
         bounding box: a sphere has to read as a sphere, a lathed torso as a
         torso. Boxes keep every corner (they are cheap), dense geometry gets
         strided down to a budget the painter can afford. */
      const points: ScreenPoint[] = [];
      let minDepth = Infinity;
      let maxDepth = -Infinity;
      const position = geometry.getAttribute("position") as THREE.BufferAttribute | undefined;
      if (!position || position.count < 3) return;
      const stride = Math.max(1, Math.ceil(position.count / 160));
      for (let i = 0; i < position.count; i += stride) {
        this.corner.fromBufferAttribute(position, i).applyMatrix4(mesh.matrixWorld);
        this.eye.copy(this.corner).applyMatrix4(this.view);

        /* Geometry that runs through the lens (floors, ceilings, the wall behind
           the camera) would otherwise project mirrored and sort as if it were
           the nearest thing in frame, painting itself over the whole shot. We
           slide those vertices up to the near plane along their own ray: they
           keep their direction, stay in the background of the sort, and the
           props in front of them still own the picture. */
        let depth = -this.eye.z;
        if (depth < NEAR_PLANE) {
          const k = NEAR_PLANE / Math.max(depth, 1e-4);
          this.eye.x *= k;
          this.eye.y *= k;
          this.eye.z = -NEAR_PLANE;
          depth = NEAR_PLANE;
        }

        minDepth = Math.min(minDepth, depth);
        maxDepth = Math.max(maxDepth, depth);
        this.projected.copy(this.eye).applyMatrix4(this.camera.projectionMatrix);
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
      const isScreen = mesh === world.tv.screen;
      if (area > width * height * 0.96 && !isScreen) return;

      const depth = (minDepth + maxDepth) / 2 - (material === this.hairMaterial ? 0.03 : 0);
      const falloff = Math.max(0, Math.min(1, 1 - depth / 20));
      const standard = material as THREE.MeshStandardMaterial;
      const base = standard.color ?? new THREE.Color(0x808080);
      const emissive = standard.emissive ?? new THREE.Color(0x000000);
      const emissivePower = (standard.emissiveIntensity ?? 1) * (emissive.getHex() === 0 ? 0 : 1);
      const shade = this.formShade(mesh, bounds);
      const light = (0.34 + grade.light * (0.26 + falloff * 0.98)) * this.exposure * shade;
      const tint = grade.tint;

      /* A film-style lift: without a tone curve the fallback crushes the navy
         shirt and the denim straight to black, and the actor loses his body to
         the dark. Gamma < 1 opens the shadows, the way ACES does over in WebGL. */
      const lift = (value: number) => Math.pow(Math.min(255, Math.max(0, value)) / 255, 0.78) * 255;
      const r = lift(base.r * 255 * light * tint[0] + emissive.r * 255 * emissivePower * 3.2);
      const g = lift(base.g * 255 * light * tint[1] + emissive.g * 255 * emissivePower * 3.2);
      const b = lift(base.b * 255 * light * tint[2] + emissive.b * 255 * emissivePower * 3.2);
      const alpha = material.transparent ? Math.max(0.12, standard.opacity ?? 1) : 1;

      /* Where the surface faces, in screen space: the gradient runs along this
         direction, which is what turns a flat silhouette into a volume. */
      const facing = this.shadeNormal.clone().transformDirection(this.view);
      prims.push({
        points: hull,
        fill: toCss(r, g, b, alpha),
        rgb: [r, g, b],
        alpha,
        depth,
        lightX: Number.isFinite(facing.x) ? facing.x : 0,
        lightY: Number.isFinite(facing.y) ? -facing.y : 1,
        static: isScreen,
      });
    });

    this.prims = prims.length;
    prims.sort((a, b) => b.depth - a.depth);

    for (const prim of prims) {
      ctx.globalAlpha = prim.alpha;
      ctx.beginPath();
      ctx.moveTo(prim.points[0].x, prim.points[0].y);
      for (let i = 1; i < prim.points.length; i += 1) ctx.lineTo(prim.points[i].x, prim.points[i].y);
      ctx.closePath();

      if (prim.static) {
        this.paintGlow(world, prim);
        ctx.globalAlpha = 1;
        ctx.beginPath();
        ctx.moveTo(prim.points[0].x, prim.points[0].y);
        for (let i = 1; i < prim.points.length; i += 1) ctx.lineTo(prim.points[i].x, prim.points[i].y);
        ctx.closePath();
        ctx.fillStyle = "#d9e6ff";
        ctx.fill();
        this.paintStatic(world, prim);
        continue;
      }

      ctx.fillStyle = this.shade(prim);
      ctx.fill();
      // A hairline edge separates the actor and the props from the darkness.
      ctx.strokeStyle = "rgba(3, 6, 11, 0.42)";
      ctx.lineWidth = Math.max(0.6, width / 1500);
      ctx.stroke();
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

  /* Cheap form shading for the flat-polygon renderer: pick whichever of the
     mesh's own axes faces the lens hardest and light that face. Without this
     every surface of the same material comes out the same value and the actor
     reads as a cardboard cut-out. */
  private formShade(mesh: THREE.Mesh, bounds: THREE.Box3) {
    this.shadeNormal.set(0, 1, 0);
    const world = mesh.matrixWorld.elements;
    bounds.getCenter(this.center).applyMatrix4(mesh.matrixWorld);
    this.viewDir.copy(this.camera.position).sub(this.center);
    if (this.viewDir.lengthSq() < 1e-6) return 0.85;
    this.viewDir.normalize();

    let best = 0;
    this.faceNormal.set(0, 1, 0);
    for (let axis = 0; axis < 3; axis += 1) {
      const x = world[axis * 4];
      const y = world[axis * 4 + 1];
      const z = world[axis * 4 + 2];
      const length = Math.hypot(x, y, z) || 1;
      const facing = (x * this.viewDir.x + y * this.viewDir.y + z * this.viewDir.z) / length;
      if (Math.abs(facing) > Math.abs(best)) {
        best = facing;
        this.faceNormal.set(x / length, y / length, z / length).multiplyScalar(facing < 0 ? -1 : 1);
      }
    }

    this.shadeNormal.copy(this.faceNormal);
    const diffuse = Math.max(0, this.faceNormal.dot(KEY_LIGHT));
    return 0.52 + 0.48 * diffuse;
  }

  /* A linear gradient across the polygon, aimed by the surface's facing
     direction: cheap, but it is the difference between a paper cut-out and
     something that looks lit. */
  private shade(prim: Prim) {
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
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    const reach = Math.max(2, Math.max(maxX - minX, maxY - minY) * 0.5);
    const length = Math.hypot(prim.lightX, prim.lightY) || 1;
    const dx = (prim.lightX / length) * reach;
    const dy = (prim.lightY / length) * reach;
    const [r, g, b] = prim.rgb;
    const gradient = this.ctx.createLinearGradient(cx - dx, cy - dy, cx + dx, cy + dy);
    gradient.addColorStop(0, toCss(r * 1.35 + 12, g * 1.35 + 12, b * 1.35 + 14, prim.alpha));
    gradient.addColorStop(0.55, toCss(r, g, b, prim.alpha));
    gradient.addColorStop(1, toCss(r * 0.55, g * 0.55, b * 0.6, prim.alpha));
    return gradient;
  }

  /* The tube throws light into the room. Without a real light model the
     fallback would leave the TV floating in a black void, so we fake the spill
     with an additive halo just outside the screen. */
  private paintGlow(world: World, prim: Prim) {
    const ctx = this.ctx;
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
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    const radius = Math.max(maxX - minX, maxY - minY) * 1.15;
    if (!Number.isFinite(radius) || radius < 4) return;

    const broadcast = world.tv.broadcast.mesh.visible;
    const tint = broadcast ? "255, 152, 112" : "168, 204, 255";
    const strength = Math.min(0.5, 0.1 + world.tv.screenMat.emissiveIntensity * 0.24);
    const gradient = ctx.createRadialGradient(cx, cy, radius * 0.28, cx, cy, radius);
    gradient.addColorStop(0, `rgba(${tint}, ${strength.toFixed(3)})`);
    gradient.addColorStop(0.55, `rgba(${tint}, ${(strength * 0.35).toFixed(3)})`);
    gradient.addColorStop(1, `rgba(${tint}, 0)`);

    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    ctx.fillStyle = gradient;
    ctx.fillRect(cx - radius, cy - radius, radius * 2, radius * 2);
    ctx.restore();
  }

  /** The CRT's picture, painted inside the screen's silhouette. */
  private paintStatic(world: World, prim: Prim) {
    const ctx = this.ctx;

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
    const rect: [number, number, number, number] = [
      minX,
      minY,
      Math.max(1, maxX - minX),
      Math.max(1, maxY - minY),
    ];

    // While the emergency bulletin is up, the fallback shows the same plate.
    const plate = world.tv.broadcast.mesh.material as THREE.MeshBasicMaterial;
    const picture = plate.map?.image as CanvasImageSource | undefined;
    if (world.tv.broadcast.mesh.visible && picture) {
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(prim.points[0].x, prim.points[0].y);
      for (let i = 1; i < prim.points.length; i += 1) ctx.lineTo(prim.points[i].x, prim.points[i].y);
      ctx.closePath();
      ctx.clip();
      ctx.globalAlpha = 0.95;
      ctx.drawImage(picture, ...rect);
      ctx.restore();
      ctx.globalAlpha = 1;
      return;
    }

    const source = world.tv.staticMap.texture.image as { data: Uint8Array; width: number; height: number } | undefined;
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

    ctx.save();
    ctx.beginPath();
    ctx.moveTo(prim.points[0].x, prim.points[0].y);
    for (let i = 1; i < prim.points.length; i += 1) ctx.lineTo(prim.points[i].x, prim.points[i].y);
    ctx.closePath();
    ctx.clip();
    ctx.globalAlpha = Math.min(1, 0.35 + world.tv.screenMat.emissiveIntensity * 0.5);
    ctx.drawImage(canvas, ...rect);
    ctx.restore();
    ctx.globalAlpha = 1;
  }
}
