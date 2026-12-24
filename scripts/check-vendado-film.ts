/* Headless check for the Vendado short.

   Three.js cannot present a frame without WebGL, but the set and the direction
   sheet are pure data: this walks the whole timeline, applies every shot, and
   asserts that nothing in the scene graph goes NaN or empty. Run with
   `pnpm film:check`. */

import * as THREE from "three";

import { applyFrame, cameraAt, SHOTS, TOTAL_DURATION, VOICE_TRACKS } from "../src/vendado/film/timeline";
import { buildWorld } from "../src/vendado/film/world";

const world = buildWorld();
const failures: string[] = [];
const step = 0.05;

let visibleMax = 0;
let meshCount = 0;
const seen = new Set<string>();

world.scene.traverse((object) => {
  if ((object as THREE.Mesh).isMesh) meshCount += 1;
});

const ASPECT = 9 / 16;

/** Where a world point lands on the 9:16 frame, in normalised device coords. */
function project(point: THREE.Vector3, camera: ReturnType<typeof cameraAt>) {
  const lens = new THREE.PerspectiveCamera(camera.fov, ASPECT, 0.05, 70);
  lens.position.copy(camera.position);
  lens.lookAt(camera.target);
  lens.updateMatrixWorld(true);
  lens.updateProjectionMatrix();
  return point.clone().project(lens);
}

const inFrame = (ndc: THREE.Vector3, margin = 0.98) =>
  Math.abs(ndc.x) <= margin && Math.abs(ndc.y) <= margin && ndc.z > 0 && ndc.z < 1;

const SUBJECTS: Record<string, { at: number; point: () => THREE.Vector3; label: string }[]> = {
  abertura: [{ at: 3, point: () => new THREE.Vector3(0, 0.94, -2.78), label: "TV" }],
  ruido: [{ at: 4, point: () => new THREE.Vector3(-2.55, 0.76, -1.15), label: "radio" }],
  alerta: [
    { at: 2.5, point: () => new THREE.Vector3(0, 0.94, -2.78), label: "TV" },
    { at: 8, point: () => new THREE.Vector3(-3.1, 1.65, -1.2), label: "janela" },
  ],
  venda: [{ at: 4, point: () => world.character.head.getWorldPosition(new THREE.Vector3()), label: "cabeça" }],
  passos: [{ at: 5, point: () => world.character.head.getWorldPosition(new THREE.Vector3()), label: "cabeça" }],
  agua: [{ at: 4, point: () => new THREE.Vector3(-0.45, 1.15, 12.94), label: "torneira" }],
  passaros: [
    { at: 3, point: () => new THREE.Vector3(0.92, 1.8, 12.86), label: "gaiola" },
    { at: 7, point: () => world.character.head.getWorldPosition(new THREE.Vector3()), label: "cabeça" },
  ],
  silencio: [
    { at: 2, point: () => new THREE.Vector3(0.92, 1.85, 12.86), label: "gaiola" },
    { at: 8, point: () => new THREE.Vector3(1.0, 1.1, 6.6), label: "porta" },
  ],
  fim: [{ at: 2, point: () => new THREE.Vector3(1.0, 1.1, 6.6), label: "porta" }],
};

const shotStarts = new Map<string, number>();
{
  let acc = 0;
  for (const shot of SHOTS) {
    shotStarts.set(shot.id, acc);
    acc += shot.duration;
  }
}

for (let time = 0; time < TOTAL_DURATION; time += step) {
  const info = applyFrame(world, time);
  const camera = cameraAt(time);
  seen.add(info.shot.id);

  const numbers = [
    camera.position.x,
    camera.position.y,
    camera.position.z,
    camera.target.x,
    camera.target.y,
    camera.target.z,
    camera.fov,
    world.character.root.position.x,
    world.character.root.position.y,
    world.character.root.position.z,
    world.character.spine.rotation.x,
    world.character.hipL.rotation.x,
    world.character.shoulderR.rotation.x,
    world.curtains.right.position.z,
    world.door.panel.rotation.y,
    world.kitchen.water.position.y,
    world.kitchen.cupWater.scale.y,
  ];
  for (const value of numbers) {
    if (!Number.isFinite(value)) failures.push(`${time.toFixed(2)}s ${info.shot.id}: non-finite value`);
  }

  let visible = 0;
  world.scene.traverse((object) => {
    if (object.visible) visible += 1;
  });
  visibleMax = Math.max(visibleMax, visible);
}

for (const shot of SHOTS) {
  if (!seen.has(shot.id)) failures.push(`shot never rendered: ${shot.id}`);
}

/* When the shot says he acts, he must be visible and inside the frame. */
const ACTOR_SHOTS = ["venda", "passos", "agua", "passaros", "silencio"];
for (const shotId of ACTOR_SHOTS) {
  const shot = SHOTS.find((entry) => entry.id === shotId);
  const start = shotStarts.get(shotId);
  if (!shot || start === undefined) continue;
  applyFrame(world, start + shot.duration * 0.6);
  world.scene.updateMatrixWorld(true);
  if (!world.character.root.visible) failures.push(`${shotId}: personagem invisível no plano em que atua`);
  /* A head that lands within 8% of the edge is a head the audience sees cut in
     half, which is what "in frame" must actually mean here. */
  const head = project(world.character.head.getWorldPosition(new THREE.Vector3()), cameraAt(start + shot.duration * 0.6));
  if (!inFrame(head, 0.84)) failures.push(`${shotId}: cabeça encostada na borda do quadro (x=${head.x.toFixed(2)} y=${head.y.toFixed(2)})`);
}

world.scene.updateMatrixWorld(true);
for (const [shotId, subjects] of Object.entries(SUBJECTS)) {
  const start = shotStarts.get(shotId);
  if (start === undefined) continue;
  for (const subject of subjects) {
    applyFrame(world, start + subject.at);
    world.scene.updateMatrixWorld(true);
    const ndc = project(subject.point(), cameraAt(start + subject.at));
    if (!inFrame(ndc)) {
      failures.push(
        `${shotId}: ${subject.label} fora do quadro (x=${ndc.x.toFixed(2)} y=${ndc.y.toFixed(2)} z=${ndc.z.toFixed(2)})`,
      );
    }
  }
}

const declared = SHOTS.reduce((sum, shot) => sum + shot.duration, 0);
if (Math.abs(declared - TOTAL_DURATION) > 1e-6) failures.push("shot durations do not add up");

for (const track of VOICE_TRACKS) {
  const shot = SHOTS.find((entry) => entry.id === track.shot);
  if (!shot) failures.push(`voice track without shot: ${track.shot}`);
  else if (track.at + track.length > shot.duration + 0.6) {
    failures.push(`narration ${track.src} outruns shot ${shot.id}`);
  }
}

console.log(`shots: ${SHOTS.length} · duration: ${TOTAL_DURATION.toFixed(1)}s · meshes: ${meshCount}`);
console.log(`peak visible nodes: ${visibleMax} · narration tracks: ${VOICE_TRACKS.length}`);

if (failures.length) {
  console.error(`\n${failures.length} problem(s):`);
  for (const failure of failures.slice(0, 20)) console.error(` - ${failure}`);
  process.exit(1);
}

console.log("film check: ok");
