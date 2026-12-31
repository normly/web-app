// frontend/src/app/api/account/email/confirm/route.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { readJson } from "@/lib/read-json";
import { getBackendUrls } from "@/lib/backend-urls";
import { readSessionCookies } from "@/lib/session-cookies";

// No session is required here -- the link is followed from an email client,
// possibly in a different browser than the one that requested the change.
// The backend re-validates the token and the address on its own. A session
// cookie, if present, is passed on: confirming ends every other sign-in of
// the account, and only a session of that very account stays (REQ-SEC-005).
// A POST, sent only on the user's click: link checkers in mail gateways fetch
// URLs on their own and must not change the address (REQ-SEC-014).
export async function POST(request: NextRequest): Promise<NextResponse> {
  const parsed = await readJson(request);
  if (!parsed.ok) return parsed.response;
  const { token, email } = parsed.body;
  const { accountSessionToken } = readSessionCookies(request);

  const headers: Record<string, string> = { "content-type": "application/json" };
  if (accountSessionToken) {
    headers.Authorization = `Bearer ${accountSessionToken}`;
  }
  const backendResponse = await fetch(`${getBackendUrls().accounts}/v1/accounts/email/confirm`, {
    method: "POST",
    headers,
    body: JSON.stringify({ token, email }),
  });
  const body = await backendResponse.json();
  return NextResponse.json(body, { status: backendResponse.status });
}
