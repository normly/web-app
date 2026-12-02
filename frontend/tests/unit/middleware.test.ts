// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { describe, expect, it } from "vitest";
import { NextRequest } from "next/server";
import { middleware } from "@/middleware";

describe("middleware", () => {
  it("sets normly_anon_id when the cookie is missing", () => {
    const request = new NextRequest("http://localhost/");
    const response = middleware(request);
    const cookie = response.cookies.get("normly_anon_id");
    expect(cookie?.value).toBeTruthy();
    expect(cookie?.httpOnly).toBe(true);
  });

  it("leaves an existing normly_anon_id untouched", () => {
    const request = new NextRequest("http://localhost/", {
      headers: { cookie: "normly_anon_id=existing-value" },
    });
    const response = middleware(request);
    expect(response.cookies.get("normly_anon_id")).toBeUndefined();
  });

  it("sends /admin/* without an account session to /login", () => {
    const response = middleware(new NextRequest("http://localhost/admin/users"));
    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("http://localhost/login");
  });

  it("lets /admin/* through with an account session cookie", () => {
    const response = middleware(new NextRequest("http://localhost/admin/users", {
      headers: { cookie: "normly_account_session=tok" },
    }));
    expect(response.headers.get("location")).toBeNull();
  });

  it("sends a CSP with a fresh nonce and hands the nonce to the page render", () => {
    const first = middleware(new NextRequest("http://localhost/search"));
    const second = middleware(new NextRequest("http://localhost/search"));
    const nonceOf = (csp: string | null) => csp?.match(/'nonce-([^']+)'/)?.[1];

    const csp = first.headers.get("Content-Security-Policy");
    const nonce = nonceOf(csp);
    expect(nonce).toBeTruthy();
    expect(csp).toContain("frame-ancestors 'none'");
    expect(nonceOf(second.headers.get("Content-Security-Policy"))).not.toBe(nonce);
    // Next.js reads the request's CSP to put the nonce on its own scripts.
    expect(first.headers.get("x-middleware-request-content-security-policy")).toBe(csp);
    expect(first.headers.get("x-middleware-request-x-nonce")).toBe(nonce);
  });

  it("marks account, admin and auth API responses as not to be stored", () => {
    for (const path of ["/api/account/profile", "/api/admin/users", "/api/auth/session"]) {
      expect(middleware(new NextRequest(`http://localhost${path}`)).headers.get("Cache-Control"))
        .toBe("no-store");
    }
    expect(middleware(new NextRequest("http://localhost/api/documents/search")).headers.get("Cache-Control"))
      .toBeNull();
    expect(middleware(new NextRequest("http://localhost/api/account/avatar")).headers.get("Cache-Control"))
      .toBeNull();
  });

  it("puts the CSP on refusals and redirects too", () => {
    const redirect = middleware(new NextRequest("http://localhost/admin/users"));
    expect(redirect.headers.get("Content-Security-Policy")).toContain("frame-ancestors 'none'");
  });
});
