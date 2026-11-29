// frontend/tests/unit/email-section.test.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LocaleProvider } from "@/lib/i18n/provider";
import { EmailSection } from "@/components/account/email-section";
import type { AccountSummary } from "@/lib/account-response";

const originalFetch = global.fetch;

const account: AccountSummary = {
  accountId: "acc-1", email: "old@example.de", firstName: null, lastName: null,
  hasAvatar: false, hasPassword: true, notificationPreference: "immediate",
  role: "user", publisherId: null,
};

describe("EmailSection", () => {
  afterEach(() => {
    global.fetch = originalFetch;
  });

  it("shows the current email and requests a change for a new one", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "confirmation_sent" }), { status: 200 }),
    );

    render(
      <LocaleProvider initialLocale="de">
        <EmailSection account={account} />
      </LocaleProvider>,
    );

    expect(screen.getByText("old@example.de")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Neue E-Mail-Adresse"), {
      target: { value: "new@example.de" },
    });
    fireEvent.change(screen.getByLabelText("Aktuelles Passwort"), {
      target: { value: "secret" },
    });
    fireEvent.click(screen.getByRole("button", { name: "E-Mail-Adresse ändern" }));

    await waitFor(() =>
      expect(
        screen.getByText("Bestätigungslink wurde an die neue Adresse gesendet."),
      ).toBeInTheDocument(),
    );
    const [, init] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(JSON.parse(init.body)).toEqual({ new_email: "new@example.de", current_password: "secret" });
  });

  it("says so when the password is wrong", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "current password is incorrect" }), { status: 401 }),
    );

    render(
      <LocaleProvider initialLocale="de">
        <EmailSection account={account} />
      </LocaleProvider>,
    );
    fireEvent.change(screen.getByLabelText("Neue E-Mail-Adresse"), {
      target: { value: "new@example.de" },
    });
    fireEvent.change(screen.getByLabelText("Aktuelles Passwort"), {
      target: { value: "wrong" },
    });
    fireEvent.click(screen.getByRole("button", { name: "E-Mail-Adresse ändern" }));

    await waitFor(() => expect(screen.getByText("Das Passwort ist falsch.")).toBeInTheDocument());
  });

  it("asks a passwordless account to sign in again when its sign-in is not recent", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "reauthentication_required" }), { status: 403 }),
    );

    render(
      <LocaleProvider initialLocale="de">
        <EmailSection account={{ ...account, hasPassword: false }} />
      </LocaleProvider>,
    );
    expect(screen.queryByLabelText("Aktuelles Passwort")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Neue E-Mail-Adresse"), {
      target: { value: "new@example.de" },
    });
    fireEvent.click(screen.getByRole("button", { name: "E-Mail-Adresse ändern" }));

    await waitFor(() =>
      expect(
        screen.getByText(
          "Melde dich zur Sicherheit erneut an und ändere die Adresse innerhalb von 10 Minuten danach.",
        ),
      ).toBeInTheDocument(),
    );
    const [, init] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(JSON.parse(init.body)).toEqual({ new_email: "new@example.de" });
  });

  it("shows an error message when the request fails", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "an account already exists for this email" }), {
        status: 409,
      }),
    );

    render(
      <LocaleProvider initialLocale="de">
        <EmailSection account={account} />
      </LocaleProvider>,
    );
    fireEvent.change(screen.getByLabelText("Neue E-Mail-Adresse"), {
      target: { value: "taken@example.de" },
    });
    fireEvent.change(screen.getByLabelText("Aktuelles Passwort"), {
      target: { value: "secret" },
    });
    fireEvent.click(screen.getByRole("button", { name: "E-Mail-Adresse ändern" }));

    await waitFor(() =>
      expect(screen.getByText("Etwas ist schiefgelaufen. Bitte versuche es erneut.")).toBeInTheDocument(),
    );
  });

  it("does not call an expired session a wrong password", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "invalid or expired session" }), { status: 401 }),
    );

    render(
      <LocaleProvider initialLocale="de">
        <EmailSection account={account} />
      </LocaleProvider>,
    );
    fireEvent.change(screen.getByLabelText("Neue E-Mail-Adresse"), {
      target: { value: "new@example.de" },
    });
    fireEvent.change(screen.getByLabelText("Aktuelles Passwort"), {
      target: { value: "secret" },
    });
    fireEvent.click(screen.getByRole("button", { name: "E-Mail-Adresse ändern" }));

    await waitFor(() =>
      expect(screen.getByText("Etwas ist schiefgelaufen. Bitte versuche es erneut.")).toBeInTheDocument(),
    );
  });
});
