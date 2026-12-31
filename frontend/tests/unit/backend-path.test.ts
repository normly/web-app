// frontend/tests/unit/backend-path.test.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { backendPath, InvalidPathSegmentError, isUuid } from "@/lib/backend-path";

describe("backendPath", () => {
  it("joins segments into an absolute path", () => {
    expect(backendPath("v1", "accounts", "sessions", "abc")).toBe("/v1/accounts/sessions/abc");
  });

  it("encodes every segment", () => {
    expect(backendPath("v1", "a b", "x?y#z", "%2e")).toBe("/v1/a%20b/x%3Fy%23z/%252e");
  });

  for (const bad of ["", ".", "..", "a/b", "../avatar", "a\\b", "..\\avatar"]) {
    it(`refuses the segment ${JSON.stringify(bad)}`, () => {
      expect(() => backendPath("v1", "accounts", bad)).toThrow(InvalidPathSegmentError);
    });
  }
});

describe("isUuid", () => {
  it("accepts canonical UUIDs in either case", () => {
    expect(isUuid("3f1c2a9e-7b4d-4c1e-9a2f-0d5e6b7c8a91")).toBe(true);
    expect(isUuid("3F1C2A9E-7B4D-4C1E-9A2F-0D5E6B7C8A91")).toBe(true);
  });

  for (const bad of [
    "", "..", "../avatar", "n1", "3f1c2a9e7b4d4c1e9a2f0d5e6b7c8a91",
    "{3f1c2a9e-7b4d-4c1e-9a2f-0d5e6b7c8a91}", "3f1c2a9e-7b4d-4c1e-9a2f-0d5e6b7c8a91/..",
    "3f1c2a9e-7b4d-4c1e-9a2f-0d5e6b7c8a91\n",
  ]) {
    it(`rejects ${JSON.stringify(bad)}`, () => {
      expect(isUuid(bad)).toBe(false);
    });
  }
});

// Guard for the whole BFF: a backend URL may only get dynamic path parts
// through backendPath(). Interpolations after "?" (query strings) are fine.
describe("BFF route sources", () => {
  const apiDir = path.resolve(__dirname, "../../src/app/api");

  function routeFiles(dir: string): string[] {
    return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) return routeFiles(full);
      return entry.name === "route.ts" ? [full] : [];
    });
  }

  it("finds the route files", () => {
    expect(routeFiles(apiDir).length).toBeGreaterThan(20);
  });

  it("never interpolates into a backend URL path", () => {
    const offenders: string[] = [];
    for (const file of routeFiles(apiDir)) {
      for (const literal of readFileSync(file, "utf8").match(/`[^`]*`/g) ?? []) {
        const pathPart = literal.split("?")[0];
        const afterV1 = pathPart.split("/v1/")[1];
        if (afterV1 !== undefined && afterV1.includes("${")) {
          offenders.push(`${path.relative(apiDir, file)}: ${literal}`);
        }
      }
    }
    expect(offenders).toEqual([]);
  });
});
