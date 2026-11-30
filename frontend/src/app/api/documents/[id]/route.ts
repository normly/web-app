// frontend/src/app/api/documents/[id]/route.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { getBackendUrls } from "@/lib/backend-urls";
import { backendPath, isUuid } from "@/lib/backend-path";
import { rateLimitHeaders } from "@/lib/rate-limit-headers";

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
): Promise<NextResponse> {
  const { id } = await params;
  if (!isUuid(id)) {
    return NextResponse.json({ detail: "invalid id" }, { status: 400 });
  }
  const jurisdiction = request.nextUrl.searchParams.get("jurisdiction") ?? "DE";
  const backendResponse = await fetch(
    getBackendUrls().api + backendPath("v1", "documents", id) +
      `?jurisdiction=${encodeURIComponent(jurisdiction)}`,
    { headers: rateLimitHeaders(request) },
  );
  const body = await backendResponse.json();
  return NextResponse.json(body, { status: backendResponse.status });
}
