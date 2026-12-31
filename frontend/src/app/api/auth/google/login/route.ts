// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextResponse } from "next/server";
import { getBackendUrls } from "@/lib/backend-urls";
import { newOAuthBinding, setOAuthBindingCookie } from "@/lib/oauth-binding";
import { expectedOrigin } from "@/lib/request-origin";

// This GET handler takes no request param and calls no dynamic API, so
// Next.js would otherwise treat it as statically optimizable and evaluate
// it at build time -- where getBackendUrls() throws, since env vars are
// read at runtime (see next.config.ts), not baked into the build. Force
// dynamic rendering so every sign-in gets its own state and binding.
export const dynamic = "force-dynamic";

// Asks accounts/ server-side for Google's authorization URL and sends the
// browser there directly: accounts/ is not reachable from the browser. The
// binding cookie ties the flow to this browser (REQ-SEC-009, see
// lib/oauth-binding.ts).
export async function GET(): Promise<NextResponse> {
  const binding = newOAuthBinding();
  let authorizationUrl: unknown = null;
  try {
    const backendResponse = await fetch(
      `${getBackendUrls().accounts}/v1/accounts/google/login`,
      {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ binding }),
      },
    );
    if (backendResponse.ok) {
      authorizationUrl = (await backendResponse.json()).authorization_url;
    }
  } catch {
    authorizationUrl = null;
  }

  if (typeof authorizationUrl !== "string" || !authorizationUrl.startsWith("https://")) {
    const origin = expectedOrigin();
    if (origin === null) {
      return NextResponse.json({ detail: "server misconfigured" }, { status: 500 });
    }
    return NextResponse.redirect(new URL("/?auth_error=1", origin));
  }

  const response = NextResponse.redirect(authorizationUrl);
  setOAuthBindingCookie(response, binding);
  return response;
}
