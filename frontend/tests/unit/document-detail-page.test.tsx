// frontend/tests/unit/document-detail-page.test.tsx
// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 normly contributors

import * as React from "react";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LocaleProvider } from "@/lib/i18n/provider";
import { JurisdictionProvider } from "@/lib/jurisdiction/provider";
import { DocumentDetailContent } from "@/app/documents/[id]/document-detail-content";
import DocumentDetailPage from "@/app/documents/[id]/page";

// Walks the React element tree returned by an (unrendered) Server Component
// to find a specific element type -- used below to verify DocumentDetailPage
// actually awaits its Promise-typed `params` (Next 16+) rather than reading
// `params.id` off the Promise synchronously, which would silently produce
// `documentId={undefined}` at runtime despite type-checking fine (see
// task-2-report.md for why `tsc`/`next build` don't catch this).
function findElementOfType(
  node: React.ReactNode,
  type: unknown,
): React.ReactElement | null {
  if (!React.isValidElement(node)) {
    return null;
  }
  if (node.type === type) {
    return node;
  }
  const children = (node.props as { children?: React.ReactNode }).children;
  if (Array.isArray(children)) {
    for (const child of children) {
      const found = findElementOfType(child, type);
      if (found) {
        return found;
      }
    }
    return null;
  }
  return findElementOfType(children, type);
}

const originalFetch = global.fetch;

function renderDetail(documentId: string) {
  return render(
    <LocaleProvider initialLocale="de">
      <JurisdictionProvider initialJurisdiction="DE">
        <DocumentDetailContent documentId={documentId} />
      </JurisdictionProvider>
    </LocaleProvider>,
  );
}

const DOCUMENT_ID = "11111111-1111-1111-1111-111111111111";
const EDGE_TARGET_ID = "22222222-2222-2222-2222-222222222222";
const WORK_ID = "33333333-3333-3333-3333-333333333333";
const REPLACED_EDITION_ID = "44444444-4444-4444-4444-444444444444";
const NATIONAL_ADOPTION_ID = "55555555-5555-5555-5555-555555555555";

function mockFetch(
  overrides: {
    work?: object;
    rights?: object;
    rightsStatus?: number;
    account?: object | null;
    watchlist?: object[];
    watchlistToggleStatus?: number;
    segments?: object[];
    segmentsStatus?: number;
  } = {},
) {
  global.fetch = vi.fn().mockImplementation((url: string, options?: RequestInit) => {
    if (url.includes("/api/auth/session")) {
      return Promise.resolve(
        new Response(JSON.stringify({ account: overrides.account ?? null }), { status: 200 }),
      );
    }
    if (url.includes("/api/account/watchlist")) {
      const method = options?.method ?? "GET";
      if (method !== "GET" && overrides.watchlistToggleStatus !== undefined) {
        return Promise.resolve(
          new Response(JSON.stringify({}), { status: overrides.watchlistToggleStatus }),
        );
      }
      return Promise.resolve(
        new Response(JSON.stringify(overrides.watchlist ?? []), { status: 200 }),
      );
    }
    if (url.includes(`/api/documents/${DOCUMENT_ID}/segments`)) {
      return Promise.resolve(
        new Response(JSON.stringify(overrides.segments ?? []), { status: overrides.segmentsStatus ?? 200 }),
      );
    }
    if (url.includes(`/api/documents/${DOCUMENT_ID}/edges`)) {
      return Promise.resolve(
        new Response(
          JSON.stringify([
            { edge_type: "references", to_document_id: EDGE_TARGET_ID },
            { edge_type: "replaces", to_document_id: REPLACED_EDITION_ID },
          ]),
          { status: 200 },
        ),
      );
    }
    if (url.includes(`/api/documents/${DOCUMENT_ID}/validity`)) {
      return Promise.resolve(new Response(JSON.stringify({ status: "valid" }), { status: 200 }));
    }
    if (url.includes(`/api/documents/${DOCUMENT_ID}/work`)) {
      return Promise.resolve(
        new Response(
          JSON.stringify(
            overrides.work ?? {
              work_id: WORK_ID,
              editions: [
                {
                  document_id: REPLACED_EDITION_ID, origin_issuer: "DIN",
                  origin_number: "EN ISO 9001", edition: "2015",
                  designation: "EN ISO 9001:2015", status: "replaced",
                },
                {
                  document_id: DOCUMENT_ID, origin_issuer: "DIN",
                  origin_number: "EN ISO 9001", edition: "2018",
                  designation: "EN ISO 9001:2018", status: "valid",
                },
              ],
              national_adoptions: [
                {
                  document_id: NATIONAL_ADOPTION_ID, origin_issuer: "BS",
                  origin_number: "EN ISO 9001", edition: "2018",
                  designation: "BS EN ISO 9001:2018", status: "valid",
                },
              ],
            },
          ),
          { status: 200 },
        ),
      );
    }
    if (url.includes(`/api/documents/${DOCUMENT_ID}/rights`)) {
      if (overrides.rightsStatus !== undefined) {
        return Promise.resolve(new Response(JSON.stringify({}), { status: overrides.rightsStatus }));
      }
      return Promise.resolve(
        new Response(
          JSON.stringify(
            overrides.rights ?? {
              jurisdiction: "DE", may_process: true, may_index_fulltext: true,
              may_cite_passages: true, may_export_free: false,
              legal_basis_reference: "§ 5 UrhG",
            },
          ),
          { status: 200 },
        ),
      );
    }
    if (url.includes(`/api/documents/${EDGE_TARGET_ID}`)) {
      return Promise.resolve(
        new Response(
          JSON.stringify({
            designations: [{ designation: "DIN EN ISO 9001", is_primary: true }],
          }),
          { status: 200 },
        ),
      );
    }
    // GET /api/documents/{DOCUMENT_ID}
    return Promise.resolve(
      new Response(
        JSON.stringify({
          id: DOCUMENT_ID, origin_issuer: "DIN", origin_number: "EN ISO 9001",
          designations: [{ designation: "EN ISO 9001:2018", is_primary: true }],
          titles: [{ language: "de", title: "Qualitätsmanagementsysteme" }],
          source: { publisher: "DIN", retrieval_path: "https://example.de" },
        }),
        { status: 200 },
      ),
    );
  });
}

