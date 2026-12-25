/* The film's direction sheet.

   Every shot is a pure function of its own local time: `apply` writes the whole
   visual state for that instant and `camera` returns where the lens sits. The
   player resets the set before each call, so scrubbing to any point (and back)
   reproduces exactly the same frame. */

import * as THREE from "three";

import { applyPose, lerpPose, pose, type CamState, type World } from "./world";

export type OverlayCue =
  | { kind: "title"; from: number; to: number; title: string; subtitle: string }
  | { kind: "crt"; from: number; to: number; text: string; sub?: string }
  | { kind: "steps"; from: number; to: number }
  | { kind: "endcard"; from: number; to: number; title: string; line: string };

export type Shot = {
  id: string;
  label: string;
  duration: number;
  voice?: { src: string; at: number; length: number };
  caption?: { from: number; to: number; text: string };
  overlays: OverlayCue[];
  camera: (t: number) => CamState;
  apply: (world: World, t: number) => void;
};

type Vec3 = [number, number, number];

const V = (p: Vec3) => new THREE.Vector3(p[0], p[1], p[2]);
const mix = (a: number, b: number, k: number) => a + (b - a) * k;
const mixV = (a: Vec3, b: Vec3, k: number): THREE.Vector3 =>
  new THREE.Vector3(mix(a[0], b[0], k), mix(a[1], b[1], k), mix(a[2], b[2], k));
const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
const ease = (k: number) => {
  const t = clamp01(k);
  return t * t * (3 - 2 * t);
};
const ramp = (t: number, from: number, to: number) => ease((t - from) / (to - from));

/** Slow, organic drift so locked-off shots still breathe. */
function handheld(t: number, seed = 0, amount = 0.014) {
  return new THREE.Vector3(
    Math.sin(t * 1.13 + seed) * amount + Math.sin(t * 3.7 + seed * 2.3) * amount * 0.32,
    Math.cos(t * 0.91 + seed * 1.7) * amount * 0.8 + Math.sin(t * 4.1 + seed) * amount * 0.22,
    0,
  );
}

function cam(p: Vec3, target: Vec3, fov = 42, drift = 0.01, seed = 0, t = 0): CamState {
  const position = V(p).add(handheld(t, seed, drift));
  const look = V(target).add(handheld(t, seed + 5.5, drift * 0.6));
  return { position, target: look, fov };
}

/* ---------------------------------------------------------------- voices -- */

const VOICE = (n: number, length: number, at: number) => ({
  src: `/vendado/voice/${String(n).padStart(2, "0")}.mp3`,
  at,
  length,
});

/* ------------------------------------------------------------------ shots -- */

const opening: Shot = {
  id: "abertura",
  label: "Abertura",
  duration: 8.5,
  voice: VOICE(1, 4.99, 1.3),
  caption: {
    from: 1.2,
    to: 7.2,
    text: "Três dias atrás, eu ainda achava que enxergar era um direito.",
  },
  overlays: [
    {
      kind: "title",
      from: 2.1,
      to: 7.6,
      title: "MUNDO VENDADO",
      subtitle: "EPISÓDIO 1 · O INÍCIO",
    },
  ],
  camera: (t) => {
    const k = ease(clamp01(t / 8.5));
    return {
      position: mixV([1.15, 1.62, 2.75], [0.12, 1.08, 0.5], k),
      target: mixV([0.2, 1.32, -3.05], [0, 0.98, -2.9], k),
      fov: mix(48, 39, k),
    };
  },
  apply: (world, t) => {
    const flicker = 0.75 + Math.sin(t * 21.3) * 0.12 + Math.sin(t * 7.1) * 0.1;
    world.tv.screenMat.emissiveIntensity = 1.05 * flicker;
    world.tv.light.intensity = (1.5 + flicker * 1.1) * 2.4;
    world.lamp.light.intensity = (0.35) * 2.4;
    world.dust.material.opacity = 0.55;
    world.dust.rotation.y = t * 0.02;
    world.radio.light.intensity = (0.28) * 2.4;
    world.clock.minute.rotation.z = -2.1 - t * 0.004;
    world.clock.hour.rotation.z = -0.7 - t * 0.0004;
  },
};

