// frontend/tests/unit/account-email-route.test.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { afterEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { POST } from "@/app/api/account/email/route";
import { POST as CONFIRM } from "@/app/api/account/email/confirm/route";
import { POST as REVERT } from "@/app/api/account/email/revert/route";

const originalFetch = global.fetch;

describe("POST /api/account/email", () => {
  afterEach(() => {
    global.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  it("forwards the account session and the new email", async () => {
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "confirmation_sent" }), { status: 200 }),
    );

    const request = new NextRequest("http://localhost/api/account/email", {
      method: "POST", body: JSON.stringify({ new_email: "new@example.de" }),
      headers: { cookie: "normly_account_session=acct-tok", "content-type": "application/json" },
    });
    const response = await POST(request);

    expect(response.status).toBe(200);
    const [, init] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(init.headers.Authorization).toBe("Bearer acct-tok");
    expect(JSON.parse(init.body)).toEqual({ new_email: "new@example.de", locale: "de" });
  });

  it("returns 401 without an account session cookie", async () => {
    const request = new NextRequest("http://localhost/api/account/email", {
      method: "POST", body: JSON.stringify({ new_email: "new@example.de" }),
      headers: { "content-type": "application/json" },
    });
    const response = await POST(request);
    expect(response.status).toBe(401);
  });
});

function confirmRequest(body: unknown, cookie?: string): NextRequest {
  return new NextRequest("http://localhost/api/account/email/confirm", {
    method: "POST",
    body: JSON.stringify(body),
    headers: { "content-type": "application/json", ...(cookie ? { cookie } : {}) },
  });
}

describe("POST /api/account/email/confirm", () => {
  afterEach(() => {
    global.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  it("forwards the token and email as a POST body without requiring a session", async () => {
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "email_changed" }), { status: 200 }),
    );

    const response = await CONFIRM(confirmRequest({ token: "tok-1", email: "new@example.de" }));

    expect(response.status).toBe(200);
    const [calledUrl, init] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(calledUrl).toBe("http://accounts.internal/v1/accounts/email/confirm");
    expect(init.method).toBe("POST");
    expect(init.headers.Authorization).toBeUndefined();
    expect(JSON.parse(init.body)).toEqual({ token: "tok-1", email: "new@example.de" });
  });

  it("passes an account session on, so that it survives the change", async () => {
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "email_changed" }), { status: 200 }),
    );

    await CONFIRM(
      confirmRequest({ token: "tok-1", email: "new@example.de" }, "normly_account_session=acct-tok"),
    );

    const [, init] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(init.headers.Authorization).toBe("Bearer acct-tok");
  });

  it("passes through a 400 for an invalid token", async () => {
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "invalid or expired token" }), { status: 400 }),
    );

    const response = await CONFIRM(confirmRequest({ token: "bad", email: "new@example.de" }));

    expect(response.status).toBe(400);
  });
});

describe("POST /api/account/email/revert", () => {
  afterEach(() => {
    global.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  it("forwards only the token and relays the status", async () => {
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "an account already exists for this email" }), {
        status: 409,
      }),
    );

    const request = new NextRequest("http://localhost/api/account/email/revert", {
      method: "POST", body: JSON.stringify({ token: "rev-1", extra: "ignored" }),
      headers: { "content-type": "application/json" },
    });
    const response = await REVERT(request);

    expect(response.status).toBe(409);
    const [url, init] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(url).toBe("http://accounts.internal/v1/accounts/email/revert");
    expect(JSON.parse(init.body)).toEqual({ token: "rev-1" });
  });
});
