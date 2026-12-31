// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

// The Content-Security-Policy and related rules the app sends itself, so an
// instance without the bundled Caddy has them too (REQ-SEC-011). Runs in the
// middleware: no Node.js modules, Web Crypto only.

export interface PolicyOptions {
  dev: boolean;
  publicBaseUrl?: string;
  logoPath?: string | null;
}

// The origin an <img src> loads from, if it is another one than the app's.
// A path such as /logo.svg is served by the app itself; //host/logo.svg is
// taken as https, which is how an instance with TLS resolves it.
function originOf(url: string | null | undefined): string | null {
  if (!url) return null;
  const local = "https://app.invalid";
  try {
    const parsed = new URL(url, local);
    if (parsed.origin === local) return null;
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.origin : null;
  } catch {
    return null;
  }
}

export function contentSecurityPolicy(nonce: string, options: PolicyOptions): string {
  const logoOrigin = originOf(options.logoPath);
  const directives: [string, ...string[]][] = [
    ["default-src", "'self'"],
    // Next.js puts the nonce on its own scripts; 'strict-dynamic' lets them
    // load the chunks they need. Development needs eval for fast refresh.
    ["script-src", "'self'", `'nonce-${nonce}'`, "'strict-dynamic'",
      ...(options.dev ? ["'unsafe-eval'"] : [])],
    // React style attributes (brand colour, avatar size, progress bars).
    ["style-src", "'self'", "'unsafe-inline'"],
    ["img-src", "'self'", "data:", "blob:", ...(logoOrigin ? [logoOrigin] : [])],
    ["font-src", "'self'", "data:"],
    ["connect-src", "'self'"],
    // 'strict-dynamic' makes browsers ignore 'self' in script-src, which
    // worker-src would otherwise fall back to.
    ["worker-src", "'self'"],
    ["manifest-src", "'self'"],
    ["object-src", "'none'"],
    ["base-uri", "'self'"],
    ["form-action", "'self'"],
    ["frame-ancestors", "'none'"],
  ];
  if (options.publicBaseUrl?.startsWith("https://")) {
    directives.push(["upgrade-insecure-requests"]);
  }
  return directives.map((d) => d.join(" ")).join("; ");
}

export function createNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return btoa(String.fromCharCode(...bytes));
}

// Responses with account data must not be kept by any cache. A header set
// here wins over the route handler's own, so the avatar image -- which the
// browser keeps and revalidates by ETag (private, max-age=0,
// must-revalidate) -- is left to its route.
// The chat routes carry a signed-in user's history.
const NO_STORE_PREFIXES = ["/api/account/", "/api/admin/", "/api/auth/", "/api/chat/"];
const AVATAR_IMAGE = "/api/account/avatar";

export function noStoreApplies(pathname: string, method: string): boolean {
  if (pathname === AVATAR_IMAGE && method === "GET") return false;
  return pathname === "/api/chat" || NO_STORE_PREFIXES.some((prefix) => pathname.startsWith(prefix));
}