const noise: Shot = {
  id: "ruido",
  label: "O ruído",
  duration: 9.5,
  voice: VOICE(2, 6.05, 1.4),
  caption: {
    from: 1.3,
    to: 8.2,
    text: "Tudo começou com um ruído. Primeiro no rádio. Depois, na televisão.",
  },
  overlays: [],
  camera: (t) => {
    const k = ease(clamp01(t / 9.5));
    return cam(
      [mix(-1.15, -1.52, k), mix(1.0, 1.06, k), mix(-1.62, -1.1, k)],
      [-2.48, 0.86, -1.15],
      33,
      0.009,
      3.2,
      t,
    );
  },
  apply: (world, t) => {
    const pulse = 0.72 + Math.sin(t * 9.4) * 0.18 + Math.sin(t * 23.1) * 0.1;
    world.radio.dialMat.emissiveIntensity = pulse * 1.5;
    world.radio.needle.position.x = 0.12 + Math.sin(t * 1.7) * 0.045 + Math.sin(t * 11.3) * 0.008;
    world.radio.light.intensity = (0.5 + pulse * 0.6) * 2.4;
    // The television keeps hissing in the next room; it paints the walls blue.
    world.tv.screenMat.emissiveIntensity = 0.72;
    world.tv.light.intensity = (0.85 + Math.sin(t * 17.7) * 0.25) * 2.4;
    world.lamp.light.intensity = (0.22) * 2.4;
    world.dust.material.opacity = 0.4;
    world.dust.rotation.y = t * 0.02;
  },
};

const T_ALERT_CUT = 5.4;

const alert: Shot = {
  id: "alerta",
  label: "O alerta",
  duration: 11,
  voice: VOICE(3, 7.87, 1),
  caption: {
    from: 1,
    to: 9.2,
    text: "A última transmissão não pediu, avisou: cubra os olhos. Não procure a origem do som.",
  },
  overlays: [
    { kind: "crt", from: 1.5, to: 5.2, text: "CUBRA OS OLHOS", sub: "NÃO PROCURE A ORIGEM DO SOM" },
  ],
  camera: (t) => {
    if (t < T_ALERT_CUT) {
      /* Portrait, 9:16 — so the camera has to stand back far enough that the
         whole 16:9 tube fits across the frame. Close-ups crop the warning. */
      const k = ease(clamp01(t / T_ALERT_CUT));
      return cam(
        [mix(0.03, -0.02, k), mix(1.06, 1.01, k), mix(-0.04, -0.34, k)],
        [0, 0.97, -2.8],
        38,
        0.006,
        1.1,
        t,
      );
    }
    const k = ease(clamp01((t - T_ALERT_CUT) / (11 - T_ALERT_CUT)));
    return cam(
      [mix(-0.5, -0.86, k), mix(1.34, 1.28, k), mix(-0.2, -0.62, k)],
      [-2.95, 1.62, -1.2],
      mix(46, 40, k),
      0.008,
      7.4,
      t,
    );
  },
  apply: (world, t) => {
    world.lamp.light.intensity = (0.18) * 2.4;
    if (t < T_ALERT_CUT) {
      const flicker = 0.9 + Math.sin(t * 31) * 0.14 + Math.sin(t * 11.3) * 0.1;
      const cutToStatic = t > 4.55;
      const broadcast = world.tv.broadcast;
      broadcast.mesh.visible = !cutToStatic;
      if (!cutToStatic) {
        const glitch = t < 1.6 ? 1 - ramp(t, 0.9, 1.6) : Math.max(0, Math.sin(t * 7.3) - 0.86) * 4;
        broadcast.draw?.(t, Math.max(0, glitch));
      }
      world.tv.screenMat.emissiveIntensity = cutToStatic ? 1.9 * flicker : 0.3;
      world.tv.light.color.setHex(cutToStatic ? 0x9cc8ff : 0xff9a72);
      world.tv.light.intensity = (2.4 * flicker) * 2.4;
      world.radio.light.intensity = (0.15) * 2.4;
      return;
    }

    // Second half: he stands at the window and pulls the curtain shut.
    world.tv.screenMat.emissiveIntensity = 0.35;
    world.tv.light.intensity = (0.6) * 2.4;
    world.radio.light.intensity = (0.1) * 2.4;
    world.dust.material.opacity = 0.35;

    world.lights.rim.position.set(0.6, 2.3, -2.3);
    world.lights.rim.target.position.set(-2.3, 1.25, -1.2);
    world.lights.rim.intensity = 1.25;

    const lt = t - T_ALERT_CUT;
    const reach = ramp(lt, 0.2, 1.1);
    const pull = ease(clamp01((lt - 1.2) / 2.6));
    world.curtains.right.position.z = mix(0.2, -1.15, pull);

    const standing = pose({ x: -2.34, y: 0, z: -1.2, yaw: -Math.PI / 2 });
    const grabbing = pose({
      x: -2.34,
      y: 0.01,
      z: -1.2,
      yaw: -Math.PI / 2,
      headX: -0.16,
      spineX: 0.05,
      armRX: -2.5,
      armRZ: 0.36,
      foreR: 0.25,
      legRX: 0.12,
    });
    const pulling = pose({
      x: -2.32,
      y: 0,
      z: -1.2,
      yaw: -Math.PI / 2 - 0.18,
      headX: -0.05,
      spineX: 0.12,
      armRX: -1.15,
      armRZ: 0.7,
      foreR: 0.55,
      legRX: 0.18,
      legLX: -0.12,
    });
    const blend = reach < 0.99 ? lerpPose(standing, grabbing, reach) : lerpPose(grabbing, pulling, pull);
    world.character.root.visible = true;
    world.character.blindfold.visible = false;
    applyPose(world.character, blend);
  },
};

