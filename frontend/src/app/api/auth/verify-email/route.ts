// frontend/src/app/api/auth/verify-email/route.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { readJson } from "@/lib/read-json";
import { getBackendUrls } from "@/lib/backend-urls";
import { sessionResponse } from "@/lib/session-cookies";

// Verification signs in: the backend checks the account's password along
// with the link and answers with a fresh session (REQ-SEC-005).
export async function POST(request: NextRequest): Promise<NextResponse> {
  const parsed = await readJson(request);
  if (!parsed.ok) return parsed.response;
  const payload = parsed.body;
  const backendResponse = await fetch(`${getBackendUrls().accounts}/v1/accounts/verify-email`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ token: payload.token, password: payload.password ?? null }),
  });
  return sessionResponse(backendResponse.status, await backendResponse.json());
}
