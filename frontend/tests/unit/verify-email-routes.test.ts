// frontend/tests/unit/verify-email-routes.test.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { POST as VERIFY } from "@/app/api/auth/verify-email/route";
import { POST } from "@/app/api/auth/verify-email/resend/route";

const originalFetch = global.fetch;

describe("POST /api/auth/verify-email", () => {
  afterEach(() => {
    global.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  it("forwards token and password and signs in on success", async () => {
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ session_token: "fresh", account: {} }), { status: 200 }),
    );
    const request = new NextRequest("http://localhost/api/auth/verify-email", {
      method: "POST", body: JSON.stringify({ token: "abc123", password: "pw" }),
    });
    const response = await VERIFY(request);
    expect(response.status).toBe(200);
    const [url, init] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(url).toBe("http://accounts.internal/v1/accounts/verify-email");
    expect(JSON.parse(init.body as string)).toEqual({ token: "abc123", password: "pw" });
    expect(response.cookies.get("normly_account_session")?.value).toBe("fresh");
    expect(await response.json()).toEqual({ account: {} });
  });

  it("relays a 401 when the password is required and sets no cookie", async () => {
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "password_required" }), { status: 401 }),
    );
    const request = new NextRequest("http://localhost/api/auth/verify-email", {
      method: "POST", body: JSON.stringify({ token: "abc123" }),
    });
    const response = await VERIFY(request);
    expect(response.status).toBe(401);
    const [, init] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(JSON.parse(init.body as string)).toEqual({ token: "abc123", password: null });
    expect(response.cookies.get("normly_account_session")).toBeUndefined();
  });
});

describe("POST /api/auth/verify-email/resend", () => {
  afterEach(() => {
    global.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  it("forwards the request body to the backend", async () => {
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
    global.fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({ status: "if_the_account_exists_and_is_unverified_an_email_was_sent" }),
        { status: 200 },
      ),
    );
    const request = new NextRequest("http://localhost/api/auth/verify-email/resend", {
      method: "POST",
      body: JSON.stringify({ email: "a@example.de" }),
    });
    const response = await POST(request);
    expect(response.status).toBe(200);
    const [url, init] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(url).toContain("/v1/accounts/verify-email/resend");
    expect(JSON.parse(init.body as string)).toEqual({ email: "a@example.de", locale: "de" });
  });
});
