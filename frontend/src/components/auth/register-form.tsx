// frontend/src/components/auth/register-form.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

"use client";

import * as React from "react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { interpolate } from "@/lib/i18n/interpolate";
import { useTranslation } from "@/lib/i18n/provider";

// Registering does not sign in: the answer is the same for a new and an
// existing address, and the session comes with the verification link
// (REQ-SEC-006).
export function RegisterForm() {
  const { t } = useTranslation();
  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [error, setError] = React.useState<"none" | "generic" | "tooMany">("none");
  const [sentTo, setSentTo] = React.useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = React.useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("none");
    setIsSubmitting(true);
    try {
      const response = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (response.ok) {
        setSentTo(email);
      } else {
        setError(response.status === 429 ? "tooMany" : "generic");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  if (sentTo !== null) {
    return <p className="text-sm">{interpolate(t("auth.registerCheckEmail"), { email: sentTo })}</p>;
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <label className="flex flex-col gap-1 text-sm">
        {t("auth.emailLabel")}
        <Input
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          required
        />
      </label>
      <label className="flex flex-col gap-1 text-sm">
        {t("auth.passwordLabel")}
        <Input
          type="password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          required
        />
      </label>
      {error === "generic" && <p className="text-sm text-red-600">{t("auth.genericError")}</p>}
      {error === "tooMany" && <p className="text-sm text-red-600">{t("auth.tooManyAttempts")}</p>}
      <Button type="submit" disabled={isSubmitting}>
        {t("auth.registerButton")}
      </Button>
    </form>
  );
}
