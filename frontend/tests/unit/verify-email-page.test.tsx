// frontend/tests/unit/verify-email-page.test.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LocaleProvider } from "@/lib/i18n/provider";
import { VerifyEmailContent } from "@/app/verify-email/verify-email-content";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("token=valid-token"),
}));

const originalFetch = global.fetch;

// The link alone verifies nothing: the page waits for a click (REQ-SEC-014).
function startVerification() {
  fireEvent.click(screen.getByRole("button", { name: "Adresse bestätigen" }));
}

describe("VerifyEmailContent", () => {
  afterEach(() => {
    global.fetch = originalFetch;
  });

  it("sends nothing before the click", async () => {
    global.fetch = vi.fn();
    render(
      <LocaleProvider initialLocale="de">
        <VerifyEmailContent />
      </LocaleProvider>,
    );
    expect(
      screen.getByText("Bestätige, dass diese E-Mail-Adresse zu deinem Konto gehört."),
    ).toBeInTheDocument();
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(global.fetch).not.toHaveBeenCalled();
  });

  it("shows the verified message when the token is accepted", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "email_verified" }), { status: 200 }),
    );
    render(
      <LocaleProvider initialLocale="de">
        <VerifyEmailContent />
      </LocaleProvider>,
    );
    startVerification();
    await waitFor(() =>
      expect(
        screen.getByText("Deine E-Mail-Adresse wurde bestätigt. Du bist jetzt angemeldet."),
      ).toBeInTheDocument(),
    );
    const [url, init] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(url).toBe("/api/auth/verify-email");
    expect(JSON.parse(init.body)).toEqual({ token: "valid-token" });
  });

  it("asks for the password of a password account and keeps asking when it is wrong", async () => {
    const answers = [
      new Response(JSON.stringify({ detail: "password_required" }), { status: 401 }),
      new Response(JSON.stringify({ detail: "password_incorrect" }), { status: 401 }),
      new Response(JSON.stringify({ session_token: "s", account: {} }), { status: 200 }),
    ];
    global.fetch = vi.fn().mockImplementation(() => Promise.resolve(answers.shift()));
    render(
      <LocaleProvider initialLocale="de">
        <VerifyEmailContent />
      </LocaleProvider>,
    );
    startVerification();
    await waitFor(() =>
      expect(
        screen.getByText("Gib zur Bestätigung das Passwort deines Kontos ein."),
      ).toBeInTheDocument(),
    );

    fireEvent.change(screen.getByLabelText("Passwort"), { target: { value: "wrong" } });
    fireEvent.click(screen.getByRole("button", { name: "Adresse bestätigen" }));
    await waitFor(() => expect(screen.getByText("Das Passwort ist falsch.")).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText("Passwort"), { target: { value: "right" } });
    fireEvent.click(screen.getByRole("button", { name: "Adresse bestätigen" }));
    await waitFor(() =>
      expect(
        screen.getByText("Deine E-Mail-Adresse wurde bestätigt. Du bist jetzt angemeldet."),
      ).toBeInTheDocument(),
    );
    const [, init] = (global.fetch as ReturnType<typeof vi.fn>).mock.calls[2];
    expect(JSON.parse(init.body)).toEqual({ token: "valid-token", password: "right" });
  });

  it("shows the invalid-link message and a resend form when the token is rejected", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "invalid or expired token" }), { status: 400 }),
    );
    render(
      <LocaleProvider initialLocale="de">
        <VerifyEmailContent />
      </LocaleProvider>,
    );
    startVerification();
    await waitFor(() =>
      expect(screen.getByText("Dieser Link ist ungültig oder abgelaufen.")).toBeInTheDocument(),
    );
    expect(screen.getByRole("button", { name: "Bestätigungslink erneut senden" })).toBeInTheDocument();
  });

  it("shows the resend-sent confirmation after submitting the resend form", async () => {
    global.fetch = vi.fn().mockImplementation((url: string) => {
      if (url === "/api/auth/verify-email") {
        return Promise.resolve(
          new Response(JSON.stringify({ detail: "invalid or expired token" }), { status: 400 }),
        );
      }
      return Promise.resolve(
        new Response(JSON.stringify({ status: "sent" }), { status: 200 }),
      );
    });
    render(
      <LocaleProvider initialLocale="de">
        <VerifyEmailContent />
      </LocaleProvider>,
    );
    startVerification();
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Bestätigungslink erneut senden" })).toBeInTheDocument(),
    );
    fireEvent.change(screen.getByLabelText("E-Mail-Adresse"), {
      target: { value: "a@example.de" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Bestätigungslink erneut senden" }));
    await waitFor(() =>
      expect(
        screen.getByText(
          "Falls ein Konto mit dieser Adresse existiert und noch nicht bestätigt ist, wurde eine E-Mail versendet.",
        ),
      ).toBeInTheDocument(),
    );
    const resendCall = (global.fetch as ReturnType<typeof vi.fn>).mock.calls.find(
      ([url]) => url === "/api/auth/verify-email/resend",
    );
    expect(resendCall).toBeDefined();
  });
});