const blindfold: Shot = {
  id: "venda",
  label: "A venda",
  duration: 9,
  voice: VOICE(4, 5.81, 1.2),
  caption: {
    from: 1.1,
    to: 7.6,
    text: "Eu obedeci. E desde então, minha casa virou um mapa que eu leio com as mãos.",
  },
  overlays: [],
  camera: (t) => {
    const k = ease(clamp01(t / 9));
    return cam(
      [mix(0.06, 0.42, k), mix(1.46, 1.32, k), mix(1.38, 1.16, k)],
      [2.0, 1.02, -0.57],
      38,
      0.011,
      2.4,
      t,
    );
  },
  apply: (world, t) => {
    world.lights.rim.position.set(-2.6, 2.2, 1.1);
    world.lights.rim.target.position.set(1.9, 1.15, -0.55);
    world.lights.rim.intensity = 1.15;
    world.tv.screenMat.emissiveIntensity = 0.5;
    world.tv.light.intensity = (0.85) * 2.4;
    world.lamp.light.intensity = (1.15 + Math.sin(t * 13.3) * 0.08) * 2.4;
    world.radio.light.intensity = (0.18) * 2.4;
    world.dust.material.opacity = 0.4;

    const sitting = pose({
      x: 1.98,
      y: 0,
      z: -0.55,
      yaw: -Math.PI / 2 + 0.18,
      hipY: 0.31,
      hipTilt: -0.18,
      spineX: 0.1,
      legLX: -1.32,
      legRX: -1.5,
      kneeL: 0.42,
      kneeR: 0.2,
      legLZ: 0.16,
      legRZ: -0.12,
      armLX: -2.05,
      armLZ: 0.5,
      foreL: 0.92,
      armRX: -2.15,
      armRZ: 0.62,
      foreR: 0.86,
      headX: -0.12,
    });
    const tied = pose({
      x: 1.98,
      y: 0,
      z: -0.55,
      yaw: -Math.PI / 2 + 0.18,
      hipY: 0.31,
      hipTilt: -0.18,
      spineX: 0.06,
      legLX: -1.32,
      legRX: -1.5,
      kneeL: 0.42,
      kneeR: 0.2,
      legLZ: 0.16,
      legRZ: -0.12,
      armLX: -0.35,
      armLZ: 0.18,
      foreL: 0.55,
      armRX: -0.28,
      armRZ: -0.2,
      foreR: 0.5,
      headX: 0.02,
    });

    const lowering = ramp(t, 2.6, 4.4);
    world.character.root.visible = true;
    world.character.blindfold.visible = true;
    world.character.blindfold.position.y = mix(0.018, 0.082, ramp(t, 1.1, 2.5));
    const breathing = Math.sin(t * 1.6) * 0.006;
    const p = lerpPose(sitting, tied, lowering);
    p.headX += breathing;
    p.spineX += breathing * 0.5;
    /* the whole chain moves: chest lifts with the breath, the neck gives, the
       wrists soften — a body at rest is never actually still */
    p.chestX = breathing * 1.8;
    p.chestY = Math.sin(t * 0.85) * 0.028;
    p.neckX = -0.03 + breathing * 1.2;
    p.neckY = Math.sin(t * 0.6) * 0.05;
    p.wristL = 0.12 + Math.sin(t * 1.3) * 0.06;
    p.wristR = 0.12 - Math.sin(t * 1.3) * 0.06;
    applyPose(world.character, p);
    world.character.tails.rotation.z = Math.sin(t * 2.1) * 0.08;
  },
};

