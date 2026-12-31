// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { afterEach, describe, expect, it, vi } from "vitest";
import { NextRequest, NextResponse } from "next/server";
import { POST as login } from "@/app/api/auth/login/route";
import { POST as register } from "@/app/api/auth/register/route";
import { POST as resetRequest } from "@/app/api/auth/password-reset/request/route";
import { POST as magicLinkRequest } from "@/app/api/auth/magic-link/request/route";
import { POST as verifyResend } from "@/app/api/auth/verify-email/resend/route";

const originalFetch = global.fetch;

const ROUTES: [string, (request: NextRequest) => Promise<NextResponse>][] = [
  ["login", login],
  ["register", register],
  ["password-reset/request", resetRequest],
  ["magic-link/request", magicLinkRequest],
  ["verify-email/resend", verifyResend],
];

function stubBackends() {
  vi.stubEnv("NORMLY_API_BASE_URL", "http://api.internal");
  vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
  vi.stubEnv("NORMLY_CHAT_BASE_URL", "http://chat.internal");
}

describe("auth routes and the accounts rate limits", () => {
  afterEach(() => {
    global.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  it.each(ROUTES)(
    "%s forwards the caller address, so accounts limits the caller, not the BFF",
    async (path, handler) => {
      stubBackends();
      const fetchMock = vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ status: "ok" }), { status: 200 }),
      );
      global.fetch = fetchMock;

      await handler(new NextRequest(`http://localhost/api/auth/${path}`, {
        method: "POST",
        body: JSON.stringify({ email: "a@example.de", password: "pw" }),
        headers: { "content-type": "application/json", "x-forwarded-for": "203.0.113.7" },
      }));

      const [, init] = fetchMock.mock.calls[0];
      expect(new Headers(init.headers).get("x-forwarded-for")).toBe("203.0.113.7");
    },
  );

  it.each(ROUTES)("%s passes a 429 through", async (path, handler) => {
    stubBackends();
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "too_many_attempts" }), { status: 429 }),
    );

    const response = await handler(new NextRequest(`http://localhost/api/auth/${path}`, {
      method: "POST",
      body: JSON.stringify({ email: "a@example.de", password: "pw" }),
      headers: { "content-type": "application/json" },
    }));

    expect(response.status).toBe(429);
  });

  it("register sets no session cookie: signing in follows the verification link", async () => {
    stubBackends();
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "check_your_email" }), { status: 200 }),
    );

    const response = await register(new NextRequest("http://localhost/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email: "a@example.de", password: "pw" }),
      headers: { "content-type": "application/json" },
    }));

    expect(response.status).toBe(200);
    expect(response.cookies.get("normly_account_session")).toBeUndefined();
  });
});
