// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextResponse, type NextRequest } from "next/server";

// In production both session cookies carry the __Host- prefix: the browser
// then accepts them only as Secure, Path=/ and without Domain, so no other
// host -- not even a subdomain of the same site -- can set or overwrite them.
// SameSite=Strict keeps them out of every cross-site request, including
// top-level navigations; the app reads the session through same-origin
// fetches only, so links from mails and other sites keep working.
// Outside production the cookies are not Secure (plain http on localhost),
// which the prefix would forbid, so they keep their bare names there.
const CHAT_SESSION_COOKIE = "normly_session";
const ACCOUNT_SESSION_COOKIE = "normly_account_session";
const HOST_PREFIX = "__Host-";

// Names the cookies had before the prefix (REQ-SEC-008). Never read in
// production -- accepting them would let a sibling host inject a session --
// only expired by the middleware so they do not linger.
export const LEGACY_SESSION_COOKIES = [CHAT_SESSION_COOKIE, ACCOUNT_SESSION_COOKIE];

function isProduction(): boolean {
  return process.env.NODE_ENV === "production";
}

function cookieName(base: string): string {
  return isProduction() ? HOST_PREFIX + base : base;
}

function cookieOptions(maxAge: number) {
  return {
    httpOnly: true,
    secure: isProduction(),
    sameSite: "strict" as const,
    path: "/",
    maxAge,
  };
}

// 30 days matches accounts/'s own sliding-window session lifetime
// (extended server-side on every successful /v1/accounts/session check);
// the cookie's own max-age is a client-side courtesy, not the source of
// truth -- the backend always re-validates the token regardless.
const ACCOUNT_COOKIE_MAX_AGE_SECONDS = 60 * 60 * 24 * 30;
// The chat cookie is only ever set for logged-in accounts: anonymous chats
// are not stored, so the backend returns no session token for them. It has
// no defined server-side TTL -- 90 days is a reasonable client-side default,
// not a claim about backend expiry.
const CHAT_COOKIE_MAX_AGE_SECONDS = 60 * 60 * 24 * 90;

export interface SessionCookies {
  chatSessionToken: string | null;
  accountSessionToken: string | null;
}

export function readSessionCookies(request: NextRequest): SessionCookies {
  return {
    chatSessionToken: request.cookies.get(cookieName(CHAT_SESSION_COOKIE))?.value ?? null,
    accountSessionToken: request.cookies.get(cookieName(ACCOUNT_SESSION_COOKIE))?.value ?? null,
  };
}

export function applySessionCookies(
  response: NextResponse,
  tokens: { chatSessionToken?: string; accountSessionToken?: string },
): void {
  if (tokens.chatSessionToken) {
    response.cookies.set(
      cookieName(CHAT_SESSION_COOKIE), tokens.chatSessionToken,
      cookieOptions(CHAT_COOKIE_MAX_AGE_SECONDS),
    );
  }
  if (tokens.accountSessionToken) {
    response.cookies.set(
      cookieName(ACCOUNT_SESSION_COOKIE), tokens.accountSessionToken,
      cookieOptions(ACCOUNT_COOKIE_MAX_AGE_SECONDS),
    );
  }
}

// Relays an accounts/ answer that may carry a new sign-in (SessionResponse).
// The token goes only into the HttpOnly cookie and is always removed from the
// body, so page scripts never see it (REQ-SEC-012).
export function sessionResponse(status: number, body: unknown): NextResponse {
  if (body === null || typeof body !== "object" || Array.isArray(body)) {
    return NextResponse.json(body, { status });
  }
  const { session_token: sessionToken, ...browserBody } = body as Record<string, unknown>;
  const response = NextResponse.json(browserBody, { status });
  if (status >= 200 && status < 300 && typeof sessionToken === "string") {
    applySessionCookies(response, { accountSessionToken: sessionToken });
  }
  return response;
}

// Removes the chat cookie (e.g. when the backend returned no session token,
// so a stale token from before logout or from a legacy anonymous chat must go).
// Clearing goes through these helpers, never response.cookies.delete(): the
// expired cookie must carry the same Secure/Path attributes, or the browser
// rejects it for a __Host- name and keeps the old session.
export function clearChatSessionCookie(response: NextResponse): void {
  response.cookies.set(cookieName(CHAT_SESSION_COOKIE), "", cookieOptions(0));
}

export function clearAccountSessionCookie(response: NextResponse): void {
  response.cookies.set(cookieName(ACCOUNT_SESSION_COOKIE), "", cookieOptions(0));
}

export function hasAccountSessionCookie(request: NextRequest): boolean {
  return request.cookies.has(cookieName(ACCOUNT_SESSION_COOKIE));
}

// Expires cookies left over under the unprefixed names (production only;
// elsewhere those are the current names).
export function expireLegacySessionCookies(request: NextRequest, response: NextResponse): void {
  if (!isProduction()) return;
  for (const name of LEGACY_SESSION_COOKIES) {
    if (request.cookies.has(name)) {
      response.cookies.set(name, "", { path: "/", maxAge: 0, secure: true, httpOnly: true });
    }
  }
}
