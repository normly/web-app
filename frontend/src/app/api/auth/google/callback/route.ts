// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { NextRequest, NextResponse } from "next/server";
import { getBackendUrls } from "@/lib/backend-urls";
import { localeFromRequest } from "@/lib/i18n/resolve-locale";
import { clearOAuthBindingCookie, readOAuthBindingCookie } from "@/lib/oauth-binding";
import { expectedOrigin } from "@/lib/request-origin";
import { applySessionCookies } from "@/lib/session-cookies";

// Google redirects the browser here. Redirect targets are built from
// NORMLY_PUBLIC_BASE_URL, not from request.url, which behind the reverse
// proxy names the container's own listen address.
export async function GET(request: NextRequest): Promise<NextResponse> {
  const origin = expectedOrigin();
  if (origin === null) {
    console.error("NORMLY_PUBLIC_BASE_URL is not set to a valid http(s) URL");
    return NextResponse.json({ detail: "server misconfigured" }, { status: 500 });
  }
  const redirectTo = (path: string): NextResponse => {
    const response = NextResponse.redirect(new URL(path, origin));
    clearOAuthBindingCookie(response);
    return response;
  };

  // Without the cookie set when this browser started the flow, this browser
  // did not start the sign-in (REQ-SEC-009).
  const binding = readOAuthBindingCookie(request);
  if (binding === null) {
    return redirectTo("/?auth_error=1");
  }

  const params = request.nextUrl.searchParams;
  const body: Record<string, string> = {};
  for (const key of ["code", "state", "error"]) {
    const value = params.get(key);
    if (value) body[key] = value;
  }
  body.binding = binding;
  body.locale = localeFromRequest(request);

  let backendResponse: Response;
  let result: { detail?: unknown; session_token?: unknown };
  try {
    backendResponse = await fetch(
      `${getBackendUrls().accounts}/v1/accounts/google/callback`,
      {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(body),
      },
    );
    result = await backendResponse.json();
  } catch {
    return redirectTo("/?auth_error=1");
  }

  if (backendResponse.status === 403 && result.detail === "account_blocked") {
    return redirectTo("/login?auth_error=blocked");
  }
  if (!backendResponse.ok || typeof result.session_token !== "string") {
    return redirectTo("/?auth_error=1");
  }

  const response = redirectTo("/");
  applySessionCookies(response, { accountSessionToken: result.session_token });
  return response;
}
