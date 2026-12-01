// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

// REQ-SEC-011: every page works under the Content-Security-Policy, and the
// security headers are sent. Needs the running stack like the other specs;
// the admin page also needs E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD.

import { test, expect, type Page } from "@playwright/test";

const ADMIN_EMAIL = process.env.E2E_ADMIN_EMAIL;
const ADMIN_PASSWORD = process.env.E2E_ADMIN_PASSWORD;

// The token pages render their "invalid link" state without a real token,
// which still runs all of their scripts.
const PUBLIC_PAGES = [
  "/", "/search", "/login", "/signup", "/verify-email?token=x", "/reset-password?token=x",
  "/magic-link?token=x", "/invitation?token=x", "/confirm-email-change?token=x",
  "/revert-email-change?token=x",
];

// Collects every CSP violation the browser reports, from the first script on.
async function watchViolations(page: Page): Promise<() => Promise<string[]>> {
  const consoleViolations: string[] = [];
  page.on("console", (message) => {
    if (/Content.Security.Policy/i.test(message.text())) consoleViolations.push(message.text());
  });
  await page.addInitScript(() => {
    const seen: string[] = [];
    (window as unknown as { __cspViolations: string[] }).__cspViolations = seen;
    document.addEventListener("securitypolicyviolation", (event) => {
      seen.push(`${event.violatedDirective} ${event.blockedURI}`);
    });
  });
  return async () => [
    ...consoleViolations,
    ...await page.evaluate(
      () => (window as unknown as { __cspViolations?: string[] }).__cspViolations ?? [],
    ),
  ];
}

async function documentPath(page: Page): Promise<string> {
  const response = await page.request.get("/api/documents/search?jurisdiction=DE&q=Vorschrift");
  const body = await response.json();
  return `/documents/${body.results[0].best_match.id}`;
}

test("pages carry the security headers and no framework banner", async ({ page }) => {
  const response = await page.goto("/");
  const headers = response!.headers();

  expect(headers["content-security-policy"]).toMatch(/script-src 'self' 'nonce-[^']+' 'strict-dynamic'/);
  expect(headers["content-security-policy"]).toContain("frame-ancestors 'none'");
  expect(headers["x-content-type-options"]).toBe("nosniff");
  expect(headers["x-frame-options"]).toBe("DENY");
  expect(headers["referrer-policy"]).toBe("strict-origin-when-cross-origin");
  expect(headers["permissions-policy"]).toContain("camera=()");
  expect(headers["x-powered-by"]).toBeUndefined();
});

test("a page with a one-time token keeps its own referrer policy", async ({ page }) => {
  const response = await page.goto("/reset-password?token=x");
  expect(response!.headers()["referrer-policy"]).toBe("no-referrer");
});

test("account API answers are not stored", async ({ request }) => {
  const response = await request.get("/api/auth/session");
  expect(response.headers()["cache-control"]).toBe("no-store");
});

test("no page breaks the CSP, the theme switch included", async ({ page }) => {
  test.setTimeout(120_000); // eleven pages
  const violations = await watchViolations(page);
  for (const path of [...PUBLIC_PAGES, await documentPath(page)]) {
    await page.goto(path);
    // Not "networkidle": the app keeps a connection open on some pages.
    await page.waitForLoadState("load");
    await page.waitForTimeout(1_000); // hydration and late script loads
    expect(await violations(), path).toEqual([]);
  }

  await page.goto("/");
  await page.waitForLoadState("load");
  const before = await page.locator("html").getAttribute("class");
  await page.getByRole("button", { name: "Farbschema umschalten" }).first().click();
  await expect(page.locator("html")).not.toHaveAttribute("class", before ?? "");
  expect(await violations()).toEqual([]);
});

test("the administration page works under the CSP", async ({ page }) => {
  test.skip(!ADMIN_EMAIL || !ADMIN_PASSWORD, "set E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD");
  const violations = await watchViolations(page);
  await page.goto("/login");
  await page.getByLabel("E-Mail-Adresse").fill(ADMIN_EMAIL!);
  await page.getByLabel("Passwort").fill(ADMIN_PASSWORD!);
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL("http://localhost:3000/");

  await page.goto("/admin/users");
  await page.waitForLoadState("load");
  await expect(page.getByRole("heading").first()).toBeVisible();
  expect(await violations()).toEqual([]);
});
