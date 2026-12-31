// frontend/src/app/reset-password/reset-password-content.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Button } from "@/components/ui/button";
import { useTranslation } from "@/lib/i18n/provider";
import type { TranslationKey } from "@/lib/i18n/dictionary-keys";
import { passwordRefusalMessage } from "@/lib/password-policy";
import { NewPasswordInput } from "@/components/auth/new-password-input";

function ResetPasswordForm() {
  const { t } = useTranslation();
  const searchParams = useSearchParams();
  const token = searchParams.get("token") ?? "";
  const [newPassword, setNewPassword] = React.useState("");
  const [status, setStatus] = React.useState<"idle" | "success" | "error">("idle");
  // A refused password leaves the link usable, so the form stays open.
  const [refusal, setRefusal] = React.useState<TranslationKey | null>(null);
  const [isSubmitting, setIsSubmitting] = React.useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setIsSubmitting(true);
    setRefusal(null);
    try {
      const response = await fetch("/api/auth/password-reset/confirm", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ token, new_password: newPassword }),
      });
      const message = response.ok ? null : await passwordRefusalMessage(response);
      setRefusal(message);
      setStatus(response.ok ? "success" : message !== null ? "idle" : "error");
    } finally {
      setIsSubmitting(false);
    }
  };

  if (!token) {
    return <p className="text-sm text-red-600">{t("auth.resetInvalidToken")}</p>;
  }
  if (status === "success") {
    return (
      <div className="flex flex-col gap-3">
        <p className="text-sm">{t("auth.resetSuccessMessage")}</p>
        <Button asChild>
          <Link href="/login">{t("auth.loginButton")}</Link>
        </Button>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <NewPasswordInput
        label={t("auth.resetNewPasswordLabel")} value={newPassword} onChange={setNewPassword}
        refusal={refusal}
      />
      {status === "error" && (
        <p className="text-sm text-red-600">{t("auth.resetInvalidToken")}</p>
      )}
      <Button type="submit" disabled={isSubmitting}>
        {t("auth.resetSubmitButton")}
      </Button>
    </form>
  );
}

export function ResetPasswordContent() {
  return (
    <React.Suspense fallback={null}>
      <ResetPasswordForm />
    </React.Suspense>
  );
}
