// frontend/src/app/api/account/watchlist/[workId]/route.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { getBackendUrls } from "@/lib/backend-urls";
import { backendPath, isUuid } from "@/lib/backend-path";
import { readSessionCookies } from "@/lib/session-cookies";

export async function DELETE(
  request: NextRequest, { params }: { params: Promise<{ workId: string }> },
): Promise<NextResponse> {
  const { accountSessionToken } = readSessionCookies(request);
  if (!accountSessionToken) {
    return NextResponse.json({ detail: "not authenticated" }, { status: 401 });
  }
  const { workId } = await params;
  if (!isUuid(workId)) {
    return NextResponse.json({ detail: "invalid id" }, { status: 400 });
  }
  const backendResponse = await fetch(
    getBackendUrls().accounts + backendPath("v1", "accounts", "watchlist", workId),
    { method: "DELETE", headers: { Authorization: `Bearer ${accountSessionToken}` } },
  );
  const body = await backendResponse.json();
  return NextResponse.json(body, { status: backendResponse.status });
}
