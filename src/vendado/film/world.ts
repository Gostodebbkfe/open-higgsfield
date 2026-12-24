/* The set for "Mundo Vendado — Ep. 1".

   One small apartment, built from primitives, with a low-poly protagonist whose
   pose is a plain data object. The timeline (timeline.ts) owns every animated
   value; this module only knows how to build the set and how to put it back to
   its neutral state so any frame can be rendered from a cold seek. */

import * as THREE from "three";

import { grainTexture, skyTexture, staticTexture } from "./textures";

export type CamState = {
  position: THREE.Vector3;
  target: THREE.Vector3;
  fov: number;
};

export type Pose = {
  x: number;
  y: number;
  z: number;
  yaw: number;
  hipY: number;
  hipTilt: number;
  spineX: number;
  spineY: number;
  headX: number;
  headY: number;
  armLX: number;
  armLY: number;
  armLZ: number;
  foreL: number;
  armRX: number;
  armRY: number;
  armRZ: number;
  foreR: number;
  legLX: number;
  legLZ: number;
  kneeL: number;
  legRX: number;
  legRZ: number;
  kneeR: number;
  lean: number;
};

export const STANDING: Pose = {
  x: 0,
  y: 0,
  z: 0,
  yaw: 0,
  hipY: 0.92,
  hipTilt: 0,
  spineX: 0,
  spineY: 0,
  headX: 0,
  headY: 0,
  armLX: 0.05,
  armLY: 0,
  armLZ: 0.08,
  foreL: 0.16,
  armRX: 0.05,
  armRY: 0,
  armRZ: -0.08,
  foreR: 0.16,
  legLX: 0,
  legLZ: 0.02,
  kneeL: 0.02,
  legRX: 0,
  legRZ: -0.02,
  kneeR: 0.02,
  lean: 0,
};

const POSE_KEYS = Object.keys(STANDING) as (keyof Pose)[];

export function pose(overrides: Partial<Pose> = {}): Pose {
  return { ...STANDING, ...overrides };
}

export function lerpPose(a: Pose, b: Pose, k: number): Pose {
  const t = Math.max(0, Math.min(1, k));
  const out = { ...a };
  for (const key of POSE_KEYS) out[key] = a[key] + (b[key] - a[key]) * t;
  return out;
}

export type Character = {
  root: THREE.Group;
  hips: THREE.Group;
  spine: THREE.Group;
  head: THREE.Group;
  shoulderL: THREE.Group;
  elbowL: THREE.Group;
  shoulderR: THREE.Group;
  elbowR: THREE.Group;
  hipL: THREE.Group;
  kneeL: THREE.Group;
  hipR: THREE.Group;
  kneeR: THREE.Group;
  blindfold: THREE.Group;
  tails: THREE.Group;
  materials: { cloth: THREE.MeshStandardMaterial; skin: THREE.MeshStandardMaterial; blind: THREE.MeshStandardMaterial };
};

function box(w: number, h: number, d: number, material: THREE.Material) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), material);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

function cyl(radiusTop: number, radiusBottom: number, height: number, material: THREE.Material, segments = 10) {
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(radiusTop, radiusBottom, height, segments), material);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

function at<T extends THREE.Object3D>(object: T, x: number, y: number, z: number): T {
  object.position.set(x, y, z);
  return object;
}

function limb(length: number, radius: number, material: THREE.Material, taper = 0.78) {
  const pivot = new THREE.Group();
  const mesh = cyl(radius * taper, radius, length, material, 8);
  mesh.position.y = -length / 2;
  pivot.add(mesh);
  return pivot;
}

