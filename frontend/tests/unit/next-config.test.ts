// frontend/tests/unit/next-config.test.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { describe, expect, it } from "vitest";
import nextConfig, { TOKEN_PAGES } from "../../next.config";

type Rule = { source: string; headers: { key: string; value: string }[] };

// Next.js applies every matching rule in order; for one header key the last
// matching rule wins.
function headersFor(rules: Rule[], path: string): Map<string, string> {
  const result = new Map<string, string>();
  for (const rule of rules) {
    const matches = rule.source === "/:path*" || rule.source === path;
    if (matches) for (const h of rule.headers) result.set(h.key, h.value);
  }
  return result;
}

describe("next config headers", () => {
  it("does not announce the framework", () => {
    expect(nextConfig.poweredByHeader).toBe(false);
  });

  it("sends the security headers on every route", async () => {
    const headers = headersFor((await nextConfig.headers!()) as Rule[], "/search");
    expect(headers.get("X-Content-Type-Options")).toBe("nosniff");
    expect(headers.get("X-Frame-Options")).toBe("DENY");
    expect(headers.get("Referrer-Policy")).toBe("strict-origin-when-cross-origin");
    expect(headers.get("Permissions-Policy")).toContain("camera=()");
    expect(headers.get("Permissions-Policy")).toContain("geolocation=()");
  });

  it("sends no Referer from pages that carry a one-time token", async () => {
    const rules = (await nextConfig.headers!()) as Rule[];
    expect(TOKEN_PAGES.slice().sort()).toEqual([
      "/confirm-email-change", "/invitation", "/magic-link", "/reset-password",
      "/revert-email-change", "/verify-email",
    ]);
    for (const page of TOKEN_PAGES) {
      const headers = headersFor(rules, page);
      expect(headers.get("Referrer-Policy")).toBe("no-referrer");
      expect(headers.get("X-Content-Type-Options")).toBe("nosniff");
    }
  });
});