const STEPS_TOTAL = 12;
const STEP_RATE = 1.72; // steps per second

export function stepCount(t: number) {
  return Math.max(0, Math.min(STEPS_TOTAL, Math.floor(t * STEP_RATE) - 1));
}

const steps: Shot = {
  id: "passos",
  label: "Os passos",
  duration: 10.5,
  voice: VOICE(5, 7.44, 1),
  caption: {
    from: 0.9,
    to: 8.8,
    text: "Doze passos até a cozinha. Eu conto todos. Nunca um a mais, nunca um a menos.",
  },
  overlays: [{ kind: "steps", from: 1.4, to: 9.4 }],
  camera: (t) => {
    const travel = clamp01((t - 0.35) / 7.6);
    const z = 3.7 + (8.55 - 3.7) * ease(travel);
    return cam(
      [0.18 + Math.sin(t * 0.7) * 0.03, 1.5 + Math.sin(t * 1.1) * 0.01, z - 3.0],
      [-0.4, 1.31, z + 0.5],
      40,
      0.006,
      4.8,
      t,
    );
  },
  apply: (world, t) => {
    world.lights.rim.position.set(0.5, 2.1, 9.4);
    world.lights.rim.target.position.set(-0.42, 1.2, 5.4);
    world.lights.rim.intensity = 1.1;
    world.corridor.light.intensity = (0.42 + Math.sin(t * 41) * 0.05 + Math.sin(t * 3.1) * 0.04) * 4;
    world.corridor.lampMat.emissiveIntensity = 0.35 + Math.sin(t * 41) * 0.04;
    world.tv.light.intensity = (0.12) * 2.4;
    world.tv.screenMat.emissiveIntensity = 0.1;
    world.lamp.light.intensity = (0.1) * 2.4;
    world.dust.material.opacity = 0.22;

    const travel = clamp01((t - 0.35) / 7.6);
    const z = 3.7 + (8.55 - 3.7) * ease(travel);
    const walking = travel > 0 && travel < 1 ? 1 : 0;
    const phase = t * 5.4;
    const swing = Math.sin(phase) * 0.52 * walking;
    const bob = Math.abs(Math.sin(phase)) * 0.018 * walking;

    const walk = pose({
      x: -0.42,
      y: bob,
      z,
      yaw: 0.06,
      hipY: 0.9 - bob * 0.4,
      spineX: 0.04,
      headX: 0.05,
      legLX: -swing,
      legRX: swing,
      kneeL: Math.max(0, Math.sin(phase)) * 0.55 * walking + 0.03,
      kneeR: Math.max(0, -Math.sin(phase)) * 0.55 * walking + 0.03,
      armLX: -0.08,
      armLZ: -1.16,
      foreL: 0.35,
      armRX: 0.22 * Math.sin(phase) * walking - 0.06,
      armRZ: -0.06,
      foreR: 0.3,
      headY: 0.04,
      /* the rig answers the step: hips twist, chest counters, wrists and ankles
         trail — without this the walk reads as a mannequin being slid along */
      chestY: -Math.sin(phase) * 0.07 * walking,
      chestX: 0.02 * Math.sin(phase * 2) * walking,
      neckX: 0.03 + Math.sin(phase * 2) * 0.02 * walking,
      wristL: 0.18 + Math.sin(phase * 0.5) * 0.12,
      wristR: -0.1 * Math.sin(phase) * walking,
      ankleL: -0.3 * Math.max(0, -Math.sin(phase)) * walking,
      ankleR: -0.3 * Math.max(0, Math.sin(phase)) * walking,
    });
    world.character.root.visible = true;
    world.character.blindfold.visible = true;
    applyPose(world.character, walk);
    world.hud.steps = stepCount(t);
  },
};

