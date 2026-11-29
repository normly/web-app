// frontend/src/components/account/password-section.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

"use client";

import * as React from "react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useTranslation } from "@/lib/i18n/provider";
import type { TranslationKey } from "@/lib/i18n/dictionary-keys";
import { passwordRefusalMessage } from "@/lib/password-policy";
import { NewPasswordInput } from "@/components/auth/new-password-input";

export function PasswordSection() {
  const { t } = useTranslation();
  const [currentPassword, setCurrentPassword] = React.useState("");
  const [newPassword, setNewPassword] = React.useState("");
  const [status, setStatus] = React.useState<"idle" | "success" | "reauthRequired" | "error">(
    "idle",
  );
  const [refusal, setRefusal] = React.useState<TranslationKey | null>(null);
  const [isSubmitting, setIsSubmitting] = React.useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setIsSubmitting(true);
    setRefusal(null);
    try {
      const response = await fetch("/api/account/password", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          current_password: currentPassword || null, new_password: newPassword,
        }),
      });
      if (response.ok) {
        setStatus("success");
        setCurrentPassword("");
        setNewPassword("");
        return;
      }
      const message = await passwordRefusalMessage(response.clone());
      if (message !== null) {
        setRefusal(message);
        setStatus("idle");
        return;
      }
      // An account without a password sets one only after a fresh sign-in.
      const body = await response.json().catch(() => ({}));
      setStatus(body.detail === "reauthentication_required" ? "reauthRequired" : "error");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold">{t("account.passwordTitle")}</h2>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <label className="flex flex-col gap-1 text-sm">
          {t("account.currentPasswordLabel")}
          <Input
            type="password" value={currentPassword}
            onChange={(event) => setCurrentPassword(event.target.value)}
          />
        </label>
        <NewPasswordInput
          label={t("account.newPasswordLabel")} value={newPassword} onChange={setNewPassword}
          refusal={refusal}
        />
        {status === "success" && (
          <p className="text-sm">{t("account.passwordChangedMessage")}</p>
        )}
        {status === "reauthRequired" && (
          <p className="text-sm text-destructive">{t("account.passwordReauthRequired")}</p>
        )}
        {status === "error" && (
          <p className="text-sm text-destructive">{t("account.passwordChangeError")}</p>
        )}
        <Button type="submit" disabled={isSubmitting} className="self-start">
          {t("account.changePasswordButton")}
        </Button>
      </form>
    </section>
  );
}
