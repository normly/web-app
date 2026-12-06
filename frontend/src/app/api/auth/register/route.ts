// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { readJson } from "@/lib/read-json";
import { getBackendUrls } from "@/lib/backend-urls";
import { rateLimitHeaders } from "@/lib/rate-limit-headers";
import { localeFromRequest } from "@/lib/i18n/resolve-locale";

export async function POST(request: NextRequest): Promise<NextResponse> {
  const parsed = await readJson(request);
  if (!parsed.ok) return parsed.response;
  const payload = parsed.body;
  const backendResponse = await fetch(`${getBackendUrls().accounts}/v1/accounts/register`, {
    method: "POST",
    headers: { "content-type": "application/json", ...rateLimitHeaders(request) },
    body: JSON.stringify({ ...payload, locale: localeFromRequest(request) }),
  });
  // No session here: the same answer comes for a new and an existing address,
  // and signing in follows the verification link (REQ-SEC-006).
  const body = await backendResponse.json();
  return NextResponse.json(body, { status: backendResponse.status });
}