const water: Shot = {
  id: "agua",
  label: "A água",
  duration: 9,
  voice: VOICE(6, 6.19, 1),
  caption: {
    from: 1,
    to: 7.8,
    text: "A água tem um ritmo. Duas batidas na torneira e eu sei que ainda estou inteiro.",
  },
  overlays: [],
  camera: (t) => {
    const k = ease(clamp01(t / 9));
    return cam(
      [mix(-2.3, -2.18, k), mix(1.32, 1.27, k), mix(12.15, 12.08, k)],
      [-0.62, 1.16, 12.72],
      mix(60, 55, k),
      0.01,
      6.1,
      t,
    );
  },
  apply: (world, t) => {
    world.lights.rim.position.set(0.3, 2.3, 14.4);
    world.lights.rim.target.position.set(-0.5, 1.2, 12.4);
    world.lights.rim.intensity = 1.5;
    world.kitchen.light.intensity = 2.2;
    world.tv.screenMat.emissiveIntensity = 0;
    world.tv.light.intensity = (0) * 2.4;
    world.lamp.light.intensity = (0.05) * 2.4;
    world.radio.light.intensity = (0.05) * 2.4;
    world.corridor.light.intensity = (0.12) * 4;
    world.lights.moon.intensity = 2.2;
    world.kitchen.moonPatch.material.opacity = 0.09;
    world.dust.material.opacity = 0.3;

    const open = ramp(t, 1.9, 2.9);
    world.kitchen.handle.rotation.z = open * 1.5;
    const flow = ramp(t, 2.5, 3.2) * (1 - ramp(t, 7.8, 8.6));
    world.kitchen.water.visible = flow > 0.02;
    const stream = 0.12 + flow * 0.88;
    world.kitchen.water.scale.y = stream;
    world.kitchen.water.position.y = 1.27 - (0.34 * stream) / 2;
    world.kitchen.splash.visible = flow > 0.4;
    world.kitchen.splash.scale.setScalar(0.8 + Math.sin(t * 12) * 0.2);

    world.kitchen.cupWater.scale.y = Math.max(0.01, ramp(t, 3.4, 7.6));

    const reachPose = pose({
      x: -0.5,
      y: 0,
      z: 12.42,
      yaw: 0.12,
      spineX: 0.16,
      headX: 0.18,
      armRX: -1.18,
      foreR: 0.4,
      armRZ: -0.12,
      armLX: -0.12,
      armLZ: 0.06,
      foreL: 0.3,
    });
    const turnPose = pose({
      x: -0.5,
      y: 0,
      z: 12.42,
      yaw: 0.18,
      spineX: 0.2,
      headX: 0.24,
      armRX: -1.35,
      foreR: 0.55,
      armRZ: -0.2,
      armLX: -0.1,
      armLZ: 0.08,
      foreL: 0.35,
    });
    const holdPose = pose({
      x: -0.44,
      y: 0,
      z: 12.44,
      yaw: 0.1,
      spineX: 0.12,
      headX: 0.1,
      armRX: -0.95,
      foreR: 0.85,
      armRZ: 0.06,
      armLX: -0.06,
      armLZ: 0.04,
      foreL: 0.28,
    });
    let p = reachPose;
    if (t > 1.6) p = lerpPose(reachPose, turnPose, ramp(t, 1.6, 2.6));
    if (t > 3.2) p = lerpPose(turnPose, holdPose, ramp(t, 3.2, 5.0));
    p.headY = Math.sin(t * 0.8) * 0.06;
    // the cup is held, not welded: wrist tips with the pour, weight settles
    p.wristR = 0.34 * ramp(t, 3.0, 5.2) + Math.sin(t * 1.1) * 0.03;
    p.wristL = 0.1;
    p.neckX = 0.04;
    p.chestX = 0.03 + Math.sin(t * 1.2) * 0.01;
    p.ankleR = 0.05;
    world.character.root.visible = true;
    world.character.blindfold.visible = true;
    applyPose(world.character, p);
  },
};

