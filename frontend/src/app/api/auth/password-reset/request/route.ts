// frontend/src/app/api/auth/password-reset/request/route.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { getBackendUrls } from "@/lib/backend-urls";
import { rateLimitHeaders } from "@/lib/rate-limit-headers";
import { localeFromRequest } from "@/lib/i18n/resolve-locale";

export async function POST(request: NextRequest): Promise<NextResponse> {
  const payload = await request.json();
  const backendResponse = await fetch(
    `${getBackendUrls().accounts}/v1/accounts/password-reset/request`,
    {
      method: "POST", headers: { "content-type": "application/json", ...rateLimitHeaders(request) },
      body: JSON.stringify({ ...payload, locale: localeFromRequest(request) }),
    },
  );
  const body = await backendResponse.json();
  return NextResponse.json(body, { status: backendResponse.status });
}
