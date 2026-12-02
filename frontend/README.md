# normly frontend

Next.js App Router shell and chat UI (`standalone` output, installable PWA).
For the frontend's place in the system and its service boundaries, see the
[architecture overview](../docs/guide/architecture.md).

## Environment variables

When running via the repository's `compose.yaml`, the three `*_BASE_URL`
variables are set by Compose to the internal service names; only the
optional branding variables and `NORMLY_PUBLIC_BASE_URL` come from `.env`.

All variables are read at request time via `process.env` (not
`NEXT_PUBLIC_*`), so one built image can serve any number of differently
configured instances without a rebuild (ADR-010).

| Variable | Required | Default | Read by | Purpose |
|---|---|---|---|---|
| `NORMLY_API_BASE_URL` | yes | — (throws if unset) | `src/lib/backend-urls.ts` | Base URL of the `api/` service (document/citation lookups). |
| `NORMLY_ACCOUNTS_BASE_URL` | yes | — (throws if unset) | `src/lib/backend-urls.ts` | Base URL of the `accounts/` service (login, register, session, logout, Google OAuth). |
| `NORMLY_CHAT_BASE_URL` | yes | — (throws if unset) | `src/lib/backend-urls.ts` | Base URL of the `chat/` service. |
| `NORMLY_PUBLIC_BASE_URL` | yes in production | `http://localhost:3000` outside production and under `compose.yaml`; unset in a production build run without Compose, every state-changing `/api` request answers 500 | `src/lib/request-origin.ts` | Public URL of the instance. Only its origin is used: state-changing `/api` requests from any other origin are refused. |
| `NORMLY_INSTANCE_NAME` | no | `"normly"` | `src/lib/config.ts` | Instance name shown in the header and page title. |
| `NORMLY_BRAND_COLOR_HSL` | no | `"222 89% 55%"` | `src/lib/config.ts` | Brand color, HSL triple without the `hsl()` wrapper (matches Tailwind's `hsl(var(--brand) / <alpha-value>)`). |
| `NORMLY_LOGO_PATH` | no | `null` (no logo, name only) | `src/lib/config.ts` | Path/URL to an instance logo, rendered in the header in place of the plain name. |

The three `*_BASE_URL` variables are validated lazily, per property: a route
that only ever calls `getBackendUrls().accounts` (e.g. `/api/auth/login`)
only requires `NORMLY_ACCOUNTS_BASE_URL` to be set, not all three.

## Building backend URLs in route handlers

Route handlers receive path parameters already decoded, so a value can hold
`/`, `\` or dot segments. Never interpolate one into a backend URL. Build
every backend path with a dynamic part through `backendPath()` from
`src/lib/backend-path.ts`. It encodes each segment and throws on empty,
`.` and `..` segments and on separators inside a segment. Check UUID
parameters with `isUuid()` first and answer 400 for anything else, without
calling the backend. A unit test (`tests/unit/backend-path.test.ts`) fails
if a route interpolates into the path of a `/v1/` URL.

## Cross-site request protection

`src/middleware.ts` checks every `POST`, `PUT`, `PATCH` and `DELETE` under
`/api/` before a route handler runs, with or without a session
(REQ-SEC-008, `src/lib/request-origin.ts`):

- `Sec-Fetch-Site` must be `same-origin` when the browser sends it.
  Otherwise `Origin`, or `Referer` when `Origin` is missing, must match the
  origin of `NORMLY_PUBLIC_BASE_URL`. A request that names no origin at all
  is refused. Refusals answer 403 `{"detail": "cross-site request refused"}`.
- A body, or a declared `Content-Type`, must be `application/json`; the
  avatar upload takes `multipart/form-data` instead. Other types answer 415.
  A new route with a non-JSON body needs an entry in `NON_JSON_MEDIA_TYPES`.

Client code therefore sends `content-type: application/json` with every
JSON body. Scripts and tests that call the BFF directly must send a
matching `Origin` header.

The session cookies are `HttpOnly` and `SameSite=Strict`
(`src/lib/session-cookies.ts`). In production they are named
`__Host-normly_account_session` and `__Host-normly_session`, so no other
host of the same site can set them; outside production they keep the bare
names, because the prefix requires `Secure`, which plain `http` cannot
carry. Set and clear them only through the helpers in that file, never with
`response.cookies.delete()`: a clearing cookie without `Secure` and
`Path=/` is rejected for a `__Host-` name, and the session would stay.
Cookies under the bare names are not read in production; the middleware
expires leftovers. The switch to the prefix therefore signed everyone out
once.

## Security headers

`src/middleware.ts` sends a Content-Security-Policy with a fresh nonce on
every response (REQ-SEC-011, policy in `src/lib/security-headers.ts`).
Scripts run only with that nonce: Next.js adds it to its own scripts, and the
root layout passes it on (`x-nonce` request header) to the theme script. A
new inline script, or a script from another origin, has to take the nonce the
same way, otherwise the browser blocks it. Styles may stay inline. The other
headers (`nosniff`, frame, referrer and permissions policies) are set for
every route in `next.config.ts`. Account, admin, auth and chat API answers get
`Cache-Control: no-store` from the middleware, which overrides a route's own
value; the avatar image is exempt so it keeps its ETag revalidation.
The service worker (`public/service-worker.js`) loads pages from the network
and uses its cached start page only offline; a cached page would reuse an
old nonce. `tests/e2e/security-headers.spec.ts` walks every page and fails on
any CSP violation.

## Google sign-in

The browser only ever talks to this frontend; `accounts/` is reached
server-side. `/api/auth/google/login` asks `accounts/` for Google's
authorization URL and sends the browser straight to Google.
`/api/auth/google/callback` receives Google's redirect, hands code and
state to `accounts/` and sets the session cookie.

The flow is bound to the browser that started it (REQ-SEC-009): the login
route sets a random value in the `normly_oauth_binding` cookie
(`__Host-normly_oauth_binding` in production; `HttpOnly`, `SameSite=Lax`,
ten minutes) and sends it to `accounts/`, which stores its hash with the
OAuth state, the PKCE code verifier and the OpenID nonce. The callback
proceeds only with that cookie, and `accounts/` accepts the state only for
the same value. `Lax` is required here: Google's redirect back is a
cross-site navigation, which does not carry `Strict` cookies. Set and clear
the cookie only through `src/lib/oauth-binding.ts`.

All redirects after the callback go to `NORMLY_PUBLIC_BASE_URL`, not to
the request URL, which behind the reverse proxy is the container's own
listen address.

### Deployment note: Google OAuth redirect URI

`accounts/` reads `NORMLY_GOOGLE_REDIRECT_URI` (default
`http://localhost:3000/api/auth/google/callback`, for local development).
It is a setting in `accounts/`'s deployment config, not this frontend's,
and it **must** be this frontend's own public URL plus
`/api/auth/google/callback` (e.g.
`https://app.example.de/api/auth/google/callback`), the same URL as
registered with Google. `accounts/`'s own `/v1/accounts/google/*`
endpoints accept only `POST` from this frontend's server; a redirect URI
pointing at them leads to an error page, not a sign-in.
