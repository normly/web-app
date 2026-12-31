// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { afterEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { POST } from "@/app/api/auth/magic-link/confirm/route";

const originalFetch = global.fetch;

function confirmRequest(): NextRequest {
  return new NextRequest("http://localhost/api/auth/magic-link/confirm", {
    method: "POST",
    body: JSON.stringify({ token: "link-token" }),
    headers: { "content-type": "application/json" },
  });
}

describe("POST /api/auth/magic-link/confirm", () => {
  afterEach(() => {
    global.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  it("sets the session cookie and keeps the token out of the body", async () => {
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ session_token: "link-session", account: { id: "1" } }), {
        status: 200,
      }),
    );
    const response = await POST(confirmRequest());
    expect(response.status).toBe(200);
    expect(response.cookies.get("normly_account_session")?.value).toBe("link-session");
    expect(await response.json()).toEqual({ account: { id: "1" } });
    const [url] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(url).toBe("http://accounts.internal/v1/accounts/magic-link/confirm");
  });

  it("passes errors through without a cookie", async () => {
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "invalid or expired token" }), { status: 400 }),
    );
    const response = await POST(confirmRequest());
    expect(response.status).toBe(400);
    expect(response.cookies.get("normly_account_session")).toBeUndefined();
    expect(await response.json()).toEqual({ detail: "invalid or expired token" });
  });
});
