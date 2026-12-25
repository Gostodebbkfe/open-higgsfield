# OpenHiggsfield AI — Open-Source Alternative to Higgsfield AI

> **The free, open-source alternative to Higgsfield AI.** Generate images and
> videos with 38 models from one prompt bar — no closed ecosystem, no studio
> subscription.

## 🌐 Try it Online — No Install Required

**Hosted version:** [openhiggsfield.ai](https://openhiggsfield.ai)

Image and Video in one studio, in the browser — no Node.js, no setup. Add your
platform key (`id:secret`) to start generating. The studio itself is free.

---

**Why OpenHiggsfield AI instead of Higgsfield AI?**

- **Free & open-source** — no studio subscription, no vendor lock-in
- **Self-hosted** — clone it, run it, change it
- **Your key** — generate with your own platform key
- **38 models** — 8 image, 30 video, one catalog, one composer

---

Next.js 16 App Router on Vercel · React 19 · plain CSS · Zustand · pnpm

---

## Features

### Generate

- **One composer for Image and Video.** A single prompt bar drives both; the
  model you pick decides image or video. `⌘/Ctrl + Enter` submits.
- **38 models in the catalog** — 8 image, 30 video: Soul 2, Soul Cinema, Seedance
  2.5 (Edit / Extend), Seedance 2.0 (Fast / Mini), Kling 3 (Turbo / Std / Pro / 4K / Motion), Wan, Flux,
  Ideogram, Recraft, LTX, MiniMax, PixVerse, Grok, Qwen and more. Searchable
  picker.
- **Per-model settings.** Aspect ratio, resolution, duration, output format,
  audio, batch size, prompt enhancement — each model declares its own allow-list
  and the studio renders exactly that. No parallel hardcoded list.
- **Media inputs by role.** Start frame, end frame, references, video and audio,
  each with the per-role cap the model declares. Files upload to Vercel Blob and
  become public URLs the generate request can carry.
- **Asset picker.** Attach from your uploads library or from any finished run in
  history — two tabs over one library, filtered to the role's kind.
- **Batch.** Up to 4 results per press. Models with a native count setting use it;
  the rest are submitted once per result, each clearing its own tile.
- **Live run lifecycle.** Skeletons open in the grid on submit, the request is
  polled every 4s until a terminal status (10-minute deadline), and each finished
  result blooms into place on its own clock.

### Gallery

- **Four scopes** — Image, Video, Assets (every finished run) and Favorites —
  as an arrow-key-navigable tab rail.
- **Masonry grid** of real runs at their true aspect ratio, newest first, with a
  gradient placeholder while media loads.
- **Per-tile actions**: reuse, favorite, delete, select.
- **Reuse restores model, settings and prompt**, so the same run can be
  re-rendered, not just re-typed.
- **Viewer.** Full-size media with prompt (copy in one click), model, resolved
  settings, timestamp, download, favorite and Recreate.
- **Selection mode.** Click a tile's checkbox to enter; shift-click extends a
  range. Bulk download (sequential, with progress and a report of any files the
  CDN refused), bulk favorite/unfavorite, bulk delete. `Esc` exits.
- **Undo.** Deletion is reversible for 6 seconds via a bar with a draining
  hairline, in the strip the composer already reserves.
- **Empty states** that hand you a starter prompt instead of a blank grid.

### State and errors

- **History persists** in IndexedDB in this browser (60 records). Favorites are
  a deliberate keep and never age out of the cap. Result URLs belong to the
  generation platform, so old history can outlive its CDN lifetime and show gaps.
- **Failed, NSFW and canceled runs** are recorded as failed tiles carrying the
  reason and a retry that restores the prompt and model.
- **Your own platform key.** Entered in a modal, stored by a server action in an
  httpOnly cookie. A missing key opens the modal — it never fails silently. The
  topbar lamp states whether a key is held and whether a run is in flight.

---

## 🎬 Mundo Vendado — a 3D short, in the repo

`/vendado` plays **Mundo Vendado, Ep. 1** — an 85-second vertical short (9:16)
built entirely from Three.js primitives: a small apartment, a blindfolded
protagonist, nine shots and a camera that is directed, not recorded.

- **No video files.** The set, the character and the light are rebuilt every
  frame from `src/vendado/film/world.ts`; each shot in `timeline.ts` is a pure
  function of its own local time, so scrubbing to any point renders the same
  frame.
- **Narration in pt-BR**, one take per shot (`public/vendado/voice/`), aligned to
  the timeline by the player.
- **Sound design is synthesized** in WebAudio: room tone, CRT hiss, radio static,
  birds, running water and the knocks on the door follow the same state that
  drives the picture.
- **Low poly on purpose.** Every curved surface in the film spends its budget on
  a handful of facets (`LOW_POLY` in `world.ts`) and every material is
  `flatShading`, so the light sits on one plane at a time: the hoodie breaks into
  triangles, the skull into angled planes, the cage bars into four sides. Bloom
  is dialled back and the ambient lowered so the facets keep their edges.
  Before/after: `docs/low-poly-personagem.png`, `docs/low-poly-cenas.png`.
- **A jointed actor.** The character is built from primitives but rigged like a
  body: hips → spine → chest → neck → head, shoulders/elbows/wrists with fingers,
  hips/knees/ankles with laced shoes. Every material carries its own weave bump
  map, so the hoodie, the jeans and the blindfold read as cloth and not as paint.
  The torso is a single lathed profile (waist, chest, shoulders), the pelvis is
  an ellipsoid, the jaw and the chin are spheres — nothing on the body is a box
  silhouette any more, and every surface is smooth-shaded.
- **Light that reads the body.** Besides the moon and the practicals, the film
  carries a key that rides just off the lens and a warm bounce parked between
  the lens and the actor, so the face, the folds of the hoodie and the knuckles
  are modelled wherever the shot puts him — while the walls stay in the dark.
  Under his feet a soft contact shadow keeps him planted in the black shots.
  The before/after images in `docs/` come from a headless study shader that
  reproduces the same scene graph and lights, not from the browser.
- **The birds are pets.** Two canaries live in a brass cage by the kitchen
  window — perched, hopping, singing — and the beat only lands because they stop.
- **The warning is on the tube.** During the emergency bulletin the CRT shows a
  canvas-painted card ("CUBRA OS OLHOS") mapped into the scene, so it takes the
  camera's perspective, the scanlines and the bloom; the room is lit by it.
- **Two renderers.** WebGL is the full version (bloom, shadows). If the browser
  or the sandbox refuses to hand out a GPU context, the film falls back to a
  Canvas 2D renderer that projects the same set and the same camera. It used to
  paint the bounding box of every mesh; it now projects the mesh's own vertices
  into a convex hull and fills it with a gradient aimed by the surface normal,
  so spheres read as spheres and the actor keeps his body. A film-style lift
  opens the shadows the way ACES does in WebGL. The transport shows which
  renderer is running (`?2d` forces the fallback).
- **Chapter rail, karaoke subtitles, keyboard transport** and a **"gravar vídeo"**
  button that records the canvas plus the mix to `.webm` via `MediaRecorder`.

```bash
pnpm dev            # then open http://localhost:3000/vendado
pnpm preview:film   # same film, rooted at "/" on :4000 (for embedded previews)
pnpm film:check     # headless pass over every frame: NaN, framing, duration, voices
```

The film is deliberately isolated: Three.js lives in `src/vendado/film/`, the
route owns `src/vendado/vendado.css`, and nothing in the studio at `/` changes
except the "Curta 3D" link in the topbar.

---

## Architecture

Each generate is one object: `{ model, prompt, media, settings }`.

- **The UI builds that object** and hands it to a server action. The action
  resolves it against the catalog and maps it to the generation API's own
  fields (`image_urls`, `aspect_ratio`, …).
- **Server actions are the only caller.** The browser never talks to the
  generation API. Submit is `POST /{model}`; status is
  `GET /requests/{id}/status`. Auth is `Authorization: Key <api_key>`.
- **The catalog is the source of truth** (`src/generation/catalog/`). A new entry
  appears in the picker, brings its own settings rail and media roles, and needs
  no studio changes.
- **Five small Zustand stores** — shared image/video prompt, shared image/video
  media, `settings[modelId]`, and a tiny `active` store. No store per model.
- **Uploads** go client-direct to Vercel Blob through `/api/blob`, which issues
  scoped tokens. `blob:` URLs are preview-only.

---

## Getting started

```bash
pnpm install
pnpm dev            # http://localhost:3000
```

Open the studio, press **Add key**, and paste your platform key as `id:secret`.

### Environment

```bash
HF_API_BASE_URL=                      # generation API origin, server only
OPEN_HIGGSFIELD_READ_WRITE_TOKEN=     # Vercel Blob read-write token
```

### Commands

| Command | What it does |
| --- | --- |
| `pnpm dev` | Dev server on port 3000 |
| `pnpm build` | Production build |
| `pnpm start` | Serve the production build |
| `pnpm brand` | Rebuild the icons and OG card in `public/` |

---

## Layout

```
src/
  app/          /  is the full-viewport studio and the only page
                /api/blob issues upload tokens
                base.css owns the document canvas
  generation/   generate requests, server actions, API mapping, catalog, stores
  openhiggsfield/
                the studio surface: composer, gallery, viewer, model picker,
                settings, asset picker, selection bar — and openhiggsfield.css
```

---

## Design principles

Dark studio ground, a single lime accent `#d1fe17`, Inter throughout. The chrome
stays neutral so the generated work is the only color on the surface.

1. **The tool disappears into the task** — expression never obscures state or
   affordance.
2. **Accent is state, not decoration** — selection, primary action, liveness only.
3. **Data is data** — settings, counts and durations read in tabular numerals.
   One typeface throughout; no monospace anywhere.
4. **Motion conveys state** — the generation lifecycle, the arrival of a run.
   Nothing loops decoratively.
5. **Every control ships all its states** — hover, focus, active, disabled,
   loading, error, empty.
6. **The catalog is the source of truth** — the studio renders what the model
   declares, never a parallel hardcoded list.

Built for people who work in long sessions, iterating on prompts, inputs and
settings.
