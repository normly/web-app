// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import type { NextRequest, NextResponse } from "next/server";

// Binds a Google sign-in to the browser that started it (REQ-SEC-009). The
// login route keeps a random value in this cookie and hands it to accounts/
// with the new OAuth state; the callback only proceeds with the same value,
// so a sign-in completes only in the browser that started it.
//
// SameSite=Lax, unlike the session cookies: Google's redirect back is a
// cross-site top-level navigation, which carries Lax cookies but not Strict
// ones. In production the __Host- prefix keeps other hosts of the same site
// from planting the cookie. Ten minutes matches the state's lifetime in
// accounts/.
const BINDING_COOKIE = "normly_oauth_binding";
const HOST_PREFIX = "__Host-";
const MAX_AGE_SECONDS = 600;

function isProduction(): boolean {
  return process.env.NODE_ENV === "production";
}

function cookieName(): string {
  return isProduction() ? HOST_PREFIX + BINDING_COOKIE : BINDING_COOKIE;
}

function cookieOptions(maxAge: number) {
  return {
    httpOnly: true,
    secure: isProduction(),
    sameSite: "lax" as const,
    path: "/",
    maxAge,
  };
}

// 32 random bytes, base64url: 43 characters.
export function newOAuthBinding(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return Buffer.from(bytes).toString("base64url");
}

export function setOAuthBindingCookie(response: NextResponse, binding: string): void {
  response.cookies.set(cookieName(), binding, cookieOptions(MAX_AGE_SECONDS));
}

export function readOAuthBindingCookie(request: NextRequest): string | null {
  return request.cookies.get(cookieName())?.value || null;
}

// Same attributes as when set, or the browser keeps a __Host- cookie.
export function clearOAuthBindingCookie(response: NextResponse): void {
  response.cookies.set(cookieName(), "", cookieOptions(0));
}
