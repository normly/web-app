// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { readJson } from "@/lib/read-json";
import { getBackendUrls } from "@/lib/backend-urls";
import { rateLimitHeaders } from "@/lib/rate-limit-headers";
import { applySessionCookies, clearChatSessionCookie, readSessionCookies } from "@/lib/session-cookies";

export async function POST(request: NextRequest): Promise<NextResponse> {
  const parsed = await readJson(request);
  if (!parsed.ok) return parsed.response;
  const payload = parsed.body;
  const { chatSessionToken, accountSessionToken } = readSessionCookies(request);

  // The anonymous caller key for chat/'s quota, the same headers api/ gets.
  const headers: Record<string, string> = {
    "content-type": "application/json",
    ...rateLimitHeaders(request),
  };
  if (accountSessionToken) {
    headers.Authorization = `Bearer ${accountSessionToken}`;
  }

  const backendResponse = await fetch(`${getBackendUrls().chat}/v1/chat`, {
    method: "POST",
    headers,
    body: JSON.stringify({ ...payload, session_token: chatSessionToken }),
  });

  const body = await backendResponse.json();
  // The chat session token is a credential: it travels in the httpOnly
  // cookie only, never in the body the browser can read.
  const { session_token: _sessionToken, ...browserBody } = body;
  const response = NextResponse.json(browserBody, { status: backendResponse.status });
  // A refusal (spent quota, daily limit, rate limit) says when to retry.
  const retryAfter = backendResponse.headers.get("Retry-After");
  if (retryAfter) {
    response.headers.set("Retry-After", retryAfter);
  }

  if (backendResponse.ok && typeof body.session_token === "string") {
    applySessionCookies(response, { chatSessionToken: body.session_token });
  } else if (backendResponse.ok && chatSessionToken) {
    // Answered without a token (anonymous): a stale chat cookie must not linger.
    // An error answer says nothing about the cookie, so it stays.
    clearChatSessionCookie(response);
  }

  return response;
}
