/* Headless check for the no-WebGL renderer.

   The fallback path is exactly what a browser without a GPU context will run, so
   it deserves the same scrutiny as the 3D one: a stub 2D context records what was
   painted while the real projection, set and timeline run untouched. Run with
   `pnpm film:check:2d`. */

import * as THREE from "three";

import { CanvasFilm } from "../src/vendado/film/canvas2d";
import { applyFrame, cameraAt, SHOTS, TOTAL_DURATION } from "../src/vendado/film/timeline";
import { buildWorld } from "../src/vendado/film/world";

const counts = { path: 0, fill: 0, image: 0 };

function makeContext() {
  const gradient = { addColorStop() {} };
  const base: Record<string, unknown> = {
    globalAlpha: 1,
    fillStyle: "#000",
    strokeStyle: "#000",
    font: "10px sans-serif",
    textAlign: "left",
    textBaseline: "alphabetic",
    createLinearGradient: () => gradient,
    createRadialGradient: () => gradient,
    createImageData: (width: number, height: number) => ({
      data: new Uint8ClampedArray(width * height * 4),
      width,
      height,
    }),
    getImageData: (_x: number, _y: number, width: number, height: number) => ({
      data: new Uint8ClampedArray(width * height * 4),
      width,
      height,
    }),
    measureText: () => ({ width: 12 }),
    beginPath() {
      counts.path += 1;
    },
    fill() {
      counts.fill += 1;
    },
    drawImage() {
      counts.image += 1;
    },
  };

  /* Anything the film calls that the stub does not model is a no-op, so new
     drawing calls never break this check. */
  return new Proxy(base, {
    get(target, property: string) {
      if (property in target) return target[property];
      return () => undefined;
    },
    set(target, property: string, value) {
      target[property] = value;
      return true;
    },
  });
}

const scope = globalThis as unknown as {
  document: { createElement: (tag: string) => unknown };
};

scope.document = {
  createElement: (tag: string) => {
    if (tag !== "canvas") return {};
    return {
      width: 140,
      height: 104,
      style: {},
      getContext: () => makeContext(),
    };
  },
};

const world = buildWorld();
const film = new CanvasFilm(makeContext() as unknown as CanvasRenderingContext2D, world);
const failures: string[] = [];
const WIDTH = 360;
const HEIGHT = 640;

for (const shot of SHOTS) {
  const start = SHOTS.slice(0, SHOTS.indexOf(shot)).reduce((sum, entry) => sum + entry.duration, 0);
  for (const local of [0.2, shot.duration * 0.5, shot.duration - 0.3]) {
    const time = Math.min(TOTAL_DURATION - 0.1, start + local);
    counts.path = 0;
    counts.fill = 0;
    try {
      const info = applyFrame(world, time);
      film.render(world, cameraAt(time), info.shot.id, time, WIDTH, HEIGHT, 1);
    } catch (error) {
      failures.push(`${shot.id} @${local.toFixed(1)}s: ${error instanceof Error ? error.message : String(error)}`);
      continue;
    }
    if (counts.fill < 6) failures.push(`${shot.id} @${local.toFixed(1)}s: só ${counts.fill} polígonos desenhados`);
    if (counts.fill > 400) failures.push(`${shot.id} @${local.toFixed(1)}s: ${counts.fill} polígonos (suspeito)`);
  }
}

/* The character has to be on screen when the shot says he is. */
function headOnScreen(time: number) {
  const info = applyFrame(world, time);
  world.scene.updateMatrixWorld(true);
  const cam = cameraAt(time);
  const lens = new THREE.PerspectiveCamera(cam.fov, 9 / 16, 0.05, 70);
  lens.position.copy(cam.position);
  lens.lookAt(cam.target);
  lens.updateMatrixWorld(true);
  lens.updateProjectionMatrix();
  const head = world.character.head.getWorldPosition(new THREE.Vector3()).project(lens);
  const visible = world.character.root.visible;
  return { visible, inFrame: Math.abs(head.x) < 1 && Math.abs(head.y) < 1, shot: info.shot.id };
}

const actorShots = ["venda", "passos", "agua", "silencio"];
for (const shotId of actorShots) {
  const shot = SHOTS.find((entry) => entry.id === shotId);
  if (!shot) continue;
  const start = SHOTS.slice(0, SHOTS.indexOf(shot)).reduce((sum, entry) => sum + entry.duration, 0);
  const state = headOnScreen(start + shot.duration * 0.6);
  if (!state.visible) failures.push(`${shotId}: personagem invisível no plano em que deveria atuar`);
  else if (!state.inFrame) failures.push(`${shotId}: personagem fora do quadro no fallback 2D`);
}

console.log(`fallback 2D · ${SHOTS.length} planos verificados · ${counts.fill} polígonos no último quadro`);
if (failures.length) {
  console.error(`\n${failures.length} problema(s):`);
  for (const failure of failures.slice(0, 12)) console.error(` - ${failure}`);
  process.exit(1);
}
console.log("fallback check: ok");
