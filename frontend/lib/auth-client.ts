/**
 * Provider-neutral browser authentication for SIRALOOM.
 *
 * One published frontend image serves every installation. The identity provider
 * is discovered at runtime from the API's public `/platform` descriptor:
 *
 *  - `local`    built-in installation accounts (email + password, SIRALOOM-signed session)
 *  - `oidc`     the laboratory's own identity provider (Keycloak, Entra ID, ADFS, Okta, ...)
 *               via the OAuth 2.0 authorization-code flow with PKCE
 *  - `firebase` the hosted SIRALOOM identity project
 *
 * Pages only use `getAccessToken`, `subscribeSession` and `signOutSession`.
 */
import { refusalText } from "./server-text";
import { apiBase } from "./api-base";

export type IdentityProvider = "local" | "oidc" | "firebase";

export type IdentityConfig = {
  provider: IdentityProvider;
  issuer?: string;
  client_id?: string;
  scopes?: string;
  min_password_length?: number;
};

export type PlatformDescriptor = {
  platform: string;
  version: string;
  deployment_mode: string;
  identity: IdentityConfig;
  setup_required?: boolean;
  modules: Array<{ id: string; name: string; version: string; maturity: string }>;
  license: { status: string };
};

export type SessionUser = {
  uid: string;
  email: string | null;
  displayName: string | null;
  emailVerified: boolean;
  getIdToken: (forceRefresh?: boolean) => Promise<string>;
};

const SESSION_KEY = "siraloom.session";
const OIDC_STATE_KEY = "siraloom.oidc";

let descriptorPromise: Promise<PlatformDescriptor> | null = null;

export function loadPlatform(): Promise<PlatformDescriptor> {
  if (!descriptorPromise) {
    descriptorPromise = fetch(`${apiBase}/platform`, { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error(`Platform descriptor unavailable (HTTP ${response.status})`);
        return (await response.json()) as PlatformDescriptor;
      })
      .catch((error) => {
        descriptorPromise = null;
        throw error;
      });
  }
  return descriptorPromise;
}

export async function identityProvider(): Promise<IdentityProvider> {
  const forced = process.env.NEXT_PUBLIC_SIRALOOM_AUTH_PROVIDER as IdentityProvider | undefined;
  if (forced === "local" || forced === "oidc" || forced === "firebase") return forced;
  try {
    return (await loadPlatform()).identity.provider;
  } catch (error) {
    // A hosted build with Firebase configured keeps working against an API that
    // predates the platform descriptor.
    if (process.env.NEXT_PUBLIC_FIREBASE_API_KEY && process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID) return "firebase";
    throw error;
  }
}

// --- SIRALOOM-held bearer sessions (local + OIDC) -------------------------------

type StoredSession = { token: string; expiresAt: number; provider: IdentityProvider };

function decodeClaims(token: string): Record<string, unknown> {
  try {
    const payload = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = payload + "=".repeat((4 - (payload.length % 4)) % 4);
    return JSON.parse(decodeURIComponent(escape(window.atob(padded))));
  } catch {
    return {};
  }
}

function readStoredSession(): StoredSession | null {
  try {
    const raw = window.sessionStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const session = JSON.parse(raw) as StoredSession;
    if (!session.token || session.expiresAt <= Date.now() + 15_000) {
      window.sessionStorage.removeItem(SESSION_KEY);
      return null;
    }
    return session;
  } catch {
    return null;
  }
}

const listeners = new Set<(user: SessionUser | null) => void>();

function notify() {
  const user = storedSessionUser();
  listeners.forEach((listener) => listener(user));
}

// Tabs of one browser: a page opened in a new tab uses the sign-in of the tabs that are open, and signing out ends it in
// all of them. The session itself stays out of permanent storage, so closing the browser still signs out.
type TabMessage = { ask?: true; session?: StoredSession; signedOut?: true };
let tabs: BroadcastChannel | null = null;

function openTabs(): BroadcastChannel | null {
  if (tabs || typeof window === "undefined" || !("BroadcastChannel" in window)) return tabs;
  tabs = new BroadcastChannel("siraloom.session");
  tabs.onmessage = (event: MessageEvent<TabMessage>) => {
    const own = readStoredSession();
    if (event.data?.ask && own) tabs?.postMessage({ session: own });
    if (event.data?.signedOut && own) { window.sessionStorage.removeItem(SESSION_KEY); notify(); }
  };
  return tabs;
}

