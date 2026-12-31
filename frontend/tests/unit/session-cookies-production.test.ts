// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

// In production the session cookies carry the __Host- prefix and
// SameSite=Strict. Browsers drop a __Host- cookie (including the expired one
// that clears it) unless it is Secure, has Path=/ and no Domain, so every
// place that sets or clears one is checked here with the exact attributes.

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest, NextResponse } from "next/server";
import {
  applySessionCookies,
  clearAccountSessionCookie,
  clearChatSessionCookie,
  readSessionCookies,
} from "@/lib/session-cookies";
import { middleware } from "@/middleware";
import { POST as logout } from "@/app/api/auth/logout/route";
import { GET as session } from "@/app/api/auth/session/route";
import { POST as deleteAccount } from "@/app/api/account/delete/route";
import { POST as newChatSession } from "@/app/api/chat/new-session/route";

const ACCOUNT = "__Host-normly_account_session";
const CHAT = "__Host-normly_session";
const originalFetch = global.fetch;

function setCookieFor(response: NextResponse, name: string): string {
  const line = response.headers.getSetCookie().find((c) => c.startsWith(`${name}=`));
  expect(line, `Set-Cookie for ${name}`).toBeDefined();
  return line as string;
}

function expectHostCookie(line: string): void {
  expect(line).toMatch(/; Secure/i);
  expect(line).toMatch(/; Path=\//i);
  expect(line).not.toMatch(/; Domain=/i);
  expect(line).toMatch(/; HttpOnly/i);
  expect(line).toMatch(/; SameSite=Strict/i);
}

function expectCleared(response: NextResponse, name: string): void {
  const line = setCookieFor(response, name);
  expect(line.startsWith(`${name}=;`)).toBe(true);
  expect(line).toMatch(/Max-Age=0|Expires=Thu, 01 Jan 1970/i);
  expectHostCookie(line);
}

describe("session cookies in production", () => {
  beforeEach(() => {
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("NORMLY_PUBLIC_BASE_URL", "https://app.example.org");
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
  });
  afterEach(() => {
    global.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  it("sets both session cookies with the __Host- prefix and SameSite=Strict", () => {
    const response = NextResponse.json({ ok: true });
    applySessionCookies(response, { chatSessionToken: "c", accountSessionToken: "a" });
    expectHostCookie(setCookieFor(response, ACCOUNT));
    expectHostCookie(setCookieFor(response, CHAT));
    expect(response.cookies.get("normly_account_session")).toBeUndefined();
  });

  it("reads only the prefixed names", () => {
    const request = new NextRequest("https://app.example.org/api/chat", {
      headers: { cookie: `${CHAT}=c; ${ACCOUNT}=a` },
    });
    expect(readSessionCookies(request)).toEqual({ chatSessionToken: "c", accountSessionToken: "a" });
  });

  it("ignores cookies under the unprefixed names", () => {
    const request = new NextRequest("https://app.example.org/api/chat", {
      headers: { cookie: "normly_session=c; normly_account_session=a" },
    });
    expect(readSessionCookies(request)).toEqual({ chatSessionToken: null, accountSessionToken: null });
  });

  it("clears both cookies with attributes the browser accepts", () => {
    const response = NextResponse.json({ ok: true });
    clearAccountSessionCookie(response);
    clearChatSessionCookie(response);
    expectCleared(response, ACCOUNT);
    expectCleared(response, CHAT);
  });

  it("logout clears the prefixed account cookie", async () => {
    global.fetch = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
    const response = await logout(new NextRequest("https://app.example.org/api/auth/logout", {
      method: "POST", headers: { cookie: `${ACCOUNT}=a` },
    }));
    expectCleared(response, ACCOUNT);
  });

  it("the session check clears a rejected prefixed cookie", async () => {
    global.fetch = vi.fn().mockResolvedValue(new Response(null, { status: 401 }));
    const response = await session(new NextRequest("https://app.example.org/api/auth/session", {
      headers: { cookie: `${ACCOUNT}=expired` },
    }));
    expectCleared(response, ACCOUNT);
  });

  it("account deletion clears the prefixed account cookie", async () => {
    global.fetch = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
    const response = await deleteAccount(new NextRequest("https://app.example.org/api/account/delete", {
      method: "POST",
      headers: { cookie: `${ACCOUNT}=a`, "content-type": "application/json" },
      body: JSON.stringify({ confirm_email: "a@example.org" }),
    }));
    expectCleared(response, ACCOUNT);
  });

  it("a new chat clears the prefixed chat cookie", async () => {
    expectCleared(await newChatSession(), CHAT);
  });

  describe("middleware", () => {
    it("expires leftover unprefixed session cookies", () => {
      const response = middleware(new NextRequest("https://app.example.org/", {
        headers: { cookie: "normly_account_session=old; normly_session=old; normly_anon_id=x" },
      }));
      for (const name of ["normly_account_session", "normly_session"]) {
        const line = setCookieFor(response, name);
        expect(line.startsWith(`${name}=;`)).toBe(true);
        expect(line).toMatch(/; Path=\//i);
      }
    });

    it("leaves requests without leftover cookies alone", () => {
      const response = middleware(new NextRequest("https://app.example.org/", {
        headers: { cookie: `${ACCOUNT}=a; normly_anon_id=x` },
      }));
      expect(response.headers.getSetCookie()).toEqual([]);
    });

    it("lets /admin through with the prefixed session cookie", () => {
      const response = middleware(new NextRequest("https://app.example.org/admin/users", {
        headers: { cookie: `${ACCOUNT}=a` },
      }));
      expect(response.headers.get("location")).toBeNull();
    });

    it("sends /admin with only an unprefixed cookie to /login", () => {
      const response = middleware(new NextRequest("https://app.example.org/admin/users", {
        headers: { cookie: "normly_account_session=old" },
      }));
      expect(response.status).toBe(307);
    });
  });
});

describe("session cookies outside production", () => {
  it("keep the unprefixed names and SameSite=Strict", () => {
    const response = NextResponse.json({ ok: true });
    applySessionCookies(response, { accountSessionToken: "a" });
    const cookie = response.cookies.get("normly_account_session");
    expect(cookie?.value).toBe("a");
    expect(cookie?.sameSite).toBe("strict");
  });
});
