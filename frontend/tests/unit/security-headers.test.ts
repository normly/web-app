// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { describe, expect, it } from "vitest";
import { contentSecurityPolicy, createNonce, noStoreApplies } from "@/lib/security-headers";

function directives(policy: string): Map<string, string[]> {
  return new Map(
    policy.split(";").map((d) => d.trim()).filter(Boolean)
      .map((d) => { const [name, ...values] = d.split(/\s+/); return [name, values]; }),
  );
}

describe("contentSecurityPolicy", () => {
  it("allows scripts only through the nonce and forbids framing", () => {
    const csp = directives(contentSecurityPolicy("abc123", { dev: false }));
    expect(csp.get("script-src")).toEqual(["'self'", "'nonce-abc123'", "'strict-dynamic'"]);
    expect(csp.get("frame-ancestors")).toEqual(["'none'"]);
    expect(csp.get("object-src")).toEqual(["'none'"]);
    expect(csp.get("base-uri")).toEqual(["'self'"]);
    expect(csp.get("form-action")).toEqual(["'self'"]);
    expect(csp.get("connect-src")).toEqual(["'self'"]);
    // 'strict-dynamic' makes browsers ignore 'self' for scripts, so the
    // service worker needs its own directive.
    expect(csp.get("worker-src")).toEqual(["'self'"]);
    expect(csp.has("upgrade-insecure-requests")).toBe(false);
  });

  it("allows eval only in development", () => {
    expect(directives(contentSecurityPolicy("n", { dev: true })).get("script-src"))
      .toContain("'unsafe-eval'");
    expect(directives(contentSecurityPolicy("n", { dev: false })).get("script-src"))
      .not.toContain("'unsafe-eval'");
  });

  it("upgrades insecure requests only for an https instance", () => {
    const https = contentSecurityPolicy("n", { dev: false, publicBaseUrl: "https://normly.example" });
    const http = contentSecurityPolicy("n", { dev: false, publicBaseUrl: "http://localhost:3000" });
    expect(directives(https).has("upgrade-insecure-requests")).toBe(true);
    expect(directives(http).has("upgrade-insecure-requests")).toBe(false);
  });

  it("allows images from the origin of an absolute logo URL only", () => {
    const external = contentSecurityPolicy("n", { dev: false, logoPath: "https://cdn.example/x/logo.svg" });
    const local = contentSecurityPolicy("n", { dev: false, logoPath: "/logo.svg" });
    const broken = contentSecurityPolicy("n", { dev: false, logoPath: "not a url://" });
    const schemeless = contentSecurityPolicy("n", { dev: false, logoPath: "//cdn.example/logo.svg" });
    expect(directives(schemeless).get("img-src")).toEqual(["'self'", "data:", "blob:", "https://cdn.example"]);
    expect(directives(external).get("img-src")).toEqual(["'self'", "data:", "blob:", "https://cdn.example"]);
    expect(directives(local).get("img-src")).toEqual(["'self'", "data:", "blob:"]);
    expect(directives(broken).get("img-src")).toEqual(["'self'", "data:", "blob:"]);
  });
});

describe("createNonce", () => {
  it("returns a fresh base64 value each time", () => {
    const a = createNonce();
    expect(a).toMatch(/^[A-Za-z0-9+/]{22}==$/);
    expect(createNonce()).not.toBe(a);
  });
});

describe("noStoreApplies", () => {
  it("covers the account, admin and auth API routes only", () => {
    for (const path of ["/api/account/profile", "/api/admin/users", "/api/auth/session"]) {
      expect(noStoreApplies(path, "GET")).toBe(true);
    }
    for (const path of ["/api/chat", "/api/chat/sessions", "/api/chat/current"]) {
      expect(noStoreApplies(path, "GET")).toBe(true);
    }
    for (const path of ["/api/documents/search", "/search", "/api/accounting", "/api/chatter"]) {
      expect(noStoreApplies(path, "GET")).toBe(false);
    }
  });

  it("leaves the avatar image to its own revalidation rule", () => {
    // private, max-age=0, must-revalidate with an ETag: the browser keeps the
    // image and asks each time whether it changed.
    expect(noStoreApplies("/api/account/avatar", "GET")).toBe(false);
    expect(noStoreApplies("/api/account/avatar", "POST")).toBe(true);
    expect(noStoreApplies("/api/account/avatar", "DELETE")).toBe(true);
  });
});
