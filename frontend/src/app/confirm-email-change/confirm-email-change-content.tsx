// frontend/src/app/confirm-email-change/confirm-email-change-content.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import { Button } from "@/components/ui/button";
import { interpolate } from "@/lib/i18n/interpolate";
import { useTranslation } from "@/lib/i18n/provider";

function ConfirmEmailChangeInner() {
  const { t } = useTranslation();
  const searchParams = useSearchParams();
  const token = searchParams.get("token") ?? "";
  const email = searchParams.get("email") ?? "";
  const [status, setStatus] = React.useState<"idle" | "success" | "error">(
    token && email ? "idle" : "error",
  );
  const [isSubmitting, setIsSubmitting] = React.useState(false);

  // Only on an explicit click: confirming ends every other sign-in and mails
  // the previous address, and mail scanners open links on their own.
  const confirm = async () => {
    setIsSubmitting(true);
    try {
      const response = await fetch("/api/account/email/confirm", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ token, email }),
      });
      setStatus(response.ok ? "success" : "error");
    } catch {
      setStatus("error");
    } finally {
      setIsSubmitting(false);
    }
  };

  if (status === "success") {
    return <p className="text-sm">{t("account.confirmEmailChangeSuccessMessage")}</p>;
  }
  if (status === "error") {
    return <p className="text-sm text-red-600">{t("account.confirmEmailChangeErrorMessage")}</p>;
  }
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm">{interpolate(t("account.confirmEmailChangePrompt"), { email })}</p>
      <Button onClick={confirm} disabled={isSubmitting} className="self-start">
        {t("account.confirmEmailChangeButton")}
      </Button>
    </div>
  );
}

export function ConfirmEmailChangeContent() {
  return (
    <React.Suspense fallback={null}>
      <ConfirmEmailChangeInner />
    </React.Suspense>
  );
}
