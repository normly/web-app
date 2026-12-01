// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

// Google sign-in through the BFF (REQ-SEC-009): the login route binds the
// flow to the starting browser with an HttpOnly cookie on the app's own
// origin, and the callback only proceeds with that cookie. accounts/ is
// reached server-side only; the browser never sees its internal host.

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest, NextResponse } from "next/server";
import { GET as googleLogin } from "@/app/api/auth/google/login/route";
import { GET as googleCallback } from "@/app/api/auth/google/callback/route";

const PUBLIC = "https://app.example.org";
// What Next.js sees behind the reverse proxy.
const INTERNAL = "http://0.0.0.0:3000";
const BINDING = "x".repeat(43);
const originalFetch = global.fetch;

function setCookieFor(response: NextResponse, name: string): string | undefined {
  return response.headers.getSetCookie().find((c) => c.startsWith(`${name}=`));
}

function callbackRequest(query: string, cookie?: string): NextRequest {
  return new NextRequest(`${INTERNAL}/api/auth/google/callback?${query}`, {
    headers: cookie ? { cookie } : {},
  });
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

describe("Google sign-in routes", () => {
  beforeEach(() => {
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
    vi.stubEnv("NORMLY_PUBLIC_BASE_URL", PUBLIC);
  });

  afterEach(() => {
    global.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  describe("login", () => {
    it("binds the flow to this browser and sends it straight to Google", async () => {
      const fetchMock = vi.fn().mockResolvedValue(
        jsonResponse({ authorization_url: "https://accounts.google.com/o/oauth2/v2/auth?x=1" }),
      );
      global.fetch = fetchMock;

      const response = await googleLogin();

      expect(response.headers.get("location"))
        .toBe("https://accounts.google.com/o/oauth2/v2/auth?x=1");
      expect(response.headers.get("location")).not.toContain("accounts.internal");

      const [url, init] = fetchMock.mock.calls[0];
      expect(url).toBe("http://accounts.internal/v1/accounts/google/login");
      expect(init.method).toBe("POST");
      const sent = JSON.parse(init.body).binding as string;
      expect(sent.length).toBeGreaterThanOrEqual(32);

      const cookie = setCookieFor(response, "normly_oauth_binding");
      expect(cookie).toBeDefined();
      expect(cookie).toContain(`normly_oauth_binding=${sent};`);
      expect(cookie).toMatch(/; HttpOnly/i);
      // Lax, not Strict: Google's redirect back is a cross-site navigation.
      expect(cookie).toMatch(/; SameSite=Lax/i);
      expect(cookie).toMatch(/; Max-Age=600/i);
      expect(cookie).toMatch(/; Path=\//i);
    });

    it("uses a fresh binding for every sign-in", async () => {
      const fetchMock = vi.fn().mockImplementation(async () =>
        jsonResponse({ authorization_url: "https://accounts.google.com/auth" }));
      global.fetch = fetchMock;

      await googleLogin();
      await googleLogin();

      const bindings = fetchMock.mock.calls.map(([, init]) => JSON.parse(init.body).binding);
      expect(bindings[0]).not.toBe(bindings[1]);
    });

    it("sends the browser back to the app when accounts cannot start the flow", async () => {
      global.fetch = vi.fn().mockResolvedValue(jsonResponse({ detail: "boom" }, 500));

      const response = await googleLogin();

      expect(response.headers.get("location")).toBe(`${PUBLIC}/?auth_error=1`);
      expect(setCookieFor(response, "normly_oauth_binding")).toBeUndefined();
    });
  });

  describe("callback", () => {
    it("refuses a callback without the binding cookie and never asks accounts", async () => {
      const fetchMock = vi.fn();
      global.fetch = fetchMock;

      const response = await googleCallback(callbackRequest("code=c&state=s"));

      expect(fetchMock).not.toHaveBeenCalled();
      expect(response.headers.get("location")).toBe(`${PUBLIC}/?auth_error=1`);
      expect(setCookieFor(response, "normly_account_session")).toBeUndefined();
    });

    it("forwards the binding and signs in on success, at the public address", async () => {
      const fetchMock = vi.fn().mockResolvedValue(
        jsonResponse({ session_token: "acct-tok", account: { id: "1" } }),
      );
      global.fetch = fetchMock;

      const response = await googleCallback(
        callbackRequest("code=c&state=s", `normly_oauth_binding=${BINDING}`),
      );

      const [url, init] = fetchMock.mock.calls[0];
      expect(url).toBe("http://accounts.internal/v1/accounts/google/callback");
      expect(init.method).toBe("POST");
      expect(JSON.parse(init.body)).toEqual({
        code: "c", state: "s", binding: BINDING, locale: "de",
      });
      expect(response.headers.get("location")).toBe(`${PUBLIC}/`);
      expect(setCookieFor(response, "normly_account_session")).toContain("acct-tok");
      expect(setCookieFor(response, "normly_oauth_binding")).toMatch(/^normly_oauth_binding=;.*Max-Age=0/i);
    });

    it("signs nobody in when accounts refuses the binding, and drops the cookie", async () => {
      global.fetch = vi.fn().mockResolvedValue(
        jsonResponse({ detail: "Google OAuth state mismatch" }, 400),
      );

      const response = await googleCallback(
        callbackRequest("code=c&state=s", `normly_oauth_binding=${BINDING}`),
      );

      expect(response.headers.get("location")).toBe(`${PUBLIC}/?auth_error=1`);
      expect(setCookieFor(response, "normly_account_session")).toBeUndefined();
      expect(setCookieFor(response, "normly_oauth_binding")).toMatch(/Max-Age=0/i);
    });

    it("sends a blocked account to the login page with a blocked hint", async () => {
      global.fetch = vi.fn().mockResolvedValue(jsonResponse({ detail: "account_blocked" }, 403));

      const response = await googleCallback(
        callbackRequest("code=c&state=s", `normly_oauth_binding=${BINDING}`),
      );

      expect(response.headers.get("location")).toBe(`${PUBLIC}/login?auth_error=blocked`);
    });

    it("forwards a cancelled consent as an error, not a code", async () => {
      const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ detail: "cancelled" }, 400));
      global.fetch = fetchMock;

      await googleCallback(
        callbackRequest("state=s&error=access_denied", `normly_oauth_binding=${BINDING}`),
      );

      expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
        state: "s", error: "access_denied", binding: BINDING, locale: "de",
      });
    });
  });

  describe("in production", () => {
    const NAME = "__Host-normly_oauth_binding";

    beforeEach(() => {
      vi.stubEnv("NODE_ENV", "production");
    });

    it("sets the binding cookie with the __Host- prefix", async () => {
      global.fetch = vi.fn().mockResolvedValue(
        jsonResponse({ authorization_url: "https://accounts.google.com/auth" }),
      );

      const cookie = setCookieFor(await googleLogin(), NAME);

      expect(cookie).toBeDefined();
      expect(cookie).toMatch(/; Secure/i);
      expect(cookie).toMatch(/; Path=\//i);
      expect(cookie).not.toMatch(/; Domain=/i);
      expect(cookie).toMatch(/; SameSite=Lax/i);
    });

    it("reads and clears only the prefixed cookie", async () => {
      const fetchMock = vi.fn().mockResolvedValue(
        jsonResponse({ session_token: "acct-tok", account: { id: "1" } }),
      );
      global.fetch = fetchMock;

      const unprefixed = await googleCallback(
        callbackRequest("code=c&state=s", `normly_oauth_binding=${BINDING}`),
      );
      expect(fetchMock).not.toHaveBeenCalled();
      expect(unprefixed.headers.get("location")).toBe(`${PUBLIC}/?auth_error=1`);

      const response = await googleCallback(
        callbackRequest("code=c&state=s", `${NAME}=${BINDING}`),
      );
      const cleared = setCookieFor(response, NAME);
      expect(cleared).toMatch(/Max-Age=0/i);
      expect(cleared).toMatch(/; Secure/i);
      expect(cleared).toMatch(/; Path=\//i);
    });

    it("refuses to redirect anywhere without a public base URL", async () => {
      vi.stubEnv("NORMLY_PUBLIC_BASE_URL", "");
      global.fetch = vi.fn();

      const response = await googleCallback(
        callbackRequest("code=c&state=s", `${NAME}=${BINDING}`),
      );

      expect(response.status).toBe(500);
      expect(response.headers.get("location")).toBeNull();
    });
  });
});
