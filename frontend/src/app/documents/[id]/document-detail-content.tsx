// frontend/src/app/documents/[id]/document-detail-content.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

"use client";

import * as React from "react";
import Link from "next/link";
import { Heart } from "lucide-react";
import { CircleCheck, CircleX } from "lucide-react";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { useTranslation } from "@/lib/i18n/provider";
import type { TranslationKey } from "@/lib/i18n/dictionary-keys";
import { useJurisdiction } from "@/lib/jurisdiction/provider";
import { useAccountSession } from "@/lib/use-account-session";
import { cn } from "@/lib/utils";

interface DocumentDetail {
  id: string;
  origin_issuer: string;
  origin_number: string;
  designations: { designation: string; is_primary: boolean }[];
  titles: { language: string; title: string }[];
  source: { publisher: string; retrieval_path: string };
}

interface RawEdge {
  edge_type: string;
  to_document_id: string;
}

interface ResolvedEdge extends RawEdge {
  label: string;
}

interface ValiditySummary {
  status: "valid" | "replaced" | "withdrawn";
}

interface WorkStructureEntry {
  document_id: string;
  origin_issuer: string;
  origin_number: string;
  edition: string;
  designation: string | null;
  status: "valid" | "replaced" | "withdrawn";
}

interface WorkStructure {
  work_id: string;
  editions: WorkStructureEntry[];
  national_adoptions: WorkStructureEntry[];
}

interface RightsClassification {
  jurisdiction: string;
  may_process: boolean;
  may_index_fulltext: boolean;
  may_cite_passages: boolean;
  may_export_free: boolean;
  legal_basis_reference: string;
}

interface SegmentView {
  id: string;
  sequence_number: number;
  heading: string | null;
  text: string;
}

// Work-internal edge types are shown structurally via the edition-history and
// national-adoptions sections instead -- they must not also appear as
// generic References-list badges.
const WORK_INTERNAL_EDGE_TYPES = new Set(["replaces", "withdrawn_by", "adopted_from"]);

const EDGE_TYPE_KEYS: Record<string, TranslationKey> = {
  references: "edgeType.references",
  replaces: "edgeType.replaces",
  withdrawn_by: "edgeType.withdrawn_by",
  based_on_law: "edgeType.based_on_law",
  adopted_from: "edgeType.adopted_from",
};

const VALIDITY_KEYS: Record<string, TranslationKey> = {
  valid: "validity.valid",
  replaced: "validity.replaced",
  withdrawn: "validity.withdrawn",
};

function entryLabel(entry: WorkStructureEntry): string {
  return entry.designation ?? `${entry.origin_issuer} ${entry.origin_number}`;
}

