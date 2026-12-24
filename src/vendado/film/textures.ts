/* Procedural textures for the Vendado short.
   Everything is generated from typed arrays or a canvas at runtime, so the film
   ships without a single binary asset besides the narration audio. */

import * as THREE from "three";

function dataTexture(
  width: number,
  height: number,
  data: Uint8Array,
  {
    repeat = 1,
    filter = THREE.LinearFilter,
  }: { repeat?: number; filter?: THREE.MagnificationTextureFilter } = {},
) {
  const texture = new THREE.DataTexture(data, width, height, THREE.RGBAFormat);
  texture.magFilter = filter;
  texture.minFilter = filter === THREE.NearestFilter ? THREE.NearestFilter : THREE.LinearFilter;
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.repeat.set(repeat, repeat);
  texture.generateMipmaps = false;
  texture.needsUpdate = true;
  return texture;
}

/** Soft grain for walls, cloth and skin — breaks the flat-shaded surfaces. */
export function grainTexture(size = 128, amount = 26, base = 128): THREE.DataTexture {
  const data = new Uint8Array(size * size * 4);
  let seed = 0x9e3779b9;
  const rand = () => {
    seed ^= seed << 13;
    seed ^= seed >>> 17;
    seed ^= seed << 5;
    return ((seed >>> 0) % 10000) / 10000;
  };
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      const i = (y * size + x) * 4;
      const value = Math.max(0, Math.min(255, base + (rand() - 0.5) * amount * 2));
      data[i] = value;
      data[i + 1] = value;
      data[i + 2] = value;
      data[i + 3] = 255;
    }
  }
  return dataTexture(size, size, data);
}

/** A CRT / broadcast static field. `update` re-rolls the noise in place. */
export function staticTexture(width = 128, height = 96) {
  const data = new Uint8Array(width * height * 4);
  const texture = dataTexture(width, height, data, { filter: THREE.NearestFilter });
  let seed = 0x1f2e3d4c;
  const rand = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 0xffffffff;
  };

  const update = (time: number, intensity = 1) => {
    const roll = Math.floor((time * 24) % height);
    const band = (time * 0.7) % 1;
    for (let y = 0; y < height; y += 1) {
      const scan = y % 3 === 0 ? 0.55 : 1;
      const rollLine = (y + roll) % height;
      const bandHit = Math.abs(rollLine / height - band) < 0.04 ? 1.7 : 1;
      for (let x = 0; x < width; x += 1) {
        const i = (y * width + x) * 4;
        const n = rand();
        // Sparse bright speckles on top of a dark, cool carrier.
        const value = (n * n * 210 + 18) * scan * bandHit * intensity;
        data[i] = value * 0.72;
        data[i + 1] = value * 0.86;
        data[i + 2] = Math.min(255, value);
        data[i + 3] = 255;
      }
    }
    texture.needsUpdate = true;
  };

  update(0);
  return { texture, update };
}

/** Vertical gradient used for the sky behind the kitchen window. */
export function skyTexture(): THREE.DataTexture {
  const width = 8;
  const height = 128;
  const data = new Uint8Array(width * height * 4);
  for (let y = 0; y < height; y += 1) {
    const t = y / (height - 1);
    const r = 8 + 26 * t * t;
    const g = 14 + 40 * t * t;
    const b = 26 + 74 * t * t;
    for (let x = 0; x < width; x += 1) {
      const i = (y * width + x) * 4;
      data[i] = r;
      data[i + 1] = g;
      data[i + 2] = b;
      data[i + 3] = 255;
    }
  }
  const texture = new THREE.DataTexture(data, width, height, THREE.RGBAFormat);
  texture.magFilter = THREE.LinearFilter;
  texture.minFilter = THREE.LinearFilter;
  texture.wrapS = THREE.ClampToEdgeWrapping;
  texture.wrapT = THREE.ClampToEdgeWrapping;
  texture.needsUpdate = true;
  return texture;
}

/** Woven fabric / denim: fine cross-hatch, used as a bump map. */
export function weaveTexture(size = 128, strength = 34, spacing = 4): THREE.DataTexture {
  const data = new Uint8Array(size * size * 4);
  let seed = 0x51ed270b;
  const rand = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 0xffffffff;
  };
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      const i = (y * size + x) * 4;
      const warp = Math.sin((x / spacing) * Math.PI * 2) * 0.5 + 0.5;
      const weft = Math.sin((y / spacing) * Math.PI * 2) * 0.5 + 0.5;
      const value = 128 + (warp + weft - 1) * strength + (rand() - 0.5) * 16;
      data[i] = value;
      data[i + 1] = value;
      data[i + 2] = value;
      data[i + 3] = 255;
    }
  }
  return dataTexture(size, size, data);
}

/** Vertical falloff for the window light shafts (opaque top → clear bottom). */
export function shaftTexture(steps = 64): THREE.DataTexture {
  const data = new Uint8Array(4 * steps * 4);
  for (let y = 0; y < steps; y += 1) {
    const t = y / (steps - 1);
    const alpha = Math.pow(1 - t, 1.6);
    for (let x = 0; x < 4; x += 1) {
      const i = (y * 4 + x) * 4;
      data[i] = 210;
      data[i + 1] = 228;
      data[i + 2] = 255;
      data[i + 3] = Math.round(alpha * 255);
    }
  }
  const texture = new THREE.DataTexture(data, 4, steps, THREE.RGBAFormat);
  texture.magFilter = THREE.LinearFilter;
  texture.minFilter = THREE.LinearFilter;
  texture.wrapS = THREE.ClampToEdgeWrapping;
  texture.wrapT = THREE.ClampToEdgeWrapping;
  texture.needsUpdate = true;
  return texture;
}

/** Radial falloff sprite for dust, lamp glow and window shaft. */
export function glowTexture(size = 64): THREE.CanvasTexture | null {
  if (typeof document === "undefined") return null;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  const gradient = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  gradient.addColorStop(0, "rgba(255,255,255,1)");
  gradient.addColorStop(0.35, "rgba(255,255,255,0.42)");
  gradient.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, size, size);
  const texture = new THREE.CanvasTexture(canvas);
  texture.needsUpdate = true;
  return texture;
}
