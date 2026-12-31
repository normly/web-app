// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { expect, type Page } from "@playwright/test";

// Registering does not sign in (REQ-SEC-006): the signup page asks to check
// the inbox, and the session comes with the verification link or a normal
// sign-in. These specs sign in with the password they just registered.
export async function signInAfterRegistering(
  page: Page, email: string, password = "correct horse battery staple",
) {
  await expect(page.getByText(/Wir haben dir eine E-Mail an/)).toBeVisible();
  await page.goto("/login");
  await page.getByLabel("E-Mail-Adresse").fill(email);
  await page.getByLabel("Passwort").fill(password);
  await page.getByRole("button", { name: "Anmelden", exact: true }).click();
  await expect(page).toHaveURL("http://localhost:3000/");
}
