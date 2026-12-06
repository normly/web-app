// frontend/src/app/magic-link/magic-link-page-content.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AuthSplitLayout } from "@/components/auth/auth-split-layout";
import { BlockedNotice } from "@/components/auth/blocked-notice";
import { MagicLinkForm } from "@/components/auth/magic-link-form";
import { Button } from "@/components/ui/button";
import { useTranslation } from "@/lib/i18n/provider";

function MagicLinkConfirm({ token, contact }: { token: string; contact: string | null }) {
  const router = useRouter();
  const { t } = useTranslation();
  const [status, setStatus] = React.useState<"ready" | "confirming" | "error" | "blocked">(
    "ready",
  );

  // Only on an explicit click: link checkers in mail gateways open links and
  // may run scripts, and the link works once (REQ-SEC-014).
  const confirm = async () => {
    setStatus("confirming");
    try {
      const response = await fetch("/api/auth/magic-link/confirm", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ token }),
      });
      if (response.ok) {
        router.push("/");
        return;
      }
      const body = await response.json().catch(() => ({}));
      setStatus(body.detail === "account_blocked" ? "blocked" : "error");
    } catch {
      setStatus("error");
    }
  };

  if (status === "blocked") {
    return <BlockedNotice contact={contact} />;
  }
  if (status === "error") {
    return <p className="text-sm text-destructive">{t("auth.magicLinkInvalidMessage")}</p>;
  }
  if (status === "confirming") {
    return <p className="text-sm text-muted-foreground">{t("auth.magicLinkConfirmingMessage")}</p>;
  }
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm">{t("auth.magicLinkConfirmPrompt")}</p>
      <Button onClick={confirm}>{t("auth.magicLinkConfirmButton")}</Button>
    </div>
  );
}

function MagicLinkPageBody({ contact }: { contact: string | null }) {
  const { t } = useTranslation();
  const searchParams = useSearchParams();
  const token = searchParams.get("token");

  return (
    <AuthSplitLayout
      headingKey="auth.magicLinkPageHeading"
      descriptionKey={token ? undefined : "auth.magicLinkPageDescription"}
    >
      {token ? (
        <MagicLinkConfirm token={token} contact={contact} />
      ) : (
        <>
          <MagicLinkForm />
          <Link
            href="/login"
            className="text-sm text-muted-foreground hover:text-foreground"
          >
            {t("auth.backToLogin")}
          </Link>
        </>
      )}
    </AuthSplitLayout>
  );
}

export function MagicLinkPageContent({ contact = null }: { contact?: string | null }) {
  return (
    <React.Suspense fallback={null}>
      <MagicLinkPageBody contact={contact} />
    </React.Suspense>
  );
}