const birds: Shot = {
  id: "passaros",
  label: "Os pássaros",
  duration: 9.5,
  voice: VOICE(7, 6.48, 1),
  caption: {
    from: 1,
    to: 8,
    text: "Os pássaros cantam quando é seguro. Quando eles se calam, eu paro de respirar também.",
  },
  overlays: [],
  camera: (t) => {
    if (t >= 5.2) {
      const k = ease(clamp01((t - 5.2) / 4.3));
      return cam(
        [mix(-0.5, -0.62, k), mix(1.52, 1.48, k), mix(10.42, 10.3, k)],
        [-1.3, 1.18, 12.4],
        38,
        0.008,
        9.3,
        t,
      );
    }
    const k = ease(clamp01(t / 5.2));
    return cam(
      [mix(0.3, 0.16, k), mix(1.76, 1.72, k), mix(11.05, 11.62, k)],
      [0.92, 1.87, 12.86],
      mix(38, 34, k),
      0.008,
      9.3,
      t,
    );
  },
  apply: (world, t) => {
    world.tv.light.intensity = (0) * 2.4;
    world.tv.screenMat.emissiveIntensity = 0;
    world.lamp.light.intensity = (0.02) * 2.4;
    world.radio.light.intensity = (0.05) * 2.4;
    world.corridor.light.intensity = (0.1) * 4;
    world.lights.moon.intensity = 2.8;
    world.lights.windowFill.intensity = 0.9;
    world.kitchen.moonPatch.material.opacity = 0.12;
    world.dust.material.opacity = 0.34;

    // Two canaries on the perch: small hops, head ticks, tails flicking.
    world.kitchen.birds.forEach((bird, index) => {
      const base = world.kitchen.birdBase[index];
      const hop = Math.max(0, Math.sin(t * 1.9 + index * 2.4));
      const settle = Math.sin(t * 0.6 + index * 1.3) * 0.01;
      bird.position.set(base.x + settle, base.y + hop * 0.026, base.z);
      bird.rotation.set(
        Math.sin(t * 2.7 + index) * 0.05,
        base.yaw + Math.sin(t * 0.8 + index * 1.7) * 0.55,
        Math.sin(t * 3.4 + index) * 0.04,
      );
      bird.visible = true;
    });
    world.lights.rim.position.set(1.3, 2.35, 14.3);
    world.lights.rim.target.position.set(-1.2, 1.25, 12.2);
    world.lights.rim.intensity = 1.2;

    const watching = pose({
      x: -1.35,
      y: 0,
      z: 12.35,
      yaw: 0.5,
      spineX: 0.04,
      headX: -0.22,
      headY: 0.1,
      armLX: -0.06,
      armRX: 0.02,
      foreL: 0.35,
      foreR: 0.35,
    });
    const p = { ...watching };
    p.spineX += Math.sin(t * 1.5) * 0.008;
    p.headY += Math.sin(t * 0.68) * 0.05;
    world.character.root.visible = true;
    world.character.blindfold.visible = true;
    applyPose(world.character, p);
  },
};

const T_DOOR_CUT = 4.8;
const KNOCKS = [6.2, 7.15, 8.1];

