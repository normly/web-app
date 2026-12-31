// frontend/src/app/api/chat/new-session/route.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextResponse } from "next/server";
import { clearChatSessionCookie } from "@/lib/session-cookies";

// "Neuer Chat" needs no backend call: the chat session is purely a
// client-cookie concept (see session-cookies.ts) that the next /api/chat
// POST re-creates from scratch once this cookie is gone -- mirrors the
// same clear-cookie pattern used by /api/auth/logout for the
// account-session cookie.
export async function POST(): Promise<NextResponse> {
  const response = NextResponse.json({ ok: true });
  clearChatSessionCookie(response);
  return response;
}
