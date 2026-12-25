import type { NextConfig } from "next";

// Vercel (the hosted web client) reaches the laboratory API through the same-origin /api/v1 path
// that vercel.json forwards. Vercel sets VERCEL=1 during its builds; Docker and packaged builds are
// unaffected and keep NEXT_PUBLIC_SIRALOOM_API_BASE (or the same-origin default).
const hostedOverride = process.env.VERCEL === "1" ? { NEXT_PUBLIC_SIRALOOM_API_BASE_OVERRIDE: "/api/v1" } : undefined;

// Installed in a laboratory: the browser loads programs, pictures and styles only from this server, and no other site can
// show SIRALOOM inside its own page. https: under connect-src is for the hospital's sign-in service (OpenID Connect).
const contentSecurityPolicy = [
  "default-src 'self'", "script-src 'self' 'unsafe-inline'", "style-src 'self' 'unsafe-inline'", "img-src 'self' data: blob:", "font-src 'self' data:",
  "connect-src 'self' https:", "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'",
].join("; ");
const laboratory = process.env.NEXT_PUBLIC_SIRALOOM_DEPLOYMENT_MODE === "lab" && process.env.NODE_ENV === "production";

const nextConfig: NextConfig = {
  ...(laboratory ? { headers: async () => [{ source: "/:path*", headers: [{ key: "Content-Security-Policy", value: contentSecurityPolicy }] }] } : {}),
  output: "standalone", ...(hostedOverride ? { env: hostedOverride } : {}),
};
export default nextConfig;
