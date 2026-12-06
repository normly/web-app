// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { readdirSync, readFileSync, statSync } from "fs";
import path from "path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest, NextResponse } from "next/server";
import { readJson } from "@/lib/read-json";

type Handler = (request: NextRequest) => Promise<NextResponse>;

// Every BFF route that reads a JSON body. A malformed body is the client's
// mistake and answers 400 before anything reaches a backend.
const ROUTES: Array<[string, string, () => Promise<Record<string, unknown>>]> = [
  ["/api/account/delete", "POST", () => import("@/app/api/account/delete/route")],
  ["/api/account/email", "POST", () => import("@/app/api/account/email/route")],
  ["/api/account/email/confirm", "POST", () => import("@/app/api/account/email/confirm/route")],
  ["/api/account/email/revert", "POST", () => import("@/app/api/account/email/revert/route")],
  ["/api/account/locale", "PUT", () => import("@/app/api/account/locale/route")],
  ["/api/account/password", "POST", () => import("@/app/api/account/password/route")],
  ["/api/account/profile", "PATCH", () => import("@/app/api/account/profile/route")],
  ["/api/account/watchlist", "POST", () => import("@/app/api/account/watchlist/route")],
  ["/api/auth/invitation/accept", "POST", () => import("@/app/api/auth/invitation/accept/route")],
  ["/api/auth/login", "POST", () => import("@/app/api/auth/login/route")],
  ["/api/auth/magic-link/confirm", "POST", () => import("@/app/api/auth/magic-link/confirm/route")],
  ["/api/auth/magic-link/request", "POST", () => import("@/app/api/auth/magic-link/request/route")],
  ["/api/auth/password-reset/confirm", "POST", () => import("@/app/api/auth/password-reset/confirm/route")],
  ["/api/auth/password-reset/request", "POST", () => import("@/app/api/auth/password-reset/request/route")],
  ["/api/auth/register", "POST", () => import("@/app/api/auth/register/route")],
  ["/api/auth/verify-email", "POST", () => import("@/app/api/auth/verify-email/route")],
  ["/api/auth/verify-email/resend", "POST", () => import("@/app/api/auth/verify-email/resend/route")],
  ["/api/chat", "POST", () => import("@/app/api/chat/route")],
];

const MALFORMED_BODIES = ["{bad", "", "null", "[]", '"text"', "42"];

const originalFetch = global.fetch;

describe("BFF routes with a JSON body", () => {
  beforeEach(() => {
    vi.stubEnv("NORMLY_ACCOUNTS_BASE_URL", "http://accounts.internal");
    vi.stubEnv("NORMLY_CHAT_BASE_URL", "http://chat.internal");
    global.fetch = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
  });
  afterEach(() => {
    global.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  for (const [routePath, method, load] of ROUTES) {
    for (const body of MALFORMED_BODIES) {
      it(`${method} ${routePath} answers 400 for the body ${JSON.stringify(body)}`, async () => {
        const handler = (await load())[method] as Handler;
        const request = new NextRequest(`http://localhost${routePath}`, {
          method,
          body,
          headers: {
            "content-type": "application/json",
            // Past the session check, so the body is actually read.
            cookie: "normly_account_session=session-token",
          },
        });
        const response = await handler(request);
        expect(response.status).toBe(400);
        expect(await response.json()).toEqual({ detail: "invalid_json" });
        expect(global.fetch).not.toHaveBeenCalled();
      });
    }
  }
});

describe("readJson", () => {
  it("returns a JSON object", async () => {
    const request = new NextRequest("http://localhost/api/x", {
      method: "POST",
      body: JSON.stringify({ token: "t" }),
    });
    const result = await readJson(request);
    expect(result).toEqual({ ok: true, body: { token: "t" } });
  });
});

function routeFiles(directory: string): string[] {
  return readdirSync(directory).flatMap((name) => {
    const full = path.join(directory, name);
    if (statSync(full).isDirectory()) return routeFiles(full);
    return name === "route.ts" ? [full] : [];
  });
}

describe("route handlers", () => {
  it("read JSON bodies only through readJson", () => {
    const apiDirectory = path.resolve(__dirname, "../../src/app/api");
    const offenders = routeFiles(apiDirectory).filter((file) =>
      /\brequest\.json\(\)/.test(readFileSync(file, "utf8")),
    );
    expect(offenders.map((file) => path.relative(apiDirectory, file))).toEqual([]);
  });
});
