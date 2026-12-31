// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { afterEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { GET } from "@/app/api/documents/[id]/edges/route";

const originalFetch = global.fetch;

describe("GET /api/documents/[id]/edges", () => {
  afterEach(() => {
    global.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  it("proxies to the backend edges endpoint with encoded id/jurisdiction", async () => {
    vi.stubEnv("NORMLY_API_BASE_URL", "http://api.internal");
    global.fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify([]), { status: 200 }));

    const request = new NextRequest(
      "http://localhost/api/documents/5b1e7c3a-2d4f-4a6b-8c9d-0e1f2a3b4c5d/edges?jurisdiction=DE",
    );
    const response = await GET(request, { params: Promise.resolve({ id: "5b1e7c3a-2d4f-4a6b-8c9d-0e1f2a3b4c5d" }) });

    expect(response.status).toBe(200);
    const [url] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(url).toBe("http://api.internal/v1/documents/5b1e7c3a-2d4f-4a6b-8c9d-0e1f2a3b4c5d/edges?jurisdiction=DE");
  });

  it("refuses a path-traversal id without calling the backend", async () => {
    vi.stubEnv("NORMLY_API_BASE_URL", "http://api.internal");
    global.fetch = vi.fn();

    const request = new NextRequest(
      "http://localhost/api/documents/..%2F..%2Fadmin/edges?jurisdiction=DE",
    );
    const response = await GET(request, { params: Promise.resolve({ id: "../../admin" }) });

    expect(response.status).toBe(400);
    expect(global.fetch).not.toHaveBeenCalled();
  });
  it("forwards the normly_anon_id cookie as an X-Normly-Anon-Id header", async () => {
    vi.stubEnv("NORMLY_API_BASE_URL", "http://api.internal");
    global.fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify([]), { status: 200 }));

    const request = new NextRequest("http://localhost/api/documents/5b1e7c3a-2d4f-4a6b-8c9d-0e1f2a3b4c5d/edges", {
      headers: { cookie: "normly_anon_id=anon-123" },
    });
    await GET(request, { params: Promise.resolve({ id: "5b1e7c3a-2d4f-4a6b-8c9d-0e1f2a3b4c5d" }) });

    const [, init] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(init.headers["X-Normly-Anon-Id"]).toBe("anon-123");
  });
});
