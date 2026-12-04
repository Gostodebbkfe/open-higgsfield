import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Permite que o dev server aceite o domínio de preview do Arena/E2B
  // (HMR e assets internos), sem bloquear por origem cruzada.
  allowedDevOrigins: ["*.e2b.app", "*.arena.ai", "localhost", "127.0.0.1"],
};

export default nextConfig;
