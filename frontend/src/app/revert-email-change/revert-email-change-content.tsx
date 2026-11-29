// frontend/src/app/revert-email-change/revert-email-change-content.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import { Button } from "@/components/ui/button";
import { useTranslation } from "@/lib/i18n/provider";

type Status = "idle" | "reverted" | "conflict" | "error";

function RevertEmailChangeInner() {
  const { t } = useTranslation();
  const searchParams = useSearchParams();
  const token = searchParams.get("token") ?? "";
  const [status, setStatus] = React.useState<Status>(token ? "idle" : "error");
  const [isSubmitting, setIsSubmitting] = React.useState(false);

  // Only on an explicit click: mail scanners that open links must not undo
  // the change on their own.
  const revert = async () => {
    setIsSubmitting(true);
    try {
      const response = await fetch("/api/account/email/revert", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ token }),
      });
      if (response.ok) setStatus("reverted");
      else setStatus(response.status === 409 ? "conflict" : "error");
    } catch {
      setStatus("error");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <section className="flex flex-col gap-3">
      <h1 className="text-xl font-semibold">{t("account.revertEmailChangeHeading")}</h1>
      {status === "reverted" && (
        <p className="text-sm">{t("account.revertEmailChangeSuccessMessage")}</p>
      )}
      {status === "conflict" && (
        <p className="text-sm text-destructive">{t("account.revertEmailChangeConflictMessage")}</p>
      )}
      {status === "error" && (
        <p className="text-sm text-destructive">{t("account.revertEmailChangeErrorMessage")}</p>
      )}
      {status === "idle" && (
        <>
          <p className="text-sm">{t("account.revertEmailChangeDescription")}</p>
          <Button onClick={revert} disabled={isSubmitting} className="self-start">
            {t("account.revertEmailChangeButton")}
          </Button>
        </>
      )}
    </section>
  );
}

export function RevertEmailChangeContent() {
  return (
    <React.Suspense fallback={null}>
      <RevertEmailChangeInner />
    </React.Suspense>
  );
}