function buildCharacter(cloth: THREE.MeshStandardMaterial, skin: THREE.MeshStandardMaterial, blind: THREE.MeshStandardMaterial): Character {
  const root = new THREE.Group();
  const hips = new THREE.Group();
  hips.position.y = STANDING.hipY;
  root.add(hips);

  const pelvis = box(0.34, 0.24, 0.22, cloth);
  at(pelvis, 0, -0.04, 0);
  hips.add(pelvis);

  const spine = new THREE.Group();
  at(spine, 0, 0.06, 0);
  hips.add(spine);

  const torso = box(0.4, 0.5, 0.24, cloth);
  at(torso, 0, 0.27, 0);
  spine.add(torso);
  const chest = box(0.36, 0.16, 0.25, cloth);
  at(chest, 0, 0.5, 0);
  spine.add(chest);

  const neck = cyl(0.055, 0.07, 0.1, skin, 8);
  at(neck, 0, 0.6, 0);
  spine.add(neck);

  const head = new THREE.Group();
  at(head, 0, 0.64, 0);
  spine.add(head);
  const skull = box(0.185, 0.22, 0.19, skin);
  at(skull, 0, 0.1, 0.004);
  head.add(skull);
  const hair = box(0.2, 0.1, 0.2, cloth);
  at(hair, 0, 0.185, -0.004);
  head.add(hair);

  const blindfold = new THREE.Group();
  at(blindfold, 0, 0.1, 0);
  head.add(blindfold);
  const band = box(0.207, 0.058, 0.212, blind);
  blindfold.add(band);
  const knot = box(0.05, 0.05, 0.05, blind);
  at(knot, 0, 0, -0.11);
  blindfold.add(knot);
  const tails = new THREE.Group();
  at(tails, 0, -0.02, -0.12);
  blindfold.add(tails);
  for (const side of [-1, 1]) {
    const tail = box(0.032, 0.17, 0.012, blind);
    at(tail, side * 0.028, -0.08, 0);
    tail.rotation.z = side * 0.16;
    tails.add(tail);
  }

  const shoulderL = limb(0.28, 0.052, cloth);
  at(shoulderL, -0.22, 0.48, 0);
  shoulderL.rotation.z = 0.08;
  spine.add(shoulderL);
  const elbowL = new THREE.Group();
  at(elbowL, 0, -0.28, 0);
  shoulderL.add(elbowL);
  const forearmL = limb(0.26, 0.045, cloth, 0.85);
  elbowL.add(forearmL);
  const handL = box(0.07, 0.1, 0.055, skin);
  at(handL, 0, -0.29, 0);
  elbowL.add(handL);

  const shoulderR = limb(0.28, 0.052, cloth);
  at(shoulderR, 0.22, 0.48, 0);
  shoulderR.rotation.z = -0.08;
  spine.add(shoulderR);
  const elbowR = new THREE.Group();
  at(elbowR, 0, -0.28, 0);
  shoulderR.add(elbowR);
  const forearmR = limb(0.26, 0.045, cloth, 0.85);
  elbowR.add(forearmR);
  const handR = box(0.07, 0.1, 0.055, skin);
  at(handR, 0, -0.29, 0);
  elbowR.add(handR);

  const hipL = limb(0.44, 0.075, cloth, 0.85);
  at(hipL, -0.1, -0.06, 0);
  hips.add(hipL);
  const kneeL = new THREE.Group();
  at(kneeL, 0, -0.44, 0);
  hipL.add(kneeL);
  const shinL = limb(0.44, 0.062, cloth, 0.8);
  kneeL.add(shinL);
  const footL = box(0.09, 0.07, 0.2, cloth);
  at(footL, 0, -0.45, 0.05);
  kneeL.add(footL);

  const hipR = limb(0.44, 0.075, cloth, 0.85);
  at(hipR, 0.1, -0.06, 0);
  hips.add(hipR);
  const kneeR = new THREE.Group();
  at(kneeR, 0, -0.44, 0);
  hipR.add(kneeR);
  const shinR = limb(0.44, 0.062, cloth, 0.8);
  kneeR.add(shinR);
  const footR = box(0.09, 0.07, 0.2, cloth);
  at(footR, 0, -0.45, 0.05);
  kneeR.add(footR);

  return {
    root,
    hips,
    spine,
    head,
    shoulderL,
    elbowL,
    shoulderR,
    elbowR,
    hipL,
    kneeL,
    hipR,
    kneeR,
    blindfold,
    tails,
    materials: { cloth, skin, blind },
  };
}

export function applyPose(character: Character, pose: Pose) {
  const c = character;
  c.root.position.set(pose.x, pose.y, pose.z);
  c.root.rotation.y = pose.yaw;
  c.hips.position.y = pose.hipY;
  c.hips.rotation.x = pose.hipTilt;
  c.spine.rotation.set(pose.spineX, pose.spineY, pose.lean);
  c.head.rotation.set(pose.headX, pose.headY, 0);
  c.shoulderL.rotation.set(pose.armLX, pose.armLY, 0.08 + pose.armLZ);
  c.shoulderR.rotation.set(pose.armRX, pose.armRY, -0.08 - pose.armRZ);
  c.elbowL.rotation.x = -pose.foreL;
  c.elbowR.rotation.x = -pose.foreR;
  c.hipL.rotation.set(pose.legLX, 0, 0.02 + pose.legLZ);
  c.hipR.rotation.set(pose.legRX, 0, -0.02 - pose.legRZ);
  c.kneeL.rotation.x = -pose.kneeL;
  c.kneeR.rotation.x = -pose.kneeR;
}

