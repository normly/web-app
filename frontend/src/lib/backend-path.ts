// frontend/src/lib/backend-path.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

// Route handlers get their path parameters already decoded, so a value can
// hold "/", "\" or dot segments. Put into a backend URL as is, such a value
// would make the URL parser resolve a different backend path. Build every
// backend path with dynamic parts through backendPath(), never through
// template-string interpolation.

export class InvalidPathSegmentError extends Error {
  constructor() {
    super("invalid backend path segment");
    this.name = "InvalidPathSegmentError";
  }
}

// Joins the segments into an absolute path ("/v1/accounts/sessions/<id>"),
// encoding each one. A segment that is empty, a dot segment or contains a
// slash or backslash throws: encoding alone leaves "." and ".." intact, and
// a separator in a single segment is never legitimate.
export function backendPath(...segments: string[]): string {
  for (const segment of segments) {
    if (segment === "" || segment === "." || segment === ".." || /[/\\]/.test(segment)) {
      throw new InvalidPathSegmentError();
    }
  }
  return "/" + segments.map(encodeURIComponent).join("/");
}

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// True for the canonical 8-4-4-4-12 hex form the backend services issue.
export function isUuid(value: string): boolean {
  return UUID_PATTERN.test(value);
}