describe("DocumentDetailContent", () => {
  afterEach(() => {
    global.fetch = originalFetch;
  });

  it("renders designation, title, validity, and a resolved reference link", async () => {
    mockFetch();

    renderDetail(DOCUMENT_ID);

    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "EN ISO 9001:2018" })).toBeInTheDocument(),
    );
    expect(screen.getByText("Qualitätsmanagementsysteme")).toBeInTheDocument();
    // "Gültig" legitimately renders twice: the top validity badge and the
    // current edition's entry in the edition-history list share the exact
    // same status label -- scope to the top-level badge to keep this
    // assertion's uniqueness+presence guarantee.
    expect(within(screen.getByTestId("validity-badge")).getByText("Gültig")).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByRole("link", { name: "DIN EN ISO 9001" })).toHaveAttribute(
        "href", `/documents/${EDGE_TARGET_ID}`,
      ),
    );
  });

  it("labels the breadcrumb's back link 'Suche' and links it to /search", async () => {
    mockFetch();

    renderDetail(DOCUMENT_ID);

    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "EN ISO 9001:2018" })).toBeInTheDocument(),
    );
    expect(screen.getByRole("link", { name: "Suche" })).toHaveAttribute("href", "/search");
  });

  it("shows a not-found message on a 404", async () => {
    global.fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({}), { status: 404 }));

    renderDetail(DOCUMENT_ID);

    await waitFor(() => expect(screen.getByText("Regelwerk nicht gefunden.")).toBeInTheDocument());
  });

  it("renders the edition history, marking the replaced edition and the current one", async () => {
    mockFetch();

    renderDetail(DOCUMENT_ID);

    await waitFor(() =>
      expect(screen.getByTestId("edition-history-list")).toBeInTheDocument(),
    );
    // Scoped to the edition-history list: the current edition's designation
    // ("EN ISO 9001:2018") also appears in the page heading, so an unscoped
    // query would find two matches.
    const editionHistory = within(screen.getByTestId("edition-history-list"));
    expect(editionHistory.getByText("EN ISO 9001:2015")).toBeInTheDocument();
    expect(editionHistory.getByText("EN ISO 9001:2018")).toBeInTheDocument();
  });

  it("renders national adoptions separately from the edition history", async () => {
    mockFetch();

    renderDetail(DOCUMENT_ID);

    await waitFor(() => expect(screen.getByText("BS EN ISO 9001:2018")).toBeInTheDocument());
  });

  it("does not show a Work-internal edge type in the references list", async () => {
    mockFetch();

    renderDetail(DOCUMENT_ID);

    await waitFor(() =>
      expect(screen.getByRole("link", { name: "DIN EN ISO 9001" })).toBeInTheDocument(),
    );
    // "replaces" is a Work-internal edge type -- it must appear only via the
    // edition-history section (asserted above), never as a References-list
    // badge for this edge type. Scoped to the references list because the
    // German label for edgeType.replaces ("Ersetzt") is identical to the
    // validity.replaced label legitimately shown on the replaced edition's
    // edition-history entry.
    const referencesList = within(screen.getByTestId("references-list"));
    expect(referencesList.queryByText("Ersetzt")).not.toBeInTheDocument();
  });

  it("renders the rights classification", async () => {
    mockFetch();

    renderDetail(DOCUMENT_ID);

    await waitFor(() => expect(screen.getByText("§ 5 UrhG")).toBeInTheDocument());
  });

  it("still shows the source link when the rights fetch fails", async () => {
    mockFetch({ rightsStatus: 500 });

    renderDetail(DOCUMENT_ID);

    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "EN ISO 9001:2018" })).toBeInTheDocument(),
    );
    expect(screen.getByRole("link", { name: "DIN" })).toHaveAttribute(
      "href", "https://example.de",
    );
  });

  it("shows no watchlist toggle for an anonymous visitor and never calls the watchlist API", async () => {
    mockFetch();

    renderDetail(DOCUMENT_ID);

    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "EN ISO 9001:2018" })).toBeInTheDocument(),
    );
    expect(screen.queryByTestId("watchlist-toggle")).not.toBeInTheDocument();
    expect(global.fetch).not.toHaveBeenCalledWith(expect.stringContaining("/api/account/watchlist"));
  });

  it("shows an empty heart for a logged-in visitor who has not favorited this Work, and adds it on click", async () => {
    mockFetch({
      account: {
        accountId: "acc-1", email: "a@example.de", firstName: null, lastName: null,
        hasAvatar: false, hasPassword: true, notificationPreference: "none",
      },
      watchlist: [],
    });

    renderDetail(DOCUMENT_ID);

    const toggle = await screen.findByTestId("watchlist-toggle");
    expect(toggle).toHaveAttribute("aria-label", "Zur Watchlist hinzufügen");

    fireEvent.click(toggle);

    // More than waitFor's default 1 s: a busy CI runner once took longer
    // to settle this full-page render (flaky, not a functional failure).
    await waitFor(() =>
      expect(global.fetch).toHaveBeenCalledWith(
        "/api/account/watchlist",
        expect.objectContaining({ method: "POST", body: JSON.stringify({ workId: WORK_ID }) }),
      ),
    { timeout: 3000 });
    await waitFor(() =>
      expect(screen.getByTestId("watchlist-toggle")).toHaveAttribute(
        "aria-label", "Von Watchlist entfernen",
      ),
    { timeout: 3000 });
  });

  it("keeps a click's result when the initial watchlist answer arrives after it", async () => {
    mockFetch({
      account: {
        accountId: "acc-1", email: "a@example.de", firstName: null, lastName: null,
        hasAvatar: false, hasPassword: true, notificationPreference: "none",
      },
    });
    const respond = global.fetch;
    let answerList!: (response: Response) => void;
    const list = new Promise<Response>((resolve) => { answerList = resolve; });
    global.fetch = vi.fn().mockImplementation((url: string, options?: RequestInit) =>
      url === "/api/account/watchlist" && !options?.method ? list : respond(url, options),
    );

    renderDetail(DOCUMENT_ID);

    fireEvent.click(await screen.findByTestId("watchlist-toggle"));
    await waitFor(() =>
      expect(screen.getByTestId("watchlist-toggle")).toHaveAttribute(
        "aria-label", "Von Watchlist entfernen",
      ),
    );

    // The list was read before the click, so it does not contain the Work yet.
    await act(async () => {
      answerList(new Response(JSON.stringify([]), { status: 200 }));
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
    expect(screen.getByTestId("watchlist-toggle")).toHaveAttribute(
      "aria-label", "Von Watchlist entfernen",
    );
  });

  it("places the watchlist toggle next to the title, not in the rights sidebar", async () => {
    mockFetch({
      account: {
        accountId: "acc-1", email: "a@example.de", firstName: null, lastName: null,
        hasAvatar: false, hasPassword: true, notificationPreference: "none",
      },
      watchlist: [],
    });

    renderDetail(DOCUMENT_ID);

    const heading = await screen.findByRole("heading", { name: "EN ISO 9001:2018" });
    const toggle = await screen.findByTestId("watchlist-toggle");
    // The heart must be a sibling of (or nested alongside) the title heading,
    // inside the same header block -- not inside the sidebar that holds the
    // rights checklist and the source link.
    expect(heading.parentElement).toContainElement(toggle);
  });

  it("shows a filled heart for a logged-in visitor who already favorited this Work, and removes it on click", async () => {
    mockFetch({
      account: {
        accountId: "acc-1", email: "a@example.de", firstName: null, lastName: null,
        hasAvatar: false, hasPassword: true, notificationPreference: "none",
      },
      watchlist: [{ workId: WORK_ID, createdAt: "2026-01-01T00:00:00Z" }],
    });

    renderDetail(DOCUMENT_ID);

    const toggle = await screen.findByTestId("watchlist-toggle");
    await waitFor(() => expect(toggle).toHaveAttribute("aria-label", "Von Watchlist entfernen"));

    fireEvent.click(toggle);

    await waitFor(() =>
      expect(global.fetch).toHaveBeenCalledWith(
        `/api/account/watchlist/${WORK_ID}`,
        expect.objectContaining({ method: "DELETE" }),
      ),
    );
  });

  it("keeps the previous heart state and shows an error when the add request fails", async () => {
    mockFetch({
      account: {
        accountId: "acc-1", email: "a@example.de", firstName: null, lastName: null,
        hasAvatar: false, hasPassword: true, notificationPreference: "none",
      },
      watchlist: [],
      watchlistToggleStatus: 500,
    });

    renderDetail(DOCUMENT_ID);

    const toggle = await screen.findByTestId("watchlist-toggle");
    expect(toggle).toHaveAttribute("aria-label", "Zur Watchlist hinzufügen");

    fireEvent.click(toggle);

    await waitFor(() =>
      expect(global.fetch).toHaveBeenCalledWith(
        "/api/account/watchlist",
        expect.objectContaining({ method: "POST", body: JSON.stringify({ workId: WORK_ID }) }),
      ),
    );

    await waitFor(() =>
      expect(
        screen.getByText("Aktion konnte nicht ausgeführt werden. Bitte versuche es erneut."),
      ).toBeInTheDocument(),
    );
    expect(screen.getByTestId("watchlist-toggle")).toHaveAttribute(
      "aria-label", "Zur Watchlist hinzufügen",
    );
  });
});

