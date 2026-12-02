// frontend/next.config.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import type { NextConfig } from "next";

export const TOKEN_PAGES = [
  "/invitation", "/magic-link", "/reset-password", "/confirm-email-change", "/revert-email-change",
  "/verify-email",
];

// Sent on every route by the app itself, so an instance without the bundled
// Caddy has them too (REQ-SEC-011). The Content-Security-Policy needs a
// per-request nonce and is set by the middleware.
const SECURITY_HEADERS = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  // frame-ancestors in the CSP does the same for current browsers.
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=(), payment=(), usb=(), "
      + "serial=(), bluetooth=(), hid=(), midi=(), interest-cohort=()",
  },
];

const nextConfig: NextConfig = {
  // One built image serves any number of instances (ADR-010) -- no
  // instance-specific rebuild for theming/config, which is read at runtime.
  output: "standalone",
  poweredByHeader: false,
  async headers() {
    return [
      { source: "/:path*", headers: SECURITY_HEADERS },
      // These pages carry a one-time token in the URL; it must not leak to
      // other origins through the Referer header. Listed after the general
      // rule, which they override for this one key.
      ...TOKEN_PAGES.map((source) => ({
        source,
        headers: [{ key: "Referrer-Policy", value: "no-referrer" }],
      })),
    ];
  },
};

export default nextConfig;
