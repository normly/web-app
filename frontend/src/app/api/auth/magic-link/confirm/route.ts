// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { readJson } from "@/lib/read-json";
import { getBackendUrls } from "@/lib/backend-urls";
import { localeFromRequest } from "@/lib/i18n/resolve-locale";
import { sessionResponse } from "@/lib/session-cookies";

export async function POST(request: NextRequest): Promise<NextResponse> {
  const parsed = await readJson(request);
  if (!parsed.ok) return parsed.response;
  const payload = parsed.body;
  const backendResponse = await fetch(
    `${getBackendUrls().accounts}/v1/accounts/magic-link/confirm`,
    {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ ...payload, locale: localeFromRequest(request) }),
    },
  );
  return sessionResponse(backendResponse.status, await backendResponse.json());
}
