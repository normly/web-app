// frontend/tests/unit/revert-email-change-page.test.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LocaleProvider } from "@/lib/i18n/provider";
import { RevertEmailChangeContent } from "@/app/revert-email-change/revert-email-change-content";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("token=revert-token"),
}));

const originalFetch = global.fetch;

function renderPage() {
  render(
    <LocaleProvider initialLocale="de">
      <RevertEmailChangeContent />
    </LocaleProvider>,
  );
}

describe("RevertEmailChangeContent", () => {
  afterEach(() => {
    global.fetch = originalFetch;
  });

  it("reverts only on click and then confirms it", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "email_reverted" }), { status: 200 }),
    );
    renderPage();
    expect(global.fetch).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Änderung rückgängig machen" }));

    await waitFor(() =>
      expect(
        screen.getByText(
          "Die bisherige Adresse ist wiederhergestellt und alle Anmeldungen sind beendet. Melde dich jetzt per Anmeldelink neu an.",
        ),
      ).toBeInTheDocument(),
    );
    const [url, init] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(url).toBe("/api/account/email/revert");
    expect(JSON.parse(init.body)).toEqual({ token: "revert-token" });
  });

  it("explains when the previous address is taken", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "an account already exists for this email" }), {
        status: 409,
      }),
    );
    renderPage();
    fireEvent.click(screen.getByRole("button", { name: "Änderung rückgängig machen" }));

    await waitFor(() =>
      expect(
        screen.getByText(
          "Die bisherige Adresse wird inzwischen von einem anderen Konto verwendet. Wende dich an den Betreiber.",
        ),
      ).toBeInTheDocument(),
    );
  });

  it("shows the invalid-link message for a rejected token", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "invalid or expired token" }), { status: 400 }),
    );
    renderPage();
    fireEvent.click(screen.getByRole("button", { name: "Änderung rückgängig machen" }));

    await waitFor(() =>
      expect(screen.getByText("Dieser Link ist ungültig oder abgelaufen.")).toBeInTheDocument(),
    );
  });
});
