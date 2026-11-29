// frontend/src/app/revert-email-change/page.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import { getInstanceConfig } from "@/lib/config";
import { AppHeader } from "@/components/app-header";
import { RevertEmailChangeContent } from "./revert-email-change-content";

export default function RevertEmailChangePage() {
  const config = getInstanceConfig();
  return (
    <>
      <AppHeader instanceName={config.instanceName} logoPath={config.logoPath} />
      <main className="mx-auto max-w-2xl p-4">
        <RevertEmailChangeContent />
      </main>
    </>
  );
}
