// frontend/src/app/api/account/email/revert/route.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { readJson } from "@/lib/read-json";
import { getBackendUrls } from "@/lib/backend-urls";

// Followed from the notice sent to the previous address, usually without a
// session. Only the token is forwarded.
export async function POST(request: NextRequest): Promise<NextResponse> {
  const parsed = await readJson(request);
  if (!parsed.ok) return parsed.response;
  const payload = parsed.body;
  const backendResponse = await fetch(`${getBackendUrls().accounts}/v1/accounts/email/revert`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ token: payload.token }),
  });
  const body = await backendResponse.json();
  return NextResponse.json(body, { status: backendResponse.status });
}
