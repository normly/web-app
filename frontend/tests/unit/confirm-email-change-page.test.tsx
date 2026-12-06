// frontend/tests/unit/confirm-email-change-page.test.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LocaleProvider } from "@/lib/i18n/provider";
import { ConfirmEmailChangeContent } from "@/app/confirm-email-change/confirm-email-change-content";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("token=valid-token&email=new@example.de"),
}));

const originalFetch = global.fetch;

describe("ConfirmEmailChangeContent", () => {
  afterEach(() => {
    global.fetch = originalFetch;
  });

  it("confirms the change only on click and then shows a success message", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "email_changed" }), { status: 200 }),
    );

    render(
      <LocaleProvider initialLocale="de">
        <ConfirmEmailChangeContent />
      </LocaleProvider>,
    );
    // Mail scanners open links; only a person's click may confirm.
    expect(
      screen.getByText(
        "Soll dein Konto künftig new@example.de verwenden? Dabei enden alle anderen Anmeldungen.",
      ),
    ).toBeInTheDocument();
    expect(global.fetch).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Adresse bestätigen" }));

    await waitFor(() =>
      expect(
        screen.getByText(
          "Deine E-Mail-Adresse wurde geändert. Alle anderen Anmeldungen wurden beendet. Du kannst dich jetzt mit der neuen Adresse anmelden.",
        ),
      ).toBeInTheDocument(),
    );
    const [calledUrl, init] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(calledUrl).toBe("/api/account/email/confirm");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ token: "valid-token", email: "new@example.de" });
  });

  it("shows an error message on an invalid token", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "invalid or expired token" }), { status: 400 }),
    );

    render(
      <LocaleProvider initialLocale="de">
        <ConfirmEmailChangeContent />
      </LocaleProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Adresse bestätigen" }));

    await waitFor(() =>
      expect(screen.getByText("Dieser Bestätigungslink ist ungültig oder abgelaufen.")).toBeInTheDocument(),
    );
  });
});
