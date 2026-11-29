// frontend/src/components/auth/new-password-input.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

"use client";

import * as React from "react";
import { Input } from "@/components/ui/input";
import { useTranslation } from "@/lib/i18n/provider";
import type { TranslationKey } from "@/lib/i18n/dictionary-keys";
import { PASSWORD_MIN_LENGTH } from "@/lib/password-policy";

// The field for a password someone chooses, with the password policy
// (REQ-SEC-007) as its description and a refusal from the server below it.
export function NewPasswordInput({
  label, value, onChange, refusal,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  refusal: TranslationKey | null;
}) {
  const { t } = useTranslation();
  const hintId = React.useId();
  return (
    <div className="flex flex-col gap-1">
      <label className="flex flex-col gap-1 text-sm">
        {label}
        <Input
          type="password" autoComplete="new-password" value={value}
          onChange={(event) => onChange(event.target.value)}
          minLength={PASSWORD_MIN_LENGTH} required aria-describedby={hintId}
          aria-invalid={refusal !== null || undefined}
        />
      </label>
      {/* Outside the label, so it describes the field without renaming it. */}
      <p id={hintId} className="text-xs text-muted-foreground">
        {t("auth.passwordPolicy.hint")}
      </p>
      {refusal !== null && <p className="text-sm text-destructive">{t(refusal)}</p>}
    </div>
  );
}
