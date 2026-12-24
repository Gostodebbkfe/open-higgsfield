import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* The dev sandbox serves the app through a proxied preview host
     (https://<port>-<id>.e2b.app). Next 16 blocks cross-origin dev resources by
     default, which would leave the page unhydrated — no Three.js, no player —
     so the preview origins are allowed explicitly. */
  allowedDevOrigins: ["*.e2b.app", "*.e2b.dev"],
};

export default nextConfig;
