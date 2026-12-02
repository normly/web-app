// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { getBackendUrls } from "@/lib/backend-urls";
import { rateLimitHeaders } from "@/lib/rate-limit-headers";
import { sessionResponse } from "@/lib/session-cookies";

export async function POST(request: NextRequest): Promise<NextResponse> {
  const payload = await request.json();
  const backendResponse = await fetch(`${getBackendUrls().accounts}/v1/accounts/login`, {
    method: "POST",
    headers: { "content-type": "application/json", ...rateLimitHeaders(request) },
    body: JSON.stringify(payload),
  });
  return sessionResponse(backendResponse.status, await backendResponse.json());
}
