// frontend/src/app/api/account/email/confirm/route.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { getBackendUrls } from "@/lib/backend-urls";
import { readSessionCookies } from "@/lib/session-cookies";

// No session is required here -- the link is followed from an email client,
// possibly in a different browser than the one that requested the change.
// The backend re-validates the token and the address on its own. A session
// cookie, if present, is passed on: confirming ends every other sign-in of
// the account, and only a session of that very account stays (REQ-SEC-005).
export async function GET(request: NextRequest): Promise<NextResponse> {
  const token = request.nextUrl.searchParams.get("token") ?? "";
  const email = request.nextUrl.searchParams.get("email") ?? "";
  const { accountSessionToken } = readSessionCookies(request);

  const backendUrl = new URL(`${getBackendUrls().accounts}/v1/accounts/email/confirm`);
  backendUrl.searchParams.set("token", token);
  backendUrl.searchParams.set("email", email);

  const backendResponse = await fetch(backendUrl.toString(), {
    headers: accountSessionToken ? { Authorization: `Bearer ${accountSessionToken}` } : {},
  });
  const body = await backendResponse.json();
  return NextResponse.json(body, { status: backendResponse.status });
}