export function DocumentDetailContent({ documentId }: { documentId: string }) {
  const { t } = useTranslation();
  const { jurisdiction } = useJurisdiction();
  const { account } = useAccountSession();
  const [documentDetail, setDocumentDetail] = React.useState<DocumentDetail | null>(null);
  const [edges, setEdges] = React.useState<ResolvedEdge[]>([]);
  const [validity, setValidity] = React.useState<ValiditySummary | null>(null);
  const [workStructure, setWorkStructure] = React.useState<WorkStructure | null>(null);
  const [rights, setRights] = React.useState<RightsClassification | null>(null);
  const [segments, setSegments] = React.useState<SegmentView[] | null>(null);
  const [highlightedSegmentId, setHighlightedSegmentId] = React.useState<string | null>(null);
  const [notFound, setNotFound] = React.useState(false);
  const [isWatched, setIsWatched] = React.useState(false);
  const [isTogglingWatch, setIsTogglingWatch] = React.useState(false);
  const [watchError, setWatchError] = React.useState(false);
  // Set once a click changed the watchlist: the initial list, if it answers
  // only then, may predate the change and must not overwrite it.
  const watchChangedRef = React.useRef(false);

  React.useEffect(() => {
    let cancelled = false;
    const query = `?jurisdiction=${encodeURIComponent(jurisdiction)}`;

    async function load() {
      const [
        documentResponse,
        edgesResponse,
        validityResponse,
        workResponse,
        rightsResponse,
        segmentsResponse,
      ] =
        await Promise.all([
          fetch(`/api/documents/${documentId}${query}`),
          fetch(`/api/documents/${documentId}/edges${query}`),
          fetch(`/api/documents/${documentId}/validity${query}`),
          fetch(`/api/documents/${documentId}/work${query}`),
          fetch(`/api/documents/${documentId}/rights${query}`),
          fetch(`/api/documents/${documentId}/segments${query}`),
        ]);
      if (cancelled) return;

      if (documentResponse.status === 404) {
        setNotFound(true);
        return;
      }
      setDocumentDetail(await documentResponse.json());
      setValidity(validityResponse.ok ? await validityResponse.json() : null);
      setWorkStructure(workResponse.ok ? await workResponse.json() : null);
      setRights(rightsResponse.ok ? await rightsResponse.json() : null);
      setSegments(segmentsResponse.ok ? await segmentsResponse.json() : null);

      const rawEdges: RawEdge[] = edgesResponse.ok ? await edgesResponse.json() : [];
      const referenceEdges = rawEdges.filter((edge) => !WORK_INTERNAL_EDGE_TYPES.has(edge.edge_type));
      const resolved = await Promise.all(
        referenceEdges.map(async (edge): Promise<ResolvedEdge> => {
          try {
            const targetResponse = await fetch(
              `/api/documents/${edge.to_document_id}${query}`,
            );
            const target = await targetResponse.json();
            const label =
              target.designations?.find((d: { is_primary: boolean }) => d.is_primary)
                ?.designation ?? edge.to_document_id;
            return { ...edge, label };
          } catch {
            return { ...edge, label: edge.to_document_id };
          }
        }),
      );
      if (!cancelled) setEdges(resolved);
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [documentId, jurisdiction]);

  // A citation chip links to /documents/{id}#segment-{id}. The segments
  // arrive after the first render, so the browser's own jump to the anchor
  // finds nothing; this scrolls once they exist and marks the target.
  React.useEffect(() => {
    if (!segments || segments.length === 0) return;
    const prefix = "#segment-";
    if (!window.location.hash.startsWith(prefix)) return;
    const segmentId = decodeURIComponent(window.location.hash.slice(prefix.length));
    const element = document.getElementById(`segment-${segmentId}`);
    if (!element) return;
    setHighlightedSegmentId(segmentId);
    element.scrollIntoView?.({ block: "start" });
  }, [segments]);

  React.useEffect(() => {
    watchChangedRef.current = false;
    if (!account || !workStructure) {
      setIsWatched(false);
      return;
    }
    let cancelled = false;
    fetch("/api/account/watchlist")
      .then((response) => (response.ok ? response.json() : []))
      .then((entries: { workId: string }[]) => {
        if (!cancelled && !watchChangedRef.current) {
          setIsWatched(entries.some((entry) => entry.workId === workStructure.work_id));
        }
      })
      .catch(() => {
        if (!cancelled && !watchChangedRef.current) setIsWatched(false);
      });
    return () => {
      cancelled = true;
    };
  }, [account, workStructure]);

  const toggleWatch = async () => {
    if (!workStructure) return;
    setIsTogglingWatch(true);
    try {
      if (isWatched) {
        const response = await fetch(`/api/account/watchlist/${workStructure.work_id}`, {
          method: "DELETE",
        });
        if (response.ok) {
          watchChangedRef.current = true;
          setIsWatched(false);
          setWatchError(false);
        } else {
          setWatchError(true);
        }
      } else {
        const response = await fetch("/api/account/watchlist", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ workId: workStructure.work_id }),
        });
        if (response.ok) {
          watchChangedRef.current = true;
          setIsWatched(true);
          setWatchError(false);
        } else {
          setWatchError(true);
        }
      }
    } catch {
      setWatchError(true);
    } finally {
      setIsTogglingWatch(false);
    }
  };

  if (notFound) {
    return <p>{t("search.notFound")}</p>;
  }
  if (documentDetail === null) {
    return null;
  }

  const primaryDesignation =
    documentDetail.designations.find((d) => d.is_primary)?.designation ??
    `${documentDetail.origin_issuer} ${documentDetail.origin_number}`;
  const primaryTitle = documentDetail.titles[0]?.title;

  return (
    <div>
      <Breadcrumb>
        <BreadcrumbList>
          <BreadcrumbItem>
            <BreadcrumbLink asChild>
              <Link href="/search">{t("nav.search")}</Link>
            </BreadcrumbLink>
          </BreadcrumbItem>
          <BreadcrumbSeparator />
          <BreadcrumbItem>
            <BreadcrumbPage>{primaryDesignation}</BreadcrumbPage>
          </BreadcrumbItem>
        </BreadcrumbList>
      </Breadcrumb>

      <div className="mt-4 flex items-center gap-3">
        <h2 className="text-xl font-semibold">{primaryDesignation}</h2>
        {account && workStructure && (
          <div className="flex flex-col gap-1">
            <button
              type="button"
              onClick={toggleWatch}
              disabled={isTogglingWatch}
              aria-label={t(isWatched ? "documentDetail.removeFromWatchlist" : "documentDetail.addToWatchlist")}
              data-testid="watchlist-toggle"
            >
              <Heart className={isWatched ? "h-5 w-5 fill-current" : "h-5 w-5"} />
            </button>
          </div>
        )}
      </div>
      {watchError && (
        <p className="mt-1 text-sm text-destructive">{t("documentDetail.watchlistToggleError")}</p>
      )}
      {primaryTitle && <p className="mt-1 text-muted-foreground">{primaryTitle}</p>}

      {validity && (
        <Badge
          className="mt-3"
          variant={validity.status === "valid" ? "default" : "outline"}
          data-testid="validity-badge"
        >
          {t(VALIDITY_KEYS[validity.status])}
        </Badge>
      )}

      <div className="relative mt-8 grid gap-10 md:grid-cols-3">
        <div className="flex flex-col gap-6 md:col-span-2">
          {workStructure && workStructure.editions.length > 0 && (
            <div>
              <h3 className="font-medium">{t("documentDetail.editionsHeading")}</h3>
              <ul className="mt-2 flex flex-col gap-2" data-testid="edition-history-list">
                {workStructure.editions.map((entry) => (
                  <li
                    key={entry.document_id}
                    className="flex items-center gap-2 rounded-md border p-2"
                  >
                    <Badge variant={entry.status === "valid" ? "default" : "outline"}>
                      {t(VALIDITY_KEYS[entry.status])}
                    </Badge>
                    <Link href={`/documents/${entry.document_id}`} className="underline">
                      {entryLabel(entry)}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {workStructure && workStructure.national_adoptions.length > 0 && (
            <div>
              <h3 className="font-medium">{t("documentDetail.adoptionsHeading")}</h3>
              <ul className="mt-2 flex flex-col gap-2" data-testid="national-adoptions-list">
                {workStructure.national_adoptions.map((entry) => (
                  <li
                    key={entry.document_id}
                    className="flex items-center gap-2 rounded-md border p-2"
                  >
                    <Badge variant={entry.status === "valid" ? "default" : "outline"}>
                      {t(VALIDITY_KEYS[entry.status])}
                    </Badge>
                    <Link href={`/documents/${entry.document_id}`} className="underline">
                      {entryLabel(entry)}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {edges.length > 0 && (
            <div>
              <h3 className="font-medium">{t("documentDetail.referencesHeading")}</h3>
              <ul className="mt-2 flex flex-col gap-2" data-testid="references-list">
                {edges.map((edge) => (
                  <li
                    key={`${edge.edge_type}-${edge.to_document_id}`}
                    className="flex items-center gap-2 rounded-md border p-2"
                  >
                    <Badge variant="muted">{t(EDGE_TYPE_KEYS[edge.edge_type] ?? "edgeType.references")}</Badge>
                    <Link href={`/documents/${edge.to_document_id}`} className="underline">
                      {edge.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {segments !== null && (
            <div>
              <h3 className="font-medium">{t("documentDetail.textHeading")}</h3>
              {segments.length === 0 ? (
                <p className="mt-2 text-sm text-muted-foreground">
                  {t("documentDetail.textNotShown")}{" "}
                  <a
                    href={documentDetail.source.retrieval_path}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="underline"
                  >
                    {t("documentDetail.textOriginalSource")}
                  </a>
                </p>
              ) : (
                <div className="mt-2 flex flex-col gap-3" data-testid="segment-list">
                  {segments.map((segment) => {
                    const isHighlighted = segment.id === highlightedSegmentId;
                    return (
                      <section
                        key={segment.id}
                        id={`segment-${segment.id}`}
                        aria-current={isHighlighted ? "true" : undefined}
                        className={cn(
                          "scroll-mt-20 rounded-md border p-3",
                          isHighlighted && "border-primary bg-primary/10",
                        )}
                      >
                        {segment.heading && <h4 className="text-sm font-medium">{segment.heading}</h4>}
                        <p className="mt-1 whitespace-pre-wrap text-sm">{segment.text}</p>
                      </section>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="h-fit md:sticky md:top-20">
          {rights && (
            <div className="rounded-lg border p-4">
              <h3 className="mb-3 text-sm font-medium">{t("documentDetail.rightsHeading")}</h3>
              <ul className="flex flex-col gap-2 text-sm">
                <li className="flex items-center gap-2">
                  {rights.may_process ? (
                    <CircleCheck className="h-4 w-4 text-primary" />
                  ) : (
                    <CircleX className="h-4 w-4 text-muted-foreground" />
                  )}
                  {t("documentDetail.mayProcess")}
                </li>
                <li className="flex items-center gap-2">
                  {rights.may_index_fulltext ? (
                    <CircleCheck className="h-4 w-4 text-primary" />
                  ) : (
                    <CircleX className="h-4 w-4 text-muted-foreground" />
                  )}
                  {t("documentDetail.mayIndexFulltext")}
                </li>
                <li className="flex items-center gap-2">
                  {rights.may_cite_passages ? (
                    <CircleCheck className="h-4 w-4 text-primary" />
                  ) : (
                    <CircleX className="h-4 w-4 text-muted-foreground" />
                  )}
                  {t("documentDetail.mayCitePassages")}
                </li>
                <li className="flex items-center gap-2">
                  {rights.may_export_free ? (
                    <CircleCheck className="h-4 w-4 text-primary" />
                  ) : (
                    <CircleX className="h-4 w-4 text-muted-foreground" />
                  )}
                  {t("documentDetail.mayExportFree")}
                </li>
              </ul>
              <p className="mt-3 text-xs text-muted-foreground">{rights.legal_basis_reference}</p>
            </div>
          )}
          <Button asChild size="sm" className="w-full">
            <a href={documentDetail.source.retrieval_path} target="_blank" rel="noopener noreferrer">
              {documentDetail.source.publisher}
            </a>
          </Button>
        </div>
      </div>
    </div>
  );
}