const silence: Shot = {
  id: "silencio",
  label: "O silêncio",
  duration: 11,
  voice: VOICE(8, 7.44, 1),
  caption: {
    from: 1,
    to: 9.4,
    text: "Hoje eles não cantaram. E alguém bateu na porta. A pergunta é: ainda é alguém?",
  },
  overlays: [],
  camera: (t) => {
    if (t < T_DOOR_CUT) {
      const k = ease(clamp01(t / T_DOOR_CUT));
      return cam(
        [mix(0.3, 0.13, k), mix(1.75, 1.7, k), mix(11.2, 11.72, k)],
        [0.9, 1.86, 12.86],
        mix(36, 32, k),
        0.006,
        11.7,
        t,
      );
    }
    const lt = t - T_DOOR_CUT;
    const k = ease(clamp01(lt / (11 - T_DOOR_CUT)));
    return cam(
      [mix(-0.08, 0.0, k), mix(1.4, 1.36, k), mix(4.32, 4.18, k)],
      [0.86, 1.14, 6.66],
      mix(47, 43, k),
      0.009,
      13.9,
      t,
    );
  },
  apply: (world, t) => {
    world.lamp.light.intensity = (t < T_DOOR_CUT ? 0.02 : 0.02) * 2.4;
    world.tv.light.intensity = (0) * 2.4;
    world.tv.screenMat.emissiveIntensity = 0;
    world.radio.light.intensity = (t > T_DOOR_CUT ? 0 : 0.04) * 2.4;

    if (t < T_DOOR_CUT) {
      world.lights.moon.intensity = mix(2.8, 1.1, ramp(t, 1.6, 4.4));
      world.lights.windowFill.intensity = mix(0.9, 0.35, ramp(t, 1.6, 4.4));
      world.kitchen.moonPatch.material.opacity = mix(0.12, 0.05, ramp(t, 1.6, 4.4));
      world.corridor.light.intensity = (0.06) * 4;
      world.dust.material.opacity = 0.2;

      // They do not sing today: no hops, no head ticks, just stillness.
      world.kitchen.birds.forEach((bird, index) => {
        const base = world.kitchen.birdBase[index];
        const startle = Math.max(0, Math.sin(t * 2.4 - 0.3)) * 0.01 * (t > 1.4 ? 1 : 0);
        bird.position.set(base.x, base.y + startle, base.z);
        bird.rotation.set(0, base.yaw + Math.sin(t * 0.35 + index * 2) * 0.06, 0);
        bird.visible = true;
      });
      world.lights.rim.position.set(1.3, 2.35, 14.3);
      world.lights.rim.target.position.set(-1.2, 1.25, 12.2);
      world.lights.rim.intensity = 0.7;

      const listening = pose({
        x: -1.35,
        y: 0,
        z: 12.35,
        yaw: 0.42,
        spineX: 0.01,
        headX: -0.3,
        headY: 0.04,
        armLX: -0.03,
        armRX: -0.02,
        foreL: 0.4,
        foreR: 0.4,
      });
      const p = { ...listening };
      p.headX += Math.sin(t * 0.9) * 0.02;
      p.spineX += Math.sin(t * 1.25) * 0.01;
      world.character.root.visible = true;
      world.character.blindfold.visible = true;
      applyPose(world.character, p);
      return;
    }

    world.lights.moon.intensity = 0.8;
    world.lights.windowFill.intensity = 0.22;
    world.kitchen.moonPatch.material.opacity = 0.02;
    world.corridor.light.intensity = (0.22) * 4;
    world.corridor.lampMat.emissiveIntensity = 0.18;
    world.dust.material.opacity = 0.14;

    let shake = 0;
    for (const knock of KNOCKS) {
      if (t >= knock) {
        const dt = t - knock;
        shake += 0.028 * Math.exp(-dt * 9) * Math.sin(dt * 58);
      }
    }
    world.door.panel.rotation.y = shake;
    world.door.group.position.x = 1.02 + shake * 0.12;

    const waiting = pose({
      x: 0.62,
      y: 0,
      z: 6.28,
      yaw: Math.PI / 2 - 0.12,
      spineX: 0.02,
      headX: -0.06,
      armLX: 0.02,
      armRX: 0.01,
      foreL: 0.3,
      foreR: 0.3,
    });
    const flinch = { ...waiting };
    flinch.spineX -= shake * 6;
    flinch.headX -= shake * 4;
    flinch.armRX -= Math.abs(shake) * 3;
    world.character.root.visible = true;
    world.character.blindfold.visible = true;
    applyPose(world.character, flinch);
  },
};

