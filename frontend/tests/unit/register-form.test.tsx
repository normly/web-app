// frontend/tests/unit/register-form.test.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LocaleProvider } from "@/lib/i18n/provider";
import { RegisterForm } from "@/components/auth/register-form";

const originalFetch = global.fetch;

function fillAndSubmit(password: string) {
  fireEvent.change(screen.getByLabelText("E-Mail-Adresse"), {
    target: { value: "a@example.de" },
  });
  fireEvent.change(screen.getByLabelText("Passwort"), { target: { value: password } });
  fireEvent.click(screen.getByRole("button", { name: "Konto erstellen" }));
}

describe("RegisterForm", () => {
  afterEach(() => {
    global.fetch = originalFetch;
  });

  it("describes the password policy next to the password field", () => {
    render(
      <LocaleProvider initialLocale="de">
        <RegisterForm />
      </LocaleProvider>,
    );

    const password = screen.getByLabelText("Passwort");
    expect(password).toHaveAccessibleDescription(/Mindestens 12 und höchstens 128 Zeichen/);
    expect(password).toHaveAttribute("minLength", "12");
  });

  it.each([
    ["password_too_short", "Das Passwort ist zu kurz. Es braucht mindestens 12 Zeichen."],
    ["password_too_long", "Das Passwort ist zu lang. Es darf höchstens 128 Zeichen haben."],
    [
      "password_too_common",
      "Dieses Passwort ist zu verbreitet und leicht zu erraten. Wähle ein anderes.",
    ],
    ["password_matches_email", "Das Passwort darf nicht deine E-Mail-Adresse sein."],
  ])("explains the refusal %s", async (code, message) => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: code }), { status: 422 }),
    );
    render(
      <LocaleProvider initialLocale="de">
        <RegisterForm />
      </LocaleProvider>,
    );

    fillAndSubmit("a password of some sort");

    await waitFor(() => expect(screen.getByText(message)).toBeInTheDocument());
    expect(
      screen.queryByText("Das hat leider nicht funktioniert. Bitte versuche es erneut."),
    ).not.toBeInTheDocument();
  });

  it.each([
    ["password_too_short", "The password is too short. It needs at least 12 characters."],
    ["password_too_long", "The password is too long. It may have at most 128 characters."],
    ["password_too_common", "This password is too common and easy to guess. Choose a different one."],
    ["password_matches_email", "The password must not be your email address."],
  ])("explains the refusal %s in English", async (code, message) => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: code }), { status: 422 }),
    );
    render(
      <LocaleProvider initialLocale="en">
        <RegisterForm />
      </LocaleProvider>,
    );

    expect(screen.getByLabelText("Password")).toHaveAccessibleDescription(
      /At least 12 and at most 128 characters, not a common password and not your email address/,
    );
    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "a@example.org" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "a password of some sort" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    await waitFor(() => expect(screen.getByText(message)).toBeInTheDocument());
    expect(screen.queryByText("That didn't work. Please try again.")).not.toBeInTheDocument();
  });
});