async function sessionOfAnotherTab(): Promise<void> {
  const channel = openTabs();
  if (!channel || readStoredSession()) return;
  await new Promise<void>((done) => {
    const timer = window.setTimeout(finish, 500);
    function finish() { window.clearTimeout(timer); channel!.removeEventListener("message", take); done(); }
    function take(event: MessageEvent<TabMessage>) {
      const given = event.data?.session;
      if (!given?.token) return;
      if (!readStoredSession()) window.sessionStorage.setItem(SESSION_KEY, JSON.stringify(given));
      finish();
    }
    channel.addEventListener("message", take);
    channel.postMessage({ ask: true });
  });
}

export function storeSession(token: string, expiresInSeconds: number, provider: IdentityProvider) {
  const session: StoredSession = { token, expiresAt: Date.now() + expiresInSeconds * 1000, provider };
  window.sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  notify();
}

function storedSessionUser(): SessionUser | null {
  const session = readStoredSession();
  if (!session) return null;
  const claims = decodeClaims(session.token);
  return {
    uid: String(claims.sub ?? ""),
    email: (claims.email as string) ?? null,
    displayName: (claims.name as string) ?? null,
    emailVerified: session.provider === "oidc" ? claims.email_verified !== false : true,
    getIdToken: async () => {
      const current = readStoredSession();
      if (!current) throw new Error("Session expired");
      return current.token;
    },
  };
}

// --- Public API -------------------------------------------------------------------

export async function currentSessionUser(): Promise<SessionUser | null> {
  const provider = await identityProvider();
  if (provider === "firebase") {
    const { firebaseAuth } = await import("./firebase");
    return (firebaseAuth?.currentUser as unknown as SessionUser) ?? null;
  }
  return storedSessionUser();
}

/** Bearer token for API calls, or null when signed out. */
export async function getAccessToken(forceRefresh = false): Promise<string | null> {
  try {
    const user = await currentSessionUser();
    return user ? await user.getIdToken(forceRefresh) : null;
  } catch {
    return null;
  }
}

/** Calls `listener` with the current user now and whenever the session changes. */
export function subscribeSession(listener: (user: SessionUser | null) => void): () => void {
  let unsubscribe: () => void = () => undefined;
  let cancelled = false;
  identityProvider()
    .then(async (provider) => {
      if (cancelled) return;
      if (provider === "firebase") {
        const [{ firebaseAuth }, { onAuthStateChanged }] = await Promise.all([import("./firebase"), import("firebase/auth")]);
        if (!firebaseAuth) { listener(null); return; }
        unsubscribe = onAuthStateChanged(firebaseAuth, (user) => listener(user as unknown as SessionUser | null));
        return;
      }
      await sessionOfAnotherTab();
      if (cancelled) return;
      listeners.add(listener);
      const onStorage = (event: StorageEvent) => { if (event.key === SESSION_KEY) notify(); };
      window.addEventListener("storage", onStorage);
      const expiry = window.setInterval(() => { if (!readStoredSession()) listener(null); }, 30_000);
      unsubscribe = () => {
        listeners.delete(listener);
        window.removeEventListener("storage", onStorage);
        window.clearInterval(expiry);
      };
      listener(storedSessionUser());
    })
    .catch(() => { if (!cancelled) listener(null); });
  return () => { cancelled = true; unsubscribe(); };
}

export async function signOutSession(): Promise<void> {
  const provider = await identityProvider();
  if (provider === "firebase") {
    const [{ firebaseAuth }, { signOut }] = await Promise.all([import("./firebase"), import("firebase/auth")]);
    if (firebaseAuth) await signOut(firebaseAuth);
    return;
  }
  window.sessionStorage.removeItem(SESSION_KEY);
  openTabs()?.postMessage({ signedOut: true });
  notify();
}

// --- Built-in accounts --------------------------------------------------------------

