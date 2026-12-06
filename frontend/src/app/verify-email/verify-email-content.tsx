// frontend/src/app/verify-email/verify-email-content.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useTranslation } from "@/lib/i18n/provider";

type Status = "ready" | "verifying" | "password" | "verified" | "blocked" | "invalid";

async function postVerification(token: string, password?: string): Promise<Status | "wrong"> {
  const response = await fetch("/api/auth/verify-email", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(password === undefined ? { token } : { token, password }),
  });
  if (response.ok) return "verified";
  const body = await response.json().catch(() => ({}));
  // The link alone does not verify an account with a password: its password
  // is asked for, and a mistyped one leaves the link usable (REQ-SEC-005).
  if (body.detail === "password_required") return "password";
  if (body.detail === "password_incorrect") return "wrong";
  if (body.detail === "account_blocked") return "blocked";
  return "invalid";
}

function VerifyEmailStatus() {
  const { t } = useTranslation();
  const searchParams = useSearchParams();
  const token = searchParams.get("token") ?? "";
  const [status, setStatus] = React.useState<Status>(token ? "ready" : "invalid");
  const [password, setPassword] = React.useState("");
  const [passwordWrong, setPasswordWrong] = React.useState(false);
  const [isVerifying, setIsVerifying] = React.useState(false);
  const [resendEmail, setResendEmail] = React.useState("");
  const [resendSent, setResendSent] = React.useState(false);
  const [isResending, setIsResending] = React.useState(false);

  // Only on an explicit click: link checkers in mail gateways open links and
  // may run scripts, and the link verifies once (REQ-SEC-014).
  const startVerification = async () => {
    setStatus("verifying");
    try {
      const result = await postVerification(token);
      setStatus(result === "wrong" ? "password" : result);
    } catch {
      setStatus("invalid");
    }
  };

  const submitPassword = async (event: React.FormEvent) => {
    event.preventDefault();
    setIsVerifying(true);
    try {
      const result = await postVerification(token, password);
      setPasswordWrong(result === "wrong");
      if (result !== "wrong") setStatus(result);
    } catch {
      setStatus("invalid");
    } finally {
      setIsVerifying(false);
    }
  };

  const submitResend = async (event: React.FormEvent) => {
    event.preventDefault();
    setIsResending(true);
    try {
      await fetch("/api/auth/verify-email/resend", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ email: resendEmail }),
      });
      setResendSent(true);
    } finally {
      setIsResending(false);
    }
  };

  if (status === "ready") {
    return (
      <div className="flex flex-col gap-3">
        <p className="text-sm">{t("auth.verifyConfirmPrompt")}</p>
        <Button onClick={startVerification}>{t("auth.verifyButton")}</Button>
      </div>
    );
  }
  if (status === "verifying") {
    return <p className="text-sm text-muted-foreground">{t("auth.verifyingMessage")}</p>;
  }
  if (status === "verified") {
    return <p className="text-sm">{t("auth.verifiedMessage")}</p>;
  }
  if (status === "blocked") {
    return <p className="text-sm text-destructive">{t("auth.accountBlocked")}</p>;
  }
  if (status === "password") {
    return (
      <div className="flex flex-col gap-3">
        <form onSubmit={submitPassword} className="flex flex-col gap-3">
          <p className="text-sm">{t("auth.verifyPasswordPrompt")}</p>
          <label className="flex flex-col gap-1 text-sm">
            {t("auth.passwordLabel")}
            <Input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />
          </label>
          {passwordWrong && (
            <p className="text-sm text-destructive">{t("auth.verifyPasswordIncorrect")}</p>
          )}
          <Button type="submit" disabled={isVerifying}>
            {t("auth.verifyButton")}
          </Button>
        </form>
        <p className="text-sm text-muted-foreground">
          {t("auth.verifyNotYourAccountHint")}{" "}
          <Link href="/login" className="font-medium text-primary hover:underline">
            {t("auth.verifyGoToLoginLink")}
          </Link>
        </p>
      </div>
    );
  }
  if (resendSent) {
    return <p className="text-sm">{t("auth.resendVerificationSentMessage")}</p>;
  }
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-destructive">{t("auth.verifyInvalidMessage")}</p>
      <form onSubmit={submitResend} className="flex flex-col gap-3">
        <label className="flex flex-col gap-1 text-sm">
          {t("auth.emailLabel")}
          <Input
            type="email"
            value={resendEmail}
            onChange={(event) => setResendEmail(event.target.value)}
            required
          />
        </label>
        <Button type="submit" disabled={isResending}>
          {t("auth.resendVerificationButton")}
        </Button>
      </form>
    </div>
  );
}

export function VerifyEmailContent() {
  return (
    <React.Suspense fallback={null}>
      <VerifyEmailStatus />
    </React.Suspense>
  );
}