describe("DocumentDetailContent text section", () => {
  afterEach(() => {
    global.fetch = originalFetch;
    window.location.hash = "";
  });

  const SEGMENTS = [
    { id: "seg-1", sequence_number: 1, heading: "§ 1 Geltungsbereich", text: "Gilt für alle." },
    { id: "seg-2", sequence_number: 2, heading: "§ 2 Pflichten", text: "Der Unternehmer muss." },
  ];

  it("renders each segment with its anchor", async () => {
    mockFetch({ segments: SEGMENTS });
    renderDetail(DOCUMENT_ID);

    expect(await screen.findByText("§ 1 Geltungsbereich")).toBeInTheDocument();
    expect(document.getElementById("segment-seg-2")).toHaveTextContent("Der Unternehmer muss.");
  });

  it("highlights the segment named in the URL hash", async () => {
    window.location.hash = "#segment-seg-2";
    mockFetch({ segments: SEGMENTS });
    renderDetail(DOCUMENT_ID);

    await screen.findByText("§ 2 Pflichten");
    await waitFor(() =>
      expect(document.getElementById("segment-seg-2")).toHaveAttribute("aria-current", "true"),
    );
    expect(document.getElementById("segment-seg-1")).not.toHaveAttribute("aria-current");
  });

  it("explains when the text cannot be shown and links the original source", async () => {
    mockFetch({ segments: [] });
    renderDetail(DOCUMENT_ID);

    expect(
      await screen.findByText(/Der Text dieses Dokuments kann hier nicht angezeigt werden\./),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Zur Originalquelle" })).toHaveAttribute(
      "href",
      expect.stringMatching(/^https?:\/\//),
    );
  });

  it("hides the text section when the segments request fails", async () => {
    mockFetch({ segmentsStatus: 503 });
    renderDetail(DOCUMENT_ID);

    await screen.findByRole("heading", { level: 2 });
    expect(screen.queryByText("Text")).not.toBeInTheDocument();
  });
});

describe("DocumentDetailPage", () => {
  it("awaits the async route params and passes the resolved id to DocumentDetailContent", async () => {
    const element = await DocumentDetailPage({
      params: Promise.resolve({ id: "abc" }),
    });

    const contentElement = findElementOfType(element, DocumentDetailContent);

    expect(contentElement).not.toBeNull();
    expect((contentElement!.props as { documentId: string }).documentId).toBe("abc");
  });
});
