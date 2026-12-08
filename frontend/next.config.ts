import type { NextConfig } from "next";

// Vercel (the hosted web client) reaches the laboratory API through the same-origin /api/v1 path
// that vercel.json forwards. Vercel sets VERCEL=1 during its builds; Docker and packaged builds are
// unaffected and keep NEXT_PUBLIC_SIRALOOM_API_BASE (or the same-origin default).
const hostedOverride = process.env.VERCEL === "1" ? { NEXT_PUBLIC_SIRALOOM_API_BASE_OVERRIDE: "/api/v1" } : undefined;

const nextConfig: NextConfig = { output: "standalone", ...(hostedOverride ? { env: hostedOverride } : {}) };
export default nextConfig;
