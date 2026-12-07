// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { checkMutatingRequest, isProtectedRequest } from "@/lib/request-origin";
import { expireLegacySessionCookies, hasAccountSessionCookie } from "@/lib/session-cookies";
import { contentSecurityPolicy, createNonce, noStoreApplies } from "@/lib/security-headers";

// Deliberately NOT `import { randomUUID } from "crypto"` -- Node's crypto
// module is not supported in the Edge Runtime middleware actually executes
// in at request time (this compiles and passes unit tests, which run
// middleware() directly in Node, but 500s on every real request once built
// and served: "The edge runtime does not support Node.js 'crypto' module").
// The Web Crypto API's global `crypto.randomUUID()` is the edge-compatible
// equivalent and is available in both the Edge Runtime and Node 19+.

const ANON_ID_COOKIE = "normly_anon_id";
const ANON_ID_MAX_AGE_SECONDS = 60 * 60 * 24 * 365;

// Runs before every request. A Server Component cannot set a cookie during
// render (layout.tsx's normly_locale/normly_jurisdiction pattern only ever
// READS a cookie server-side, relying on client-side document.cookie writes
// for changes) -- but normly_anon_id must exist and be STABLE from the very
// first request, before any user interaction, so it can't wait for a
// client-side write. Middleware is the one place in the App Router that can
// inspect and set a cookie ahead of every request uniformly, regardless of
// which page is hit first.
export function middleware(request: NextRequest): NextResponse {
  // A fresh nonce per request (REQ-SEC-011). Next.js reads the CSP from the
  // request headers and puts the nonce on the scripts it renders; the layout
  // reads x-nonce for the theme script.
  const nonce = createNonce();
  const csp = contentSecurityPolicy(nonce, {
    dev: process.env.NODE_ENV === "development",
    publicBaseUrl: process.env.NORMLY_PUBLIC_BASE_URL,
    logoPath: process.env.NORMLY_LOGO_PATH,
  });
  const secure = (response: NextResponse): NextResponse => {
    response.headers.set("Content-Security-Policy", csp);
    if (noStoreApplies(request.nextUrl.pathname, request.method)) {
      response.headers.set("Cache-Control", "no-store");
    }
    return response;
  };

  // Every state-changing /api request, with or without a session, must come
  // from the instance's own pages (REQ-SEC-008).
  if (isProtectedRequest(request)) {
    const check = checkMutatingRequest(request);
    if (!check.ok) {
      return secure(NextResponse.json({ detail: check.detail }, { status: check.status }));
    }
  }
  // UX only: without a session the admin page cannot show anything. The
  // accounts service checks the role on every admin request regardless.
  if (
    request.nextUrl.pathname.startsWith("/admin")
    && !hasAccountSessionCookie(request)
  ) {
    return secure(NextResponse.redirect(new URL("/login", request.url)));
  }
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", csp);
  const response = secure(NextResponse.next({ request: { headers: requestHeaders } }));
  expireLegacySessionCookies(request, response);
  if (!request.cookies.get(ANON_ID_COOKIE)) {
    response.cookies.set(ANON_ID_COOKIE, crypto.randomUUID(), {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "lax",
      path: "/",
      maxAge: ANON_ID_MAX_AGE_SECONDS,
    });
  }
  return response;
}

export const config = {
  // Skip static assets and the service worker/manifest -- this cookie only
  // needs to exist before an actual page or API request, not before every
  // asset fetch. brand/ also serves the logo in emails: opening a mail must
  // not set a cookie.
  matcher: ["/((?!_next/static|_next/image|brand/|favicon|manifest|service-worker).*)"],
};