export function buildWorld() {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x030406);
  scene.fog = new THREE.FogExp2(0x04060a, 0.038);

  const grain = grainTexture(128, 22, 244);
  grain.repeat.set(3, 3);
  const grainFine = grainTexture(96, 16, 248);

  const mat = {
    wall: new THREE.MeshStandardMaterial({ color: 0x3a3d44, roughness: 0.98, map: grain }),
    wallDark: new THREE.MeshStandardMaterial({ color: 0x24262c, roughness: 0.98, map: grain }),
    ceiling: new THREE.MeshStandardMaterial({ color: 0x2a2c32, roughness: 1 }),
    floor: new THREE.MeshStandardMaterial({ color: 0x3b3026, roughness: 0.82, map: grain, metalness: 0.05 }),
    corridorFloor: new THREE.MeshStandardMaterial({ color: 0x2f2a25, roughness: 0.9, map: grain }),
    rug: new THREE.MeshStandardMaterial({ color: 0x2c3038, roughness: 1, map: grain }),
    wood: new THREE.MeshStandardMaterial({ color: 0x4a3728, roughness: 0.72 }),
    darkWood: new THREE.MeshStandardMaterial({ color: 0x2e211a, roughness: 0.8 }),
    metal: new THREE.MeshStandardMaterial({ color: 0x6a6f78, roughness: 0.36, metalness: 0.9 }),
    darkMetal: new THREE.MeshStandardMaterial({ color: 0x24262b, roughness: 0.5, metalness: 0.7 }),
    plastic: new THREE.MeshStandardMaterial({ color: 0x1b1d21, roughness: 0.55 }),
    cloth: new THREE.MeshStandardMaterial({ color: 0x33373f, roughness: 1, map: grain, flatShading: true }),
    clothDark: new THREE.MeshStandardMaterial({ color: 0x22252b, roughness: 1, map: grain, flatShading: true }),
    skin: new THREE.MeshStandardMaterial({ color: 0x9a7559, roughness: 0.88, map: grainFine, flatShading: true }),
    blind: new THREE.MeshStandardMaterial({ color: 0xd8ccb2, roughness: 0.95, map: grainFine, flatShading: true }),
    glass: new THREE.MeshPhysicalMaterial({
      color: 0xa8c6ff,
      roughness: 0.08,
      metalness: 0,
      transparent: true,
      opacity: 0.14,
      side: THREE.DoubleSide,
    }),
    tvBody: new THREE.MeshStandardMaterial({ color: 0x14161a, roughness: 0.5, metalness: 0.3 }),
    paper: new THREE.MeshStandardMaterial({ color: 0x6e6a5e, roughness: 1 }),
    water: new THREE.MeshPhysicalMaterial({
      color: 0xbfe0ff,
      transparent: true,
      opacity: 0.55,
      roughness: 0.1,
      metalness: 0,
      emissive: 0x1b3a55,
      emissiveIntensity: 0.6,
    }),
    bird: new THREE.MeshStandardMaterial({ color: 0x0c0f14, roughness: 0.9, flatShading: true }),
  };

  // ——————————————————————————————————————————————— sala ————————————————————
  const sala = new THREE.Group();
  scene.add(sala);

  const floor = box(6.4, 0.1, 6.4, mat.floor);
  at(floor, 0, -0.05, 0);
  sala.add(floor);

  const ceiling = box(6.4, 0.1, 6.4, mat.ceiling);
  at(ceiling, 0, 2.78, 0);
  sala.add(ceiling);

  const backWall = box(6.4, 2.8, 0.14, mat.wall);
  at(backWall, 0, 1.4, -3.2);
  sala.add(backWall);

  const rightWall = box(0.14, 2.8, 6.4, mat.wallDark);
  at(rightWall, 3.2, 1.4, 0);
  sala.add(rightWall);

  // Left wall, carved around the window (z −2.05…−0.35, y 1.0…2.25).
  const winZ0 = -2.05;
  const winZ1 = -0.35;
  const winY0 = 1.0;
  const winY1 = 2.25;
  const leftBelow = box(0.14, winY0, 1.7, mat.wall);
  at(leftBelow, -3.2, winY0 / 2, (winZ0 + winZ1) / 2);
  sala.add(leftBelow);
  const leftAbove = box(0.14, 2.8 - winY1, 1.7, mat.wall);
  at(leftAbove, -3.2, (winY1 + 2.8) / 2, (winZ0 + winZ1) / 2);
  sala.add(leftAbove);
  const leftFar = box(0.14, 2.8, 1.15, mat.wall);
  at(leftFar, -3.2, 1.4, -2.625);
  sala.add(leftFar);
  const leftNear = box(0.14, 2.8, 3.55, mat.wall);
  at(leftNear, -3.2, 1.4, 1.425);
  sala.add(leftNear);

  // Front wall with the doorway to the corridor (x −0.55…0.55).
  const frontLeft = box(2.65, 2.8, 0.14, mat.wall);
  at(frontLeft, -1.875, 1.4, 3.2);
  sala.add(frontLeft);
  const frontRight = box(2.65, 2.8, 0.14, mat.wall);
  at(frontRight, 1.875, 1.4, 3.2);
  sala.add(frontRight);
  const frontTop = box(1.1, 0.7, 0.14, mat.wall);
  at(frontTop, 0, 2.45, 3.2);
  sala.add(frontTop);

  // Window frame, sill and glass.
  const frameMat = mat.darkWood;
  const winFrame = new THREE.Group();
  at(winFrame, -3.15, 0, (winZ0 + winZ1) / 2);
  sala.add(winFrame);
  const sill = box(0.3, 0.08, 1.8, frameMat);
  at(sill, 0, winY0, 0);
  winFrame.add(sill);
  for (const y of [winY0 + 0.05, winY1]) {
    const rail = box(0.12, 0.07, 1.78, frameMat);
    at(rail, 0, y, 0);
    winFrame.add(rail);
  }
  for (const z of [-0.82, 0, 0.82]) {
    const mullion = box(0.12, winY1 - winY0, 0.07, frameMat);
    at(mullion, 0, (winY0 + winY1) / 2, z);
    winFrame.add(mullion);
  }
  const glass = new THREE.Mesh(new THREE.PlaneGeometry(1.66, winY1 - winY0 - 0.1), mat.glass);
  glass.position.set(-3.12, (winY0 + winY1) / 2, 0);
  glass.rotation.y = Math.PI / 2;
  sala.add(glass);

  // Curtains on a rail: two panels that can slide across the window.
  const curtainRail = box(0.05, 0.05, 2.9, mat.darkMetal);
  at(curtainRail, -2.98, 2.32, (winZ0 + winZ1) / 2);
  sala.add(curtainRail);
  const curtainMat = new THREE.MeshStandardMaterial({
    color: 0x1d2026,
    roughness: 1,
    side: THREE.DoubleSide,
    map: grain,
  });
  const makeCurtain = (foldSign: number) => {
    const group = new THREE.Group();
    for (let i = 0; i < 7; i += 1) {
      const strip = new THREE.Mesh(new THREE.PlaneGeometry(0.1, 1.32, 1, 1), curtainMat);
      strip.position.set(0, 0, (i - 3) * 0.1);
      strip.rotation.y = foldSign * (i % 2 === 0 ? 0.35 : -0.35);
      strip.castShadow = false;
      group.add(strip);
    }
    return group;
  };
  const curtainL = makeCurtain(1);
  at(curtainL, -2.94, 1.66, winZ0 - 0.55);
  sala.add(curtainL);
  const curtainR = makeCurtain(-1);
  at(curtainR, -2.94, 1.66, winZ1 + 0.55);
  sala.add(curtainR);

  // TV on a low stand, against the back wall.
  const tvStand = box(2.0, 0.44, 0.5, mat.darkWood);
  at(tvStand, 0, 0.22, -2.85);
  sala.add(tvStand);
  const standShelf = box(1.85, 0.05, 0.42, mat.darkWood);
  at(standShelf, 0, 0.24, -2.83);
  sala.add(standShelf);

  const tvGroup = new THREE.Group();
  at(tvGroup, 0, 0.94, -2.86);
  sala.add(tvGroup);
  const tvBody = box(1.34, 0.82, 0.12, mat.tvBody);
  tvGroup.add(tvBody);
  const tvBezel = box(1.2, 0.7, 0.03, mat.darkMetal);
  at(tvBezel, 0, 0.01, 0.06);
  tvGroup.add(tvBezel);

  const staticMap = staticTexture(140, 104);
  const screenMat = new THREE.MeshStandardMaterial({
    color: 0x000000,
    emissive: 0xffffff,
    emissiveMap: staticMap.texture,
    emissiveIntensity: 1.2,
    roughness: 0.4,
  });
  const screen = new THREE.Mesh(new THREE.PlaneGeometry(1.16, 0.66), screenMat);
  at(screen, 0, 0.01, 0.075);
  tvGroup.add(screen);

  const tvLight = new THREE.PointLight(0x9cc8ff, 0, 10, 1.5);
  at(tvLight, 0, 0.05, 0.5);
  tvGroup.add(tvLight);

  // Sofa against the right wall.
  const sofa = new THREE.Group();
  at(sofa, 2.55, 0, -0.6);
  sala.add(sofa);
  const seat = box(0.72, 0.28, 2.0, mat.cloth);
  at(seat, 0, 0.34, 0);
  sofa.add(seat);
  const backRest = box(0.22, 0.62, 2.0, mat.cloth);
  at(backRest, 0.27, 0.62, 0);
  sofa.add(backRest);
  for (const z of [-0.95, 0.95]) {
    const arm = box(0.72, 0.36, 0.2, mat.cloth);
    at(arm, 0, 0.58, z);
    sofa.add(arm);
  }
  for (const z of [-0.5, 0.5]) {
    const cushion = box(0.62, 0.12, 0.86, mat.clothDark);
    at(cushion, -0.02, 0.5, z);
    sofa.add(cushion);
  }

  // Side table + radio.
  const sideTable = box(0.62, 0.06, 0.9, mat.wood);
  at(sideTable, -2.62, 0.56, -1.15);
  sala.add(sideTable);
  for (const dz of [-0.36, 0.36]) {
    for (const dx of [-0.24, 0.24]) {
      const leg = box(0.05, 0.54, 0.05, mat.darkWood);
      at(leg, -2.62 + dx, 0.27, -1.15 + dz);
      sala.add(leg);
    }
  }

  const radio = new THREE.Group();
  at(radio, -2.6, 0.64, -1.15);
  radio.rotation.y = Math.PI / 2 - 0.22;
  sala.add(radio);
  const radioBody = box(0.44, 0.2, 0.16, mat.darkWood);
  at(radioBody, 0, 0.1, 0);
  radio.add(radioBody);
  const radioFace = box(0.34, 0.14, 0.02, mat.paper);
  at(radioFace, 0, 0.1, 0.085);
  radio.add(radioFace);
  const radioGrill = box(0.2, 0.11, 0.01, mat.darkMetal);
  at(radioGrill, -0.07, 0.1, 0.098);
  radio.add(radioGrill);
  const dialMat = new THREE.MeshStandardMaterial({
    color: 0x2a1d12,
    emissive: 0xffa24a,
    emissiveIntensity: 1,
    roughness: 0.6,
  });
  const dial = box(0.1, 0.03, 0.012, dialMat);
  at(dial, 0.12, 0.1, 0.098);
  radio.add(dial);
  const needle = box(0.008, 0.026, 0.014, mat.metal);
  at(needle, 0.12, 0.1, 0.104);
  radio.add(needle);
  const antenna = cyl(0.004, 0.004, 0.62, mat.metal, 6);
  at(antenna, 0.15, 0.42, -0.03);
  antenna.rotation.z = 0.24;
  radio.add(antenna);
  const radioLight = new THREE.PointLight(0xffa04a, 0.9, 3.2, 1.8);
  at(radioLight, 0.16, 0.14, 0.12);
  radio.add(radioLight);

  // Floor lamp in the right corner.
  const lamp = new THREE.Group();
  at(lamp, 2.6, 0, 1.85);
  sala.add(lamp);
  const lampPole = cyl(0.02, 0.028, 1.5, mat.darkMetal, 8);
  at(lampPole, 0, 0.75, 0);
  lamp.add(lampPole);
  const lampBase = cyl(0.16, 0.18, 0.03, mat.darkMetal, 12);
  at(lampBase, 0, 0.02, 0);
  lamp.add(lampBase);
  const shadeMat = new THREE.MeshStandardMaterial({
    color: 0x7a6244,
    roughness: 0.92,
    emissive: 0x000000,
  });
  const shade = new THREE.Mesh(new THREE.ConeGeometry(0.24, 0.26, 12, 1, true), shadeMat);
  at(shade, 0, 1.6, 0);
  lamp.add(shade);
  const lampLight = new THREE.PointLight(0xffb271, 2.2, 6.5, 1.7);
  at(lampLight, 0, 1.5, 0);
  lamp.add(lampLight);

  // Wall clock above the TV.
  const clockGroup = new THREE.Group();
  at(clockGroup, 1.92, 2.02, -3.1);
  sala.add(clockGroup);
  const clockFace = cyl(0.14, 0.14, 0.03, mat.paper, 24);
  clockFace.rotation.x = Math.PI / 2;
  clockGroup.add(clockFace);
  const rim = new THREE.Mesh(new THREE.TorusGeometry(0.14, 0.012, 8, 24), mat.darkMetal);
  clockGroup.add(rim);
  // Hands pivot at the centre of the dial, not at their own middle.
  const clockMinute = new THREE.Group();
  at(clockMinute, 0, 0, 0.02);
  clockGroup.add(clockMinute);
  const minuteHand = box(0.008, 0.105, 0.006, mat.darkMetal);
  at(minuteHand, 0, 0.045, 0);
  clockMinute.add(minuteHand);
  const clockHour = new THREE.Group();
  at(clockHour, 0, 0, 0.026);
  clockGroup.add(clockHour);
  const hourHand = box(0.011, 0.07, 0.006, mat.darkMetal);
  at(hourHand, 0, 0.028, 0);
  clockHour.add(hourHand);

  const rug = box(2.2, 0.02, 1.7, mat.rug);
  at(rug, 0.7, 0.012, -0.9);
  sala.add(rug);

  // Dust: the only things that move when nothing else does.
  const dustCount = 320;
  const dustPositions = new Float32Array(dustCount * 3);
  for (let i = 0; i < dustCount; i += 1) {
    dustPositions[i * 3] = (Math.random() - 0.5) * 5.6;
    dustPositions[i * 3 + 1] = Math.random() * 2.5 + 0.15;
    dustPositions[i * 3 + 2] = (Math.random() - 0.5) * 5.4;
  }
  const dustGeo = new THREE.BufferGeometry();
  dustGeo.setAttribute("position", new THREE.BufferAttribute(dustPositions, 3));
  const dustMat = new THREE.PointsMaterial({
    color: 0xb8c8e6,
    size: 0.016,
    transparent: true,
    opacity: 0.5,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const dust = new THREE.Points(dustGeo, dustMat);
  sala.add(dust);

  // ———————————————————————————————————————————— corredor ————————————————————
  const corridor = new THREE.Group();
  scene.add(corridor);
  const corrFloor = box(2.2, 0.1, 6.2, mat.corridorFloor);
  at(corrFloor, 0, -0.05, 6.2);
  corridor.add(corrFloor);
  const corrCeil = box(2.2, 0.1, 6.2, mat.ceiling);
  at(corrCeil, 0, 2.58, 6.2);
  corridor.add(corrCeil);
  const corrWallL = box(0.12, 2.6, 6.2, mat.wall);
  at(corrWallL, -1.1, 1.3, 6.2);
  corridor.add(corrWallL);
  const corrWallR = box(0.12, 2.6, 6.2, mat.wallDark);
  at(corrWallR, 1.1, 1.3, 6.2);
  corridor.add(corrWallR);

  // Closed doors along the corridor, for depth.
  for (const z of [4.7, 7.6]) {
    const doorPanel = box(0.06, 2.0, 0.82, mat.darkWood);
    at(doorPanel, -1.03, 1.0, z);
    corridor.add(doorPanel);
  }
  const corrLampMat = new THREE.MeshStandardMaterial({
    color: 0x2b2b2b,
    emissive: 0xb9c6d6,
    emissiveIntensity: 0.45,
    roughness: 0.8,
  });
  const corrLamp = cyl(0.12, 0.16, 0.12, corrLampMat, 12);
  at(corrLamp, 0, 2.42, 6.3);
  corridor.add(corrLamp);
  const corrLight = new THREE.PointLight(0xa8bcd8, 2.0, 7, 1.7);
  at(corrLight, 0, 2.3, 6.3);
  corridor.add(corrLight);

  // The front door the story ends on.
  const door = new THREE.Group();
  at(door, 1.02, 0, 6.6);
  corridor.add(door);
  const doorPanel = new THREE.Group();
  door.add(doorPanel);
  const doorSlab = box(0.07, 2.06, 0.9, mat.darkWood);
  at(doorSlab, 0, 1.03, 0);
  doorPanel.add(doorSlab);
  for (const y of [0.62, 1.5]) {
    const inset = box(0.02, 0.62, 0.62, mat.wood);
    at(inset, -0.045, y, 0);
    doorPanel.add(inset);
  }
  const knob = new THREE.Mesh(new THREE.SphereGeometry(0.032, 10, 8), mat.metal);
  at(knob, -0.06, 1.02, 0.32);
  doorPanel.add(knob);
  const peephole = cyl(0.016, 0.016, 0.01, mat.metal, 10);
  peephole.rotation.z = Math.PI / 2;
  at(peephole, -0.045, 1.52, 0);
  doorPanel.add(peephole);
  const doorFrame = box(0.1, 2.2, 1.02, mat.wallDark);
  at(doorFrame, 1.13, 1.1, 6.6);
  corridor.add(doorFrame);

  // —————————————————————————————————————————————— cozinha ————————————————————
  const cozinha = new THREE.Group();
  scene.add(cozinha);
  const cozFloor = box(6.0, 0.1, 4.2, mat.corridorFloor);
  at(cozFloor, 0, -0.05, 11.3);
  cozinha.add(cozFloor);
  const cozCeil = box(6.0, 0.1, 4.2, mat.ceiling);
  at(cozCeil, 0, 2.68, 11.3);
  cozinha.add(cozCeil);
  const cozWallL = box(0.12, 2.7, 4.2, mat.wall);
  at(cozWallL, -3.0, 1.35, 11.3);
  cozinha.add(cozWallL);
  const cozWallR = box(0.12, 2.7, 4.2, mat.wallDark);
  at(cozWallR, 3.0, 1.35, 11.3);
  cozinha.add(cozWallR);

  // Far wall, carved around the window (x −1.0…1.0, y 1.35…2.3).
  const kWinY0 = 1.35;
  const kWinY1 = 2.3;
  const cozFarBelow = box(2.0, kWinY0, 0.14, mat.wall);
  at(cozFarBelow, 0, kWinY0 / 2, 13.4);
  cozinha.add(cozFarBelow);
  const cozFarAbove = box(2.0, 2.7 - kWinY1, 0.14, mat.wall);
  at(cozFarAbove, 0, (kWinY1 + 2.7) / 2, 13.4);
  cozinha.add(cozFarAbove);
  const cozFarL = box(2.0, 2.7, 0.14, mat.wall);
  at(cozFarL, -2.0, 1.35, 13.4);
  cozinha.add(cozFarL);
  const cozFarR = box(2.0, 2.7, 0.14, mat.wall);
  at(cozFarR, 2.0, 1.35, 13.4);
  cozinha.add(cozFarR);

  // Near wall with the corridor opening.
  const cozNearL = box(1.95, 2.7, 0.14, mat.wall);
  at(cozNearL, -1.675, 1.35, 9.2);
  cozinha.add(cozNearL);
  const cozNearR = box(1.95, 2.7, 0.14, mat.wall);
  at(cozNearR, 1.675, 1.35, 9.2);
  cozinha.add(cozNearR);
  const cozNearTop = box(1.4, 0.6, 0.14, mat.wall);
  at(cozNearTop, 0, 2.4, 9.2);
  cozinha.add(cozNearTop);

  const counter = box(3.6, 0.9, 0.68, mat.wood);
  at(counter, 0, 0.45, 13.0);
  cozinha.add(counter);
  const counterTop = box(3.7, 0.06, 0.74, mat.darkWood);
  at(counterTop, 0, 0.93, 12.98);
  cozinha.add(counterTop);

  const basin = box(0.66, 0.12, 0.42, mat.darkMetal);
  at(basin, -0.45, 0.9, 12.95);
  cozinha.add(basin);

  const faucet = new THREE.Group();
  at(faucet, -0.45, 0.96, 13.2);
  cozinha.add(faucet);
  const faucetStem = cyl(0.022, 0.028, 0.34, mat.metal, 10);
  at(faucetStem, 0, 0.17, 0);
  faucet.add(faucetStem);
  const faucetSpout = cyl(0.018, 0.02, 0.26, mat.metal, 10);
  at(faucetSpout, 0, 0.35, -0.13);
  faucetSpout.rotation.x = Math.PI / 2;
  faucet.add(faucetSpout);
  const faucetTip = cyl(0.02, 0.02, 0.05, mat.metal, 10);
  at(faucetTip, 0, 0.32, -0.26);
  faucet.add(faucetTip);
  const handle = new THREE.Group();
  at(handle, 0.09, 0.06, 0.02);
  faucet.add(handle);
  const handleArm = box(0.02, 0.02, 0.14, mat.metal);
  at(handleArm, 0, 0, -0.05);
  handle.add(handleArm);

  const water = cyl(0.009, 0.014, 0.34, mat.water, 8);
  at(water, -0.45, 1.1, 12.94);
  water.visible = false;
  cozinha.add(water);
  const splash = new THREE.Mesh(new THREE.RingGeometry(0.02, 0.05, 12), mat.water);
  at(splash, -0.45, 0.955, 12.94);
  splash.rotation.x = -Math.PI / 2;
  splash.visible = false;
  cozinha.add(splash);

  const cup = new THREE.Group();
  at(cup, -0.42, 0.93, 12.9);
  cozinha.add(cup);
  const cupBody = cyl(0.045, 0.038, 0.13, mat.glass, 12);
  at(cupBody, 0, 0.065, 0);
  cup.add(cupBody);
  const cupWater = cyl(0.039, 0.034, 0.1, mat.water, 12);
  at(cupWater, 0, 0.055, 0);
  cupWater.scale.y = 0.01;
  cup.add(cupWater);

  // The kitchen window, the night behind it and the birds.
  const kitchenWindow = new THREE.Group();
  at(kitchenWindow, 0, 0, 13.42);
  cozinha.add(kitchenWindow);
  const kFrame = box(2.1, 0.06, 0.1, mat.darkWood);
  at(kFrame, 0, kWinY0, 0);
  kitchenWindow.add(kFrame);
  const kFrameTop = box(2.1, 0.06, 0.1, mat.darkWood);
  at(kFrameTop, 0, kWinY1, 0);
  kitchenWindow.add(kFrameTop);
  const kMullion = box(0.05, kWinY1 - kWinY0, 0.09, mat.darkWood);
  at(kMullion, 0, (kWinY0 + kWinY1) / 2, 0);
  kitchenWindow.add(kMullion);
  const kGlass = new THREE.Mesh(new THREE.PlaneGeometry(2.0, kWinY1 - kWinY0), mat.glass);
  at(kGlass, 0, (kWinY0 + kWinY1) / 2, -0.02);
  kitchenWindow.add(kGlass);

  const sky = new THREE.Mesh(
    new THREE.PlaneGeometry(9, 5),
    new THREE.MeshBasicMaterial({ map: skyTexture(), fog: false }),
  );
  at(sky, 0, 2.4, 16.5);
  cozinha.add(sky);
  const moonDisc = new THREE.Mesh(
    new THREE.CircleGeometry(0.34, 24),
    new THREE.MeshBasicMaterial({ color: 0xdfe9ff, fog: false }),
  );
  at(moonDisc, 1.5, 2.6, 16.2);
  cozinha.add(moonDisc);

  const birdGroup = new THREE.Group();
  at(birdGroup, 0, kWinY0 + 0.1, 13.62);
  cozinha.add(birdGroup);
  const birds: THREE.Group[] = [];
  for (let i = 0; i < 3; i += 1) {
    const bird = new THREE.Group();
    const body = new THREE.Mesh(new THREE.SphereGeometry(0.045, 8, 6), mat.bird);
    body.scale.set(1, 0.9, 1.5);
    bird.add(body);
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.03, 8, 6), mat.bird);
    at(head, 0, 0.045, 0.06);
    bird.add(head);
    const beak = new THREE.Mesh(new THREE.ConeGeometry(0.012, 0.04, 6), mat.bird);
    at(beak, 0, 0.042, 0.11);
    beak.rotation.x = Math.PI / 2;
    bird.add(beak);
    const tail = box(0.03, 0.012, 0.08, mat.bird);
    at(tail, 0, 0.01, -0.1);
    bird.add(tail);
    for (const side of [-1, 1]) {
      const leg = box(0.008, 0.05, 0.008, mat.bird);
      at(leg, side * 0.018, -0.045, 0);
      bird.add(leg);
    }
    at(bird, -0.55 + i * 0.5, 0, 0);
    birdGroup.add(bird);
    birds.push(bird);
  }

  // A weak reflected glow over the sink, so hands and tap stay readable in the
  // dark without pretending the kitchen has a working lamp.
  const sinkLight = new THREE.PointLight(0xcfe0f2, 0, 3.2, 1.8);
  at(sinkLight, -0.45, 1.5, 12.7);
  cozinha.add(sinkLight);

  // A thin scrap of moonlight on the floor, so the window reads even in black.
  const moonPatch = new THREE.Mesh(
    new THREE.PlaneGeometry(2.2, 1.6),
    new THREE.MeshBasicMaterial({ color: 0x7d9bd0, transparent: true, opacity: 0.075, depthWrite: false }),
  );
  at(moonPatch, -1.9, 0.02, 10.6);
  moonPatch.rotation.x = -Math.PI / 2;
  cozinha.add(moonPatch);

  // ————————————————————————————————————————————— luz ————————————————————
  const hemi = new THREE.HemisphereLight(0x2a3a52, 0x04050a, 0.55);
  scene.add(hemi);

  /* The moon sits outside the kitchen window, so the walls actually do their
     job: the beam only enters through the opening, and every other room falls
     back to its own practical lights. The shadow camera is wide enough to hold
     the whole apartment — anything outside it would light up unshadowed. */
  const moon = new THREE.DirectionalLight(0x9db6ee, 2.1);
  at(moon, 1.1, 4.6, 18.2);
  moon.target.position.set(-0.4, 1.05, 11.6);
  moon.castShadow = true;
  moon.shadow.mapSize.set(2048, 2048);
  moon.shadow.camera.near = 0.5;
  moon.shadow.camera.far = 34;
  moon.shadow.camera.left = -11;
  moon.shadow.camera.right = 11;
  moon.shadow.camera.top = 11;
  moon.shadow.camera.bottom = -11;
  moon.shadow.bias = -0.0012;
  moon.shadow.normalBias = 0.02;
  scene.add(moon);
  scene.add(moon.target);

  const windowFill = new THREE.DirectionalLight(0x7f9fd8, 0.85);
  at(windowFill, -5, 2.2, -1.2);
  windowFill.target.position.set(0, 1, -0.6);
  scene.add(windowFill);
  scene.add(windowFill.target);

  const character = buildCharacter(mat.clothDark, mat.skin, mat.blind);
  character.root.visible = false;
  scene.add(character.root);

  const hud: { steps: number; hint: string } = { steps: 0, hint: "" };

  const world = {
    scene,
    character,
    avatar: character,
    mat,
    tv: { group: tvGroup, screen, screenMat, light: tvLight, staticMap },
    radio: { group: radio, dialMat, needle, light: radioLight },
    curtains: { left: curtainL, right: curtainR, glass },
    lamp: { group: lamp, light: lampLight, shadeMat },
    clock: { minute: clockMinute, hour: clockHour },
    door: { group: door, panel: doorPanel },
    corridor: { light: corrLight, lampMat: corrLampMat },
    kitchen: {
      water,
      splash,
      cupWater,
      handle,
      birds,
      birdGroup,
      counter,
      light: sinkLight,
      sky,
      moonDisc,
      moonPatch,
    },
    dust,
    lights: { hemi, moon, windowFill },
    hud,
    reset() {
      character.root.visible = false;
      character.blindfold.visible = true;
      applyPose(character, pose({ x: 0, y: 0, z: 0, yaw: 0 }));
      tvLight.intensity = 0;
      screenMat.emissiveIntensity = 0;
      radioLight.intensity = 0.7;
      dialMat.emissiveIntensity = 0.9;
      needle.position.x = 0.12;
      lampLight.intensity = 2.2;
      shadeMat.emissive.setHex(0x000000);
      curtainL.position.z = winZ0 - 0.55;
      curtainR.position.z = winZ1 + 0.55;
      glass.visible = true;
      doorPanel.rotation.set(0, 0, 0);
      door.position.x = 1.02;
      water.visible = false;
      splash.visible = false;
      cupWater.scale.y = 0.01;
      handle.rotation.z = 0;
      birdGroup.visible = true;
      birdGroup.position.set(0, kWinY0 + 0.1, 13.62);
      for (const b of birds) {
        b.visible = true;
        b.position.set(0, 0, 0);
        b.rotation.set(0, 0, 0);
      }
      character.tails.rotation.set(0, 0, 0);
      dustMat.opacity = 0.45;
      corrLight.intensity = 2.0;
      sinkLight.intensity = 0;
      corrLampMat.emissiveIntensity = 0.45;
      hud.steps = 0;
      hud.hint = "";
    },
  };

  world.reset();
  return world;
}

export type World = ReturnType<typeof buildWorld>;