const end: Shot = {
  id: "fim",
  label: "Fim do episódio",
  duration: 7,
  voice: VOICE(9, 3.12, 0.7),
  caption: { from: 0.7, to: 4.6, text: "Mundo Vendado. O início." },
  overlays: [
    { kind: "endcard", from: 1.4, to: 12, title: "MUNDO VENDADO", line: "EP. 1 · O INÍCIO — CONTINUA" },
  ],
  camera: (t) => {
    const k = ease(clamp01(t / 7));
    return cam(
      [mix(-0.08, -0.02, k), mix(1.4, 1.45, k), mix(4.3, 3.86, k)],
      [0.86, 1.16, 6.66],
      mix(46, 42, k),
      0.006,
      15.2,
      t,
    );
  },
  apply: (world, t) => {
    world.tv.light.intensity = (0) * 2.4;
    world.tv.screenMat.emissiveIntensity = 0;
    world.lamp.light.intensity = (0) * 2.4;
    world.radio.light.intensity = (0) * 2.4;
    world.lights.moon.intensity = 0.5;
    world.lights.windowFill.intensity = 0.2;
    world.kitchen.moonPatch.material.opacity = 0;
    world.corridor.light.intensity = (0.16 * (1 - ramp(t, 0.5, 4.2))) * 4;
    world.corridor.lampMat.emissiveIntensity = 0.12 * (1 - ramp(t, 0.5, 4.2));
    world.dust.material.opacity = 0.1;
    world.door.panel.rotation.y = 0;

    const waiting = pose({
      x: 0.62,
      y: 0,
      z: 6.28,
      yaw: Math.PI / 2 - 0.12,
      spineX: 0.01,
      headX: 0.02,
      armLX: 0.02,
      armRX: 0.01,
      foreL: 0.3,
      foreR: 0.3,
    });
    waiting.spineX += Math.sin(t * 1.4) * 0.006;
    world.character.root.visible = true;
    world.character.blindfold.visible = true;
    applyPose(world.character, waiting);
  },
};

export const SHOTS: Shot[] = [opening, noise, alert, blindfold, steps, water, birds, silence, end];

export const TOTAL_DURATION = SHOTS.reduce((sum, shot) => sum + shot.duration, 0);

export function shotAt(time: number) {
  const clamped = Math.max(0, Math.min(TOTAL_DURATION - 0.0001, time));
  let acc = 0;
  for (let i = 0; i < SHOTS.length; i += 1) {
    const shot = SHOTS[i];
    if (clamped < acc + shot.duration) {
      return { shot, index: i, local: clamped - acc, start: acc };
    }
    acc += shot.duration;
  }
  const last = SHOTS[SHOTS.length - 1];
  return { shot: last, index: SHOTS.length - 1, local: last.duration, start: TOTAL_DURATION - last.duration };
}

/** Global narration schedule, derived from each shot's local cue. */
export const VOICE_TRACKS = (() => {
  let acc = 0;
  return SHOTS.flatMap((shot) => {
    const entry = shot.voice
      ? { ...shot.voice, start: acc + shot.voice.at, shot: shot.id, caption: shot.caption?.text ?? "" }
      : null;
    acc += shot.duration;
    return entry ? [entry] : [];
  });
})();

export type VoiceTrack = (typeof VOICE_TRACKS)[number];

/** Writes every visible value for a given film time. Safe to call with any t. */
export function applyFrame(world: World, time: number) {
  const { shot, local, index } = shotAt(time);
  world.reset();
  shot.apply(world, local);
  world.tv.staticMap.update(time, 0.55 + world.tv.screenMat.emissiveIntensity * 0.5);
  world.dust.position.y = Math.sin(time * 0.25) * 0.05;
  return { shot, local, index };
}

export function cameraAt(time: number): CamState {
  const { shot, local } = shotAt(time);
  return shot.camera(local);
}

export type FrameInfo = { time: number; shotIndex: number; shot: Shot; local: number };

export function frameInfo(time: number): FrameInfo {
  const { shot, local, index } = shotAt(time);
  return { time, shotIndex: index, shot, local };
}
