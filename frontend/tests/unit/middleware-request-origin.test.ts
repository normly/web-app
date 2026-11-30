// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { middleware } from "@/middleware";

const PUBLIC_ORIGIN = "https://app.example.org";

function request(
  path: string,
  init: { method?: string; headers?: Record<string, string>; body?: BodyInit } = {},
): NextRequest {
  // The URL the server sees behind the reverse proxy is internal; the check
  // must compare against the configured public origin, not against it.
  return new NextRequest(`http://frontend:3000${path}`, init);
}

const sameOrigin = { origin: PUBLIC_ORIGIN };
const json = { "content-type": "application/json" };

describe("middleware: cross-site protection for mutating /api routes", () => {
  beforeEach(() => {
    vi.stubEnv("NORMLY_PUBLIC_BASE_URL", PUBLIC_ORIGIN);
  });
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  describe("origin check", () => {
    it("refuses a cross-site text/plain sign-in without any session cookie", async () => {
      const response = middleware(request("/api/auth/login", {
        method: "POST",
        headers: { origin: "http://localhost:9999", "content-type": "text/plain" },
        body: '{"email":"a@example.org","password":"x","pad":"="}',
      }));
      expect(response.status).toBe(403);
      expect(await response.json()).toEqual({ detail: "cross-site request refused" });
    });

    it("refuses a sign-out marked cross-site by the browser", () => {
      const response = middleware(request("/api/auth/logout", {
        method: "POST",
        headers: { "sec-fetch-site": "cross-site", origin: "http://localhost:9999" },
      }));
      expect(response.status).toBe(403);
    });

    it("refuses a same-site request from another origin", () => {
      const response = middleware(request("/api/account/password", {
        method: "POST",
        headers: { "sec-fetch-site": "same-site", origin: "https://other.example.org", ...json },
        body: "{}",
      }));
      expect(response.status).toBe(403);
    });

    it("prefers Sec-Fetch-Site over a matching Origin", () => {
      const response = middleware(request("/api/auth/register", {
        method: "POST",
        headers: { "sec-fetch-site": "cross-site", ...sameOrigin, ...json },
        body: "{}",
      }));
      expect(response.status).toBe(403);
    });

    it("refuses a foreign Origin on the admin proxy", () => {
      const response = middleware(request("/api/admin/accounts/1/block", {
        method: "POST",
        headers: { origin: "https://evil.example", cookie: "normly_account_session=tok", ...json },
        body: "{}",
      }));
      expect(response.status).toBe(403);
    });

    it("refuses Origin: null", () => {
      const response = middleware(request("/api/auth/logout", {
        method: "POST", headers: { origin: "null" },
      }));
      expect(response.status).toBe(403);
    });

    it("refuses a mutation that names no origin at all", () => {
      const response = middleware(request("/api/account/sessions/abc", { method: "DELETE" }));
      expect(response.status).toBe(403);
    });

    it("refuses a foreign Referer when Origin is missing", () => {
      const response = middleware(request("/api/auth/logout", {
        method: "POST", headers: { referer: "https://evil.example/page" },
      }));
      expect(response.status).toBe(403);
    });

    it("accepts Sec-Fetch-Site: same-origin", () => {
      const response = middleware(request("/api/auth/login", {
        method: "POST",
        headers: { "sec-fetch-site": "same-origin", ...json },
        body: "{}",
      }));
      expect(response.status).toBe(200);
    });

    it("accepts the configured Origin without Sec-Fetch-Site", () => {
      for (const method of ["POST", "PUT", "PATCH", "DELETE"]) {
        const response = middleware(request("/api/account/locale", {
          method, headers: { ...sameOrigin, ...json }, body: "{}",
        }));
        expect(response.status, method).toBe(200);
      }
    });

    it("falls back to the Referer's origin when Origin is missing", () => {
      const response = middleware(request("/api/auth/logout", {
        method: "POST", headers: { referer: `${PUBLIC_ORIGIN}/account` },
      }));
      expect(response.status).toBe(200);
    });

    it("ignores a path and trailing slash in the configured base URL", () => {
      vi.stubEnv("NORMLY_PUBLIC_BASE_URL", `${PUBLIC_ORIGIN}/`);
      const response = middleware(request("/api/auth/logout", {
        method: "POST", headers: sameOrigin,
      }));
      expect(response.status).toBe(200);
    });

    it("leaves GET requests alone", () => {
      const response = middleware(request("/api/auth/session", {
        headers: { origin: "https://evil.example", "sec-fetch-site": "cross-site" },
      }));
      expect(response.status).toBe(200);
    });

    it("leaves mutating requests outside /api alone", () => {
      const response = middleware(request("/login", {
        method: "POST", headers: { origin: "https://evil.example" },
      }));
      expect(response.status).toBe(200);
    });
  });

  describe("content type", () => {
    it("refuses a text/plain body from the same origin with 415", async () => {
      const response = middleware(request("/api/account/profile", {
        method: "PATCH",
        headers: { ...sameOrigin, "content-type": "text/plain" },
        body: '{"first_name":"x"}',
      }));
      expect(response.status).toBe(415);
      expect(await response.json()).toEqual({ detail: "unsupported media type" });
    });

    it("refuses a body without a content type", () => {
      const response = middleware(request("/api/account/profile", {
        method: "PATCH",
        headers: { ...sameOrigin, "content-length": "2" },
        // Bytes, not a string: a string body would get text/plain implicitly.
        body: new TextEncoder().encode("{}"),
      }));
      expect(response.status).toBe(415);
    });

    it("refuses form encodings on JSON routes", () => {
      for (const type of ["application/x-www-form-urlencoded", "multipart/form-data; boundary=x"]) {
        const response = middleware(request("/api/auth/login", {
          method: "POST", headers: { ...sameOrigin, "content-type": type }, body: "a=b",
        }));
        expect(response.status, type).toBe(415);
      }
    });

    it("accepts application/json with a charset parameter", () => {
      const response = middleware(request("/api/auth/login", {
        method: "POST",
        headers: { ...sameOrigin, "content-type": "Application/JSON; charset=utf-8" },
        body: "{}",
      }));
      expect(response.status).toBe(200);
    });

    it("accepts multipart/form-data on the avatar upload only", () => {
      const response = middleware(request("/api/account/avatar", {
        method: "POST",
        headers: { ...sameOrigin, "content-type": "multipart/form-data; boundary=x" },
        body: "--x--",
      }));
      expect(response.status).toBe(200);
    });

    it("refuses JSON on the avatar upload", () => {
      const response = middleware(request("/api/account/avatar", {
        method: "POST", headers: { ...sameOrigin, ...json }, body: "{}",
      }));
      expect(response.status).toBe(415);
    });

    it("accepts a mutation without a body or content type", () => {
      const response = middleware(request("/api/chat/new-session", {
        method: "POST", headers: sameOrigin,
      }));
      expect(response.status).toBe(200);
    });

    it("checks the origin before the content type", () => {
      const response = middleware(request("/api/account/profile", {
        method: "PATCH",
        headers: { origin: "https://evil.example", "content-type": "text/plain" },
        body: "{}",
      }));
      expect(response.status).toBe(403);
    });
  });

  describe("configuration", () => {
    it("falls back to http://localhost:3000 outside production", () => {
      vi.stubEnv("NORMLY_PUBLIC_BASE_URL", "");
      vi.stubEnv("NODE_ENV", "development");
      const response = middleware(request("/api/auth/logout", {
        method: "POST", headers: { origin: "http://localhost:3000" },
      }));
      expect(response.status).toBe(200);
    });

    it("answers 500 in production when the base URL is not set", async () => {
      vi.stubEnv("NORMLY_PUBLIC_BASE_URL", "");
      vi.stubEnv("NODE_ENV", "production");
      const error = vi.spyOn(console, "error").mockImplementation(() => {});
      const response = middleware(request("/api/auth/logout", {
        method: "POST", headers: { "sec-fetch-site": "same-origin" },
      }));
      expect(response.status).toBe(500);
      expect(error).toHaveBeenCalledWith(expect.stringContaining("NORMLY_PUBLIC_BASE_URL"));
      error.mockRestore();
    });

    it("treats an invalid base URL like a missing one in production", () => {
      vi.stubEnv("NORMLY_PUBLIC_BASE_URL", "not a url");
      vi.stubEnv("NODE_ENV", "production");
      const error = vi.spyOn(console, "error").mockImplementation(() => {});
      const response = middleware(request("/api/auth/logout", {
        method: "POST", headers: { "sec-fetch-site": "same-origin" },
      }));
      expect(response.status).toBe(500);
      error.mockRestore();
    });
  });
});
