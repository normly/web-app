// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";

export type JsonObject = Record<string, unknown>;

export type ReadJsonResult =
  | { ok: true; body: JsonObject }
  | { ok: false; response: NextResponse };

// Reads a request body that must be a JSON object. A body that is not valid
// JSON, or is JSON but no object (null, an array, a string, a number), is the
// client's mistake: it answers 400 instead of failing the handler with 500
// (REQ-SEC-014). Every route handler reads its JSON body through here.
export async function readJson(request: NextRequest): Promise<ReadJsonResult> {
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return invalid();
  }
  if (typeof body !== "object" || body === null || Array.isArray(body)) {
    return invalid();
  }
  return { ok: true, body: body as JsonObject };
}

function invalid(): ReadJsonResult {
  return {
    ok: false,
    response: NextResponse.json({ detail: "invalid_json" }, { status: 400 }),
  };
}
