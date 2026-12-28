import type { NextConfig } from "next";

// The public website (Vercel) has no SIRALOOM server behind it: laboratories work on their own. To put a demonstration server
// behind it, set SIRALOOM_HOSTED_API (https://…) in the settings of the website; its /api/v1 is then forwarded there.
// Never write an address here: after a rented server is gone, its address belongs to somebody else.
const hostedApi = process.env.VERCEL === "1" ? (process.env.SIRALOOM_HOSTED_API ?? "").replace(/\/+$/, "") : "";
const hostedOverride = process.env.VERCEL !== "1" ? undefined
  : hostedApi ? { NEXT_PUBLIC_SIRALOOM_API_BASE_OVERRIDE: "/api/v1" } : { NEXT_PUBLIC_SIRALOOM_API_BASE_OVERRIDE: "/api/v1", NEXT_PUBLIC_SIRALOOM_WEBSITE_ONLY: "1" };   // no request leaves the website, whatever its settings still name

// Installed in a laboratory: the browser loads programs, pictures and styles only from this server, and no other site can
// show SIRALOOM inside its own page. https: under connect-src is for the hospital's sign-in service (OpenID Connect).
const contentSecurityPolicy = [
  "default-src 'self'", "script-src 'self' 'unsafe-inline'", "style-src 'self' 'unsafe-inline'", "img-src 'self' data: blob:", "font-src 'self' data:",
  "connect-src 'self' https:", "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'",
].join("; ");
const laboratory = process.env.NEXT_PUBLIC_SIRALOOM_DEPLOYMENT_MODE === "lab" && process.env.NODE_ENV === "production";

const nextConfig: NextConfig = {
  headers: async () => laboratory ? [{ source: "/:path*", headers: [{ key: "Content-Security-Policy", value: contentSecurityPolicy }] }]
    // The license maker of the seller, a page on their own computer, reads the public list of canceled licenses.
    : [{ source: "/licenses/:path*", headers: [{ key: "Access-Control-Allow-Origin", value: "*" }, { key: "Cache-Control", value: "no-store" }] }],
  ...(hostedApi ? { rewrites: async () => [{ source: "/api/v1/:path*", destination: `${hostedApi}/api/v1/:path*` }] } : {}),
  output: "standalone", ...(hostedOverride ? { env: hostedOverride } : {}),
};
export default nextConfig;
