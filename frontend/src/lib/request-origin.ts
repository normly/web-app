// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

// Server-side cross-site request protection for the BFF's mutating route
// handlers (REQ-SEC-008). The session cookies' SameSite=Lax attribute only
// keeps the victim's cookie out of a cross-site request; it does nothing for
// routes that work without a session (sign-in, registration, sign-out) and
// leaves everything else to browser behaviour. These checks do not depend on
// a session. Runs in the Edge Runtime (middleware), so header logic only.

import type { NextRequest } from "next/server";

const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const DEV_PUBLIC_BASE_URL = "http://localhost:3000";

// Routes whose body is not JSON. Every other mutating /api route that
// carries a body accepts application/json only.
const NON_JSON_MEDIA_TYPES: Record<string, string> = {
  "/api/account/avatar": "multipart/form-data",
};

export type RequestCheck =
  | { ok: true }
  | { ok: false; status: 403 | 415 | 500; detail: string };

export function isProtectedRequest(request: NextRequest): boolean {
  const { pathname } = request.nextUrl;
  return (pathname === "/api" || pathname.startsWith("/api/"))
    && MUTATING_METHODS.has(request.method);
}

// The instance's public origin from NORMLY_PUBLIC_BASE_URL, reduced to
// scheme://host[:port]. Outside production an unset value means local
// development on port 3000; in production it is a configuration error.
export function expectedOrigin(): string | null {
  const configured = process.env.NORMLY_PUBLIC_BASE_URL
    || (process.env.NODE_ENV === "production" ? "" : DEV_PUBLIC_BASE_URL);
  return parseOrigin(configured);
}

function parseOrigin(value: string): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    if (url.protocol !== "http:" && url.protocol !== "https:") return null;
    return url.origin;
  } catch {
    return null;
  }
}

// Sec-Fetch-Site is set by the browser and cannot be changed by a page, so it
// decides when present. Without it, Origin must be the public origin; Referer
// only stands in when Origin is missing. A request naming no origin at all is
// refused: browsers always send one on these methods, and the BFF serves the
// own frontend only.
function originAllowed(request: NextRequest, expected: string): boolean {
  const fetchSite = request.headers.get("sec-fetch-site");
  if (fetchSite !== null) return fetchSite === "same-origin";
  const origin = request.headers.get("origin");
  if (origin !== null) return origin === expected;
  const referer = request.headers.get("referer");
  if (referer !== null) return parseOrigin(referer) === expected;
  return false;
}

function hasBody(request: NextRequest): boolean {
  const length = request.headers.get("content-length");
  return (length !== null && length.trim() !== "0")
    || request.headers.has("transfer-encoding");
}

// A body (or a declared content type) must be of the route's media type, so
// that HTML forms -- which can only send text/plain, urlencoded or multipart
// without a CORS preflight -- never reach a JSON route handler.
function mediaTypeAllowed(request: NextRequest): boolean {
  const contentType = request.headers.get("content-type");
  if (contentType === null) return !hasBody(request);
  const mediaType = contentType.split(";")[0].trim().toLowerCase();
  const allowed = NON_JSON_MEDIA_TYPES[request.nextUrl.pathname] ?? "application/json";
  return mediaType === allowed;
}

export function checkMutatingRequest(request: NextRequest): RequestCheck {
  const expected = expectedOrigin();
  if (expected === null) {
    console.error(
      "NORMLY_PUBLIC_BASE_URL is not set to a valid http(s) URL; "
      + "refusing state-changing /api requests",
    );
    return { ok: false, status: 500, detail: "server misconfigured" };
  }
  if (!originAllowed(request, expected)) {
    return { ok: false, status: 403, detail: "cross-site request refused" };
  }
  if (!mediaTypeAllowed(request)) {
    return { ok: false, status: 415, detail: "unsupported media type" };
  }
  return { ok: true };
}
