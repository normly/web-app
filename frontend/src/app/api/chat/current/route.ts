// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { getBackendUrls } from "@/lib/backend-urls";
import { backendPath } from "@/lib/backend-path";
import { rateLimitHeaders } from "@/lib/rate-limit-headers";
import { readSessionCookies } from "@/lib/session-cookies";

// The chat cookie is httpOnly, so the page cannot tell which session is
// active. This route answers that on page load: the session list carries
// each session's token, the cookie names one of them.
export async function GET(request: NextRequest): Promise<NextResponse> {
  const { chatSessionToken, accountSessionToken } = readSessionCookies(request);
  if (!chatSessionToken || !accountSessionToken) {
    return new NextResponse(null, { status: 204 });
  }
  try {
    return await restoreCurrent(chatSessionToken, accountSessionToken, rateLimitHeaders(request));
  } catch {
    return new NextResponse(null, { status: 204 });
  }
}

async function restoreCurrent(
  chatSessionToken: string,
  accountSessionToken: string,
  callerHeaders: Record<string, string>,
): Promise<NextResponse> {
  // The caller's rate-limit identity: loading the messages resolves citation
  // labels through api/, counted against this caller.
  const headers = { Authorization: `Bearer ${accountSessionToken}`, ...callerHeaders };
  const listResponse = await fetch(`${getBackendUrls().chat}/v1/chat/sessions`, { headers });
  if (!listResponse.ok) {
    return new NextResponse(null, { status: 204 });
  }
  const sessions: { id: string; session_token: string }[] = await listResponse.json();
  const active = sessions.find((session) => session.session_token === chatSessionToken);
  if (!active) {
    return new NextResponse(null, { status: 204 });
  }
  const messagesResponse = await fetch(
    getBackendUrls().chat + backendPath("v1", "chat", "sessions", active.id, "messages"),
    { headers },
  );
  if (!messagesResponse.ok) {
    return new NextResponse(null, { status: 204 });
  }
  const { session_token: _token, ...body } = await messagesResponse.json();
  return NextResponse.json(body);
}
