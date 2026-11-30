// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { getBackendUrls } from "@/lib/backend-urls";
import { backendPath, isUuid } from "@/lib/backend-path";
import { rateLimitHeaders } from "@/lib/rate-limit-headers";
import {
  applySessionCookies,
  clearChatSessionCookie,
  readSessionCookies,
} from "@/lib/session-cookies";

// Opening a session makes it the active one: the chat cookie is pointed at
// it, so the next /api/chat POST continues this conversation. The token
// itself stays server-side, like every other chat token.
export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
): Promise<NextResponse> {
  const { accountSessionToken } = readSessionCookies(request);
  if (!accountSessionToken) {
    return NextResponse.json({ detail: "account session required" }, { status: 401 });
  }
  const { id } = await params;
  if (!isUuid(id)) {
    return NextResponse.json({ detail: "invalid id" }, { status: 400 });
  }
  const backendResponse = await fetch(
    getBackendUrls().chat + backendPath("v1", "chat", "sessions", id, "messages"),
    // The caller's rate-limit identity: chat/ resolves citation labels
    // through api/ and counts those calls against this caller.
    { headers: { Authorization: `Bearer ${accountSessionToken}`, ...rateLimitHeaders(request) } },
  );
  const body = await backendResponse.json().catch(() => ({}));
  if (!backendResponse.ok) {
    return NextResponse.json(body, { status: backendResponse.status });
  }
  const { session_token: chatSessionToken, ...rest } = body;
  if (typeof chatSessionToken !== "string" || chatSessionToken === "") {
    // Without a token the cookie would keep pointing at a previously opened
    // session, so the page would silently continue the wrong conversation.
    const failure = NextResponse.json({ detail: "chat session token missing" }, { status: 502 });
    clearChatSessionCookie(failure);
    return failure;
  }
  const response = NextResponse.json(rest);
  applySessionCookies(response, { chatSessionToken });
  return response;
}
