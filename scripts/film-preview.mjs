/* Dev-only preview shim for the short.

   The sandbox exposes each listening port at its own origin, rooted at "/".
   Next dev serves the studio at "/" and the film at "/vendado", so this tiny
   proxy gives the film its own preview port: "/" redirects to "/vendado" and
   everything else (chunks, narration, HMR socket) is forwarded to the dev
   server untouched.

   Usage: pnpm dev (port 3000) then `node scripts/film-preview.mjs`.
   Not part of the build and never used in production. */

import http from "node:http";

const TARGET_HOST = process.env.FILM_TARGET_HOST ?? "127.0.0.1";
const TARGET_PORT = Number(process.env.FILM_TARGET_PORT ?? 3000);
const PORT = Number(process.env.FILM_PREVIEW_PORT ?? 4000);

const server = http.createServer((request, response) => {
  const url = request.url ?? "/";

  if (url === "/" || url === "") {
    response.writeHead(302, { Location: "/vendado", "cache-control": "no-store" });
    response.end();
    return;
  }

  const upstream = http.request(
    {
      host: TARGET_HOST,
      port: TARGET_PORT,
      method: request.method,
      path: url,
      headers: { ...request.headers, host: request.headers.host ?? `${TARGET_HOST}:${TARGET_PORT}` },
    },
    (upstreamResponse) => {
      /* Nothing in this shim may be cached: the whole point of the preview is
         that a reload shows the frame you just edited. */
      const headers = { ...upstreamResponse.headers, "cache-control": "no-store, must-revalidate" };
      delete headers.etag;
      delete headers["last-modified"];
      response.writeHead(upstreamResponse.statusCode ?? 502, headers);
      upstreamResponse.pipe(response);
    },
  );

  upstream.on("error", (error) => {
    response.writeHead(502, { "content-type": "text/plain; charset=utf-8" });
    response.end(`preview proxy: ${error.message}`);
  });

  request.pipe(upstream);
});

// Dev HMR socket: forward the upgrade handshake so the page stays live.
server.on("upgrade", (request, socket, head) => {
  const upstream = http.request({
    host: TARGET_HOST,
    port: TARGET_PORT,
    method: request.method,
    path: request.url ?? "/",
    headers: { ...request.headers, host: request.headers.host ?? `${TARGET_HOST}:${TARGET_PORT}` },
  });

  upstream.on("upgrade", (upstreamResponse, upstreamSocket, upstreamHead) => {
    socket.write(
      `HTTP/1.1 101 Switching Protocols\r\n${Object.entries(upstreamResponse.headers)
        .map(([key, value]) => `${key}: ${value}`)
        .join("\r\n")}\r\n\r\n`,
    );
    if (upstreamHead.length) socket.write(upstreamHead);
    socket.pipe(upstreamSocket).pipe(socket);
  });

  upstream.on("error", () => socket.destroy());
  if (head.length) upstream.write(head);
  upstream.end();
});

server.listen(PORT, "0.0.0.0", () => {
  console.log(`film preview on http://0.0.0.0:${PORT} → http://${TARGET_HOST}:${TARGET_PORT}/vendado`);
});
