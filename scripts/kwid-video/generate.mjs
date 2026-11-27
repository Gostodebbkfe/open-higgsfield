#!/usr/bin/env node
/**
 * Gera o vídeo do Kwid através da plataforma de geração configurada no
 * repositório (o mesmo `toPlatform()` usado pelo estúdio), sem colar a chave no
 * chat e sem gravar semente no Git.
 *
 * Uso (no seu ambiente, nunca commite a chave):
 *   HF_API_BASE_URL=https://sua-api \
 *   HF_PLATFORM_KEY=id:secret \
 *   pnpm video:kwid:generate
 *
 * Variáveis:
 *   HF_API_BASE_URL  origem da API de geração (server-side, obrigatória)
 *   HF_PLATFORM_KEY  "id:secret" (obrigatória; nunca impressa)
 *
 * Opções:
 *   --model <id>     padrão: seedance-2
 *   --aspect <ratio> padrão: 9:16
 *   --duration <s>   padrão: 10
 *   --resolution     padrão: 1080p (seedance-2); use 720p para seedance-2.5
 *   --out <arquivo>  padrão: public/kwid/kwid-higgsfield.mp4
 *   --ref <url>      substitui as duas placas de referência do repo (repita)
 *   --audio <url>    substitui o WAV mestre do repo
 *   --prompt <arq>   padrão: scripts/kwid-video/prompt.txt
 *
 * O resultado cai em --out (não publicado automaticamente). O MP4 validado
 * localmente continua em public/kwid/kwid-10s.mp4.
 */
import { randomUUID } from "node:crypto";
import { createHash } from "node:crypto";
import { createWriteStream } from "node:fs";
import { readFile } from "node:fs/promises";
import { basename, dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(here, "..", "..");
const RAW =
  "https://github.com/Gostodebbkfe/open-higgsfield/raw/refs/heads/arena/cfa9aa45-open-higgsfield";

const args = process.argv.slice(2);
const opt = (name, fallback) => {
  for (let i = 1; i < args.length; i += 1) {
    if (args[i - 1] !== `--${name}`) continue;
    return args[i];
  }
  return fallback;
};
const repeat = (name) => {
  const values = [];
  for (let i = 1; i < args.length; i += 1) {
    if (args[i - 1] === `--${name}`) values.push(args[i]);
  }
  return values;
};

const model = opt("model", "seedance-2");
const aspectRatio = opt("aspect", "9:16");
const duration = Number(opt("duration", "10"));
const resolution = opt("resolution", "1080p");
const out = opt("out", resolve(ROOT, "public", "kwid", "kwid-higgsfield.mp4"));
const promptFile = opt("prompt", resolve(here, "prompt.txt"));
const refs = repeat("ref").length
  ? repeat("ref")
  : [
      `${RAW}/content/kwid/referencias/look-externo.jpg`,
      `${RAW}/content/kwid/referencias/look-corte.jpg`,
    ];
const audio = opt("audio", `${RAW}/content/kwid/audio/Kwid_10s_mestre.wav`);

const baseUrl = (process.env.HF_API_BASE_URL ?? "").trim().replace(/\/$/, "");
const apiKey = (process.env.HF_PLATFORM_KEY ?? "").trim();
if (!baseUrl) {
  console.error("Erro: defina HF_API_BASE_URL (origem da API de geração).");
  process.exit(2);
}
if (!apiKey || !apiKey.includes(":")) {
  console.error("Erro: defina HF_PLATFORM_KEY como \"id:secret\". Nunca cole a chave no chat.");
  process.exit(2);
}

const auth = `Key ${apiKey}`;
const requestId = randomUUID().slice(0, 8);
const log = (...rest) => console.error(`[kwid-gen ${requestId}]`, ...rest);

const prompt = (await readFile(promptFile, "utf8")).trim();
if (!prompt) throw new Error(`Prompt vazio em ${promptFile}`);

const body = {
  prompt,
  resolution,
  generate_audio: false, // a narração vem de audio_urls; nunca gerar voz sintética
  duration,
  aspect_ratio: aspectRatio,
  image_urls: refs,
  audio_urls: [audio],
};
const path = `bytedance/${model}/reference-to-video`;

log(`modelo=${model} resolução=${resolution} aspecto=${aspectRatio} duração=${duration}s`);
log(`referências=${refs.length} áudio=${basename(audio)} saída=${out}`);

const res = await fetch(`${baseUrl}/${path}`, {
  method: "POST",
  headers: { Authorization: auth, "Content-Type": "application/json" },
  body: JSON.stringify(body),
});
const payload = await res.json().catch(() => null);
if (!res.ok) {
  log(`falha no submit HTTP ${res.status}: ${JSON.stringify(payload)}`);
  process.exit(3);
}
const rid = payload?.request_id;
if (typeof rid !== "string" || !rid) {
  log("resposta sem request_id:", JSON.stringify(payload));
  process.exit(3);
}
log(`submetido. request_id=${rid}`);

const deadline = Date.now() + 10 * 60 * 1000;
let status = payload?.status ?? "queued";
while (Date.now() < deadline) {
  await new Promise((r) => setTimeout(r, 4000));
  const st = await fetch(`${baseUrl}/requests/${encodeURIComponent(rid)}/status`, {
    headers: { Authorization: auth },
  });
  const sp = await st.json().catch(() => null);
  if (!st.ok) {
    log(`poll HTTP ${st.status}: ${JSON.stringify(sp)}`);
    continue;
  }
  status = sp?.status ?? "unknown";
  log(`status=${status}`);
  if (status === "completed" || status === "succeeded" || sp?.video?.url) break;
  if (status === "failed" || status === "canceled" || status === "nsfw") {
    log(`run terminou como ${status}: ${JSON.stringify(sp)}`);
    process.exit(4);
  }
}
if (Date.now() >= deadline) {
  log("timeout de 10 minutos esperando o run");
  process.exit(5);
}

const statusRes = await fetch(`${baseUrl}/requests/${encodeURIComponent(rid)}/status`, {
  headers: { Authorization: auth },
});
const finalPayload = await statusRes.json();
const videoUrl = finalPayload?.video?.url;
if (typeof videoUrl !== "string" || !videoUrl) {
  log("run concluído sem video.url:", JSON.stringify(finalPayload));
  process.exit(4);
}
log("baixando resultado…");
const dl = await fetch(videoUrl);
if (!dl.ok) {
  log(`download HTTP ${dl.status}`);
  process.exit(6);
}
const buffer = Buffer.from(await dl.arrayBuffer());
const sha = createHash("sha256").update(buffer).digest("hex");
const stream = createWriteStream(out);
await new Promise((resolvePromise, reject) => {
  stream.write(buffer);
  stream.end();
  stream.on("finish", resolvePromise);
  stream.on("error", reject);
});
log(`ok — ${buffer.length} bytes, sha256 ${sha.slice(0, 16)}…, salvo em ${out}`);