async function postJson(path: string, body: unknown, token?: string) {
  const response = await fetch(`${apiBase}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: JSON.stringify(body),
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok && response.headers.get("X-Siraloom-Session-State") === "SECOND_FACTOR") throw new SecondStepNeeded(refusalText(payload, response.status));
  if (!response.ok) throw new Error(refusalText(payload, response.status));
  return payload;
}

/** The password is right, and the account also needs the code of the authenticator app. */
export class SecondStepNeeded extends Error {}

export async function localSignIn(email: string, password: string, code = "") {
  const result = await postJson("/auth/local/login", { email, password, ...(code ? { code } : {}) });
  storeSession(result.access_token, result.expires_in, "local");
}

export async function localBootstrap(input: { organization_name: string; email: string; password: string; display_name?: string; accepted_terms?: string }) {
  const result = await postJson("/auth/local/bootstrap", input);
  storeSession(result.access_token, result.expires_in, "local");
  return result;
}

export async function localAcceptInvitation(input: { token: string; email: string; password: string; display_name?: string; code?: string; accepted_terms?: string }) {
  const result = await postJson("/auth/local/invitations/accept", input);
  storeSession(result.access_token, result.expires_in, "local");
  return result;
}

export async function localChangePassword(currentPassword: string, newPassword: string) {
  const token = await getAccessToken();
  if (!token) throw new Error("Not signed in");
  const result = await postJson("/auth/local/password", { current_password: currentPassword, new_password: newPassword }, token);
  storeSession(result.access_token, result.expires_in, "local");
}

// --- OIDC (authorization code + PKCE, public client) -------------------------------

function randomString(bytes = 32) {
  const data = new Uint8Array(bytes);
  window.crypto.getRandomValues(data);
  return btoa(String.fromCharCode(...data)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

async function pkceChallenge(verifier: string) {
  const digest = await window.crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
  return btoa(String.fromCharCode(...new Uint8Array(digest))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

async function oidcMetadata(issuer: string) {
  const response = await fetch(`${issuer.replace(/\/$/, "")}/.well-known/openid-configuration`);
  if (!response.ok) throw new Error("The laboratory identity provider is unavailable");
  return response.json() as Promise<{ authorization_endpoint: string; token_endpoint: string; end_session_endpoint?: string }>;
}

export async function oidcSignIn(redirectAfter: string | null) {
  const { identity } = await loadPlatform();
  if (!identity.issuer || !identity.client_id) throw new Error("OIDC is not configured for this installation");
  const metadata = await oidcMetadata(identity.issuer);
  const verifier = randomString(48);
  const state = randomString(16);
  const nonce = randomString(16);
  window.sessionStorage.setItem(OIDC_STATE_KEY, JSON.stringify({ verifier, state, nonce, redirectAfter }));
  const params = new URLSearchParams({
    response_type: "code",
    client_id: identity.client_id,
    redirect_uri: `${window.location.origin}/auth/callback`,
    scope: identity.scopes || "openid email profile",
    state,
    nonce,
    code_challenge: await pkceChallenge(verifier),
    code_challenge_method: "S256",
  });
  window.location.assign(`${metadata.authorization_endpoint}?${params.toString()}`);
}

/** Completes the OIDC redirect. Returns the in-app path to continue to. */
export async function oidcCompleteSignIn(search: string): Promise<string | null> {
  const params = new URLSearchParams(search);
  const saved = JSON.parse(window.sessionStorage.getItem(OIDC_STATE_KEY) || "null");
  window.sessionStorage.removeItem(OIDC_STATE_KEY);
  if (params.get("error")) throw new Error(params.get("error_description") || params.get("error") || "Sign-in failed");
  if (!saved || params.get("state") !== saved.state) throw new Error("Sign-in state did not match; please try again");
  const { identity } = await loadPlatform();
  const metadata = await oidcMetadata(identity.issuer!);
  const response = await fetch(metadata.token_endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "authorization_code",
      code: params.get("code") || "",
      redirect_uri: `${window.location.origin}/auth/callback`,
      client_id: identity.client_id!,
      code_verifier: saved.verifier,
    }),
  });
  const tokens = await response.json().catch(() => null);
  if (!response.ok || !tokens?.id_token) throw new Error(tokens?.error_description || "Token exchange failed");
  const claims = decodeClaims(tokens.id_token);
  if (claims.nonce !== saved.nonce) throw new Error("Sign-in nonce did not match; please try again");
  const expiresIn = Number(claims.exp) ? Number(claims.exp) - Math.floor(Date.now() / 1000) : Number(tokens.expires_in || 300);
  storeSession(tokens.id_token, expiresIn, "oidc");
  return saved.redirectAfter ?? null;
}
