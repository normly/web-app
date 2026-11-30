// frontend/src/lib/password-policy.ts
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import type { TranslationKey } from "@/lib/i18n/dictionary-keys";

// The accounts service decides (REQ-SEC-007); the frontend only states the
// rule and explains a refusal. No maxLength on the field: the browser would
// cut a longer pasted password silently instead of saying so.
export const PASSWORD_MIN_LENGTH = 12;

const REFUSAL_MESSAGES: Record<string, TranslationKey> = {
  password_too_short: "auth.passwordPolicy.tooShort",
  password_too_long: "auth.passwordPolicy.tooLong",
  password_too_common: "auth.passwordPolicy.tooCommon",
  password_matches_email: "auth.passwordPolicy.matchesEmail",
};

/**
 * The message for a 422 that accounts sends when it refuses a new password,
 * or null when the response is something else.
 */
export async function passwordRefusalMessage(response: Response): Promise<TranslationKey | null> {
  if (response.status !== 422) {
    return null;
  }
  const body = await response.json().catch(() => ({}));
  return typeof body.detail === "string" ? (REFUSAL_MESSAGES[body.detail] ?? null) : null;
}
