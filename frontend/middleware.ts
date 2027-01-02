import { NextRequest, NextResponse } from "next/server";

const WORKSPACE_FIRST_MODE = "lab";
const PUBLIC_ALWAYS_ALLOWED = new Set(["/login", "/signup", "/onboarding", "/setup", "/auth/callback", "/privacy", "/terms", "/license-agreement"]);

export function middleware(request: NextRequest) {
  const mode = process.env.NEXT_PUBLIC_SIRALOOM_DEPLOYMENT_MODE ?? process.env.SIRALOOM_DEPLOYMENT_MODE ?? "platform";
  const pathname = request.nextUrl.pathname;
  // The public website has no server behind it: a page of the program says so instead of checking a session for ever.
  if (process.env.NEXT_PUBLIC_SIRALOOM_WEBSITE_ONLY === "1" && /^\/(app|setup|onboarding)(\/|$)/.test(pathname)) {
    const signIn = request.nextUrl.clone();
    signIn.pathname = "/login";
    signIn.search = "";
    return NextResponse.redirect(signIn);
  }
  if (mode !== WORKSPACE_FIRST_MODE) return NextResponse.next();

  if (
    pathname === "/app" ||
    pathname.startsWith("/app/") ||
    PUBLIC_ALWAYS_ALLOWED.has(pathname) ||
    pathname.startsWith("/onboarding/") ||
    pathname.startsWith("/_next/") ||
    pathname.startsWith("/manual/") ||
    pathname === "/favicon.ico" ||
    pathname === "/icon.svg" ||
    pathname === "/robots.txt"
  ) {
    return NextResponse.next();
  }

  const login = request.nextUrl.clone();
  login.pathname = "/login";
  login.search = "";
  return NextResponse.redirect(login);
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
