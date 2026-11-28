import { createReadStream, existsSync, statSync } from "node:fs";
import { join } from "node:path";
import { Readable } from "node:stream";

import type { NextRequest } from "next/server";

/* Direct download for the 90-second Short. Same contract as /wifi/download:
   stream from disk, honour byte ranges, force a save dialog. */

const ASSET_PATH = "/shorts/wifi-90s-shorts.mp4";
const FILE_NAME = "wifi-90s-shorts.mp4";
const FILE = join(process.cwd(), "public", "shorts", FILE_NAME);

export const runtime = "nodejs";

function headers(size: number, start: number, end: number, ranged: boolean) {
  const next = new Headers({
    "Content-Type": "video/mp4",
    "Content-Disposition": `attachment; filename="${FILE_NAME}"`,
    "Accept-Ranges": "bytes",
    "Cache-Control": "public, max-age=3600",
    "X-Content-Type-Options": "nosniff",
    "Content-Length": String(end - start + 1),
  });
  if (ranged) next.set("Content-Range", `bytes ${start}-${end}/${size}`);
  return next;
}

async function respond(request: NextRequest, head: boolean) {
  if (!existsSync(FILE)) return fromOrigin(request, head);

  const size = statSync(FILE).size;
  let start = 0;
  let end = size - 1;
  let ranged = false;
  const range = request.headers.get("range");

  if (range && !range.includes(",")) {
    const match = /^bytes=(\d*)-(\d*)$/.exec(range.trim());
    if (match) {
      const first = match[1] ? Number(match[1]) : null;
      const last = match[2] ? Number(match[2]) : null;
      if (first === null && last !== null) start = Math.max(0, size - last);
      else if (first !== null) {
        start = first;
        if (last !== null) end = Math.min(last, size - 1);
      }
      ranged = start < size && start <= end;
      if (start >= size || start > end) {
        return new Response(null, {
          status: 416,
          headers: { "Content-Range": `bytes */${size}`, "Accept-Ranges": "bytes" },
        });
      }
    }
  }

  const status = ranged ? 206 : 200;
  const body = head
    ? null
    : (Readable.toWeb(createReadStream(FILE, { start, end })) as unknown as ReadableStream);
  return new Response(body, { status, headers: headers(size, start, end, ranged) });
}

async function fromOrigin(request: NextRequest, head: boolean) {
  const asset = new URL(ASSET_PATH, request.nextUrl.origin);
  const range = request.headers.get("range");
  const upstream = await fetch(asset, {
    method: head ? "HEAD" : "GET",
    headers: range ? { Range: range } : undefined,
    cache: "no-store",
  });
  if (!upstream.ok && upstream.status !== 206) {
    return new Response("Vídeo indisponível", { status: 502 });
  }
  const next = new Headers(upstream.headers);
  next.set("Content-Disposition", `attachment; filename="${FILE_NAME}"`);
  next.set("Content-Type", "video/mp4");
  return new Response(head ? null : upstream.body, { status: upstream.status, headers: next });
}

export async function GET(request: NextRequest) {
  return respond(request, false);
}

export async function HEAD(request: NextRequest) {
  return respond(request, true);
}
