// frontend/tests/unit/bff-path-params.test.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

// Every BFF route with a dynamic path part must refuse values that could
// steer the backend URL elsewhere, before any backend call is made.

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest, NextResponse } from "next/server";
import { DELETE as deleteAccountSession } from "@/app/api/account/sessions/[sessionId]/route";
import { DELETE as deleteWatch } from "@/app/api/account/watchlist/[workId]/route";
import { PATCH as markNotificationRead } from "@/app/api/account/notifications/[id]/route";
import { DELETE as deleteChatSession } from "@/app/api/chat/sessions/[id]/route";
import { GET as getChatMessages } from "@/app/api/chat/sessions/[id]/messages/route";
import { POST as titleChatSession } from "@/app/api/chat/sessions/[id]/title/route";
import { GET as getDocument } from "@/app/api/documents/[id]/route";
import { GET as getEdges } from "@/app/api/documents/[id]/edges/route";
import { GET as getRights } from "@/app/api/documents/[id]/rights/route";
import { GET as getSegments } from "@/app/api/documents/[id]/segments/route";
import { GET as getValidity } from "@/app/api/documents/[id]/validity/route";
import { GET as getWork } from "@/app/api/documents/[id]/work/route";
import { DELETE as adminDelete, GET as adminGet } from "@/app/api/admin/[...path]/route";

type Handler = (
  request: NextRequest, context: { params: Promise<{ [key: string]: string }> },
) => Promise<NextResponse>;

const VALID_ID = "3f1c2a9e-7b4d-4c1e-9a2f-0d5e6b7c8a91";

// Next.js hands route handlers the already decoded value, so "..%2Favatar"
// in the request path arrives as "../avatar".
const BAD_IDS = [
  "../avatar",
  "../profile",
  "../../admin/accounts/00000000-0000-0000-0000-000000000000",
  "..",
  ".",
  "",
  "..\\avatar",
  "not-a-uuid",
];

const ROUTES: { name: string; handler: Handler; param: string; method: string }[] = [
  { name: "account/sessions/[sessionId]", handler: deleteAccountSession as Handler, param: "sessionId", method: "DELETE" },
  { name: "account/watchlist/[workId]", handler: deleteWatch as Handler, param: "workId", method: "DELETE" },
  { name: "account/notifications/[id]", handler: markNotificationRead as Handler, param: "id", method: "PATCH" },
  { name: "chat/sessions/[id]", handler: deleteChatSession as Handler, param: "id", method: "DELETE" },
  { name: "chat/sessions/[id]/messages", handler: getChatMessages as Handler, param: "id", method: "GET" },
  { name: "chat/sessions/[id]/title", handler: titleChatSession as Handler, param: "id", method: "POST" },
  { name: "documents/[id]", handler: getDocument as Handler, param: "id", method: "GET" },
  { name: "documents/[id]/edges", handler: getEdges as Handler, param: "id", method: "GET" },
  { name: "documents/[id]/rights", handler: getRights as Handler, param: "id", method: "GET" },
  { name: "documents/[id]/segments", handler: getSegments as Handler, param: "id", method: "GET" },
  { name: "documents/[id]/validity", handler: getValidity as Handler, param: "id", method: "GET" },
  { name: "documents/[id]/work", handler: getWork as Handler, param: "id", method: "GET" },
];

const originalFetch = global.fetch;

function request(method: string): NextRequest {
  return new NextRequest("http://localhost/api/x", {
    method, headers: { cookie: "normly_account_session=acct-tok" },
  });
}

describe("BFF routes with dynamic path parameters", () => {
  beforeEach(() => {
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
    vi.stubEnv("NORMLY_CHAT_BASE_URL", "http://chat.internal");
    vi.stubEnv("NORMLY_API_BASE_URL", "http://api.internal");
  });

  afterEach(() => {
    global.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  for (const route of ROUTES) {
    for (const bad of BAD_IDS) {
      it(`${route.name} refuses ${JSON.stringify(bad)} without calling the backend`, async () => {
        global.fetch = vi.fn();
        const response = await route.handler(
          request(route.method), { params: Promise.resolve({ [route.param]: bad }) },
        );
        expect(response.status).toBe(400);
        expect(global.fetch).not.toHaveBeenCalled();
      });
    }

    it(`${route.name} forwards a valid id to its own backend path`, async () => {
      global.fetch = vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ session_token: "chat-tok" }), { status: 200 }),
      );
      await route.handler(
        request(route.method), { params: Promise.resolve({ [route.param]: VALID_ID }) },
      );
      const [url] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
      const { pathname } = new URL(url);
      expect(pathname).toContain(`/${VALID_ID}`);
      expect(pathname.startsWith("/v1/")).toBe(true);
    });
  }
});

describe("/api/admin/[...path] segment checks", () => {
  afterEach(() => {
    global.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  for (const path of [
    ["..", "accounts"], ["accounts", "."], ["accounts", ""],
    ["accounts", "a/b"], ["accounts", "..\\x"],
  ]) {
    it(`refuses ${JSON.stringify(path)} without calling the backend`, async () => {
      vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
      global.fetch = vi.fn();
      const response = await adminDelete(
        request("DELETE"), { params: Promise.resolve({ path }) },
      );
      expect(response.status).toBe(400);
      expect(global.fetch).not.toHaveBeenCalled();
    });
  }

  it("still encodes characters that are allowed in a segment", async () => {
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
    global.fetch = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
    await adminGet(request("GET"), { params: Promise.resolve({ path: ["users", "a b?c"] }) });
    const [url] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(url).toBe("http://accounts.internal/v1/admin/users/a%20b%3Fc");
  });
});
