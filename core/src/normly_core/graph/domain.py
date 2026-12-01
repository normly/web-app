# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from __future__ import annotations

import uuid
from collections.abc import Callable, Collection, Iterator, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import Any, Protocol


class LegalBasisCategory(str, Enum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"


class TdmOptOutResult(str, Enum):
    NONE_FOUND = "none_found"
    OPT_OUT_PRESENT = "opt_out_present"


class EdgeType(str, Enum):
    REFERENCES = "references"
    REPLACES = "replaces"
    WITHDRAWN_BY = "withdrawn_by"
    BASED_ON_LAW = "based_on_law"
    ADOPTED_FROM = "adopted_from"


class Layer(str, Enum):
    FREE = "free"
    COMMERCIAL = "commercial"


class AccountTokenPurpose(str, Enum):
    PASSWORD_RESET = "password_reset"
    EMAIL_VERIFICATION = "email_verification"
    MAGIC_LINK = "magic_link"
    EMAIL_CHANGE = "email_change"
    # Sent to the previous address after an email change: restores it.
    EMAIL_REVERT = "email_revert"


class Role(str, Enum):
    """Exactly one per account. Publisher and administrator include everything a user can do."""
    USER = "user"
    PUBLISHER = "publisher"
    ADMINISTRATOR = "administrator"


class BlockReason(str, Enum):
    BULK_RETRIEVAL = "bulk_retrieval"
    ABUSE = "abuse"
    TERMS_VIOLATION = "terms_violation"
    OTHER = "other"


class AdminAction(str, Enum):
    INVITATION_CREATED = "invitation_created"
    INVITATION_RESENT = "invitation_resent"
    INVITATION_WITHDRAWN = "invitation_withdrawn"
    INVITATION_ACCEPTED = "invitation_accepted"
    ROLE_CHANGED = "role_changed"
    PUBLISHER_CHANGED = "publisher_changed"
    ACCOUNT_BLOCKED = "account_blocked"
    ACCOUNT_UNBLOCKED = "account_unblocked"
    ACCOUNT_REMOVED = "account_removed"
    PUBLISHER_CREATED = "publisher_created"
    ADMINISTRATOR_GRANTED_CLI = "administrator_granted_cli"


class PublisherNameTakenError(Exception):
    def __init__(self, name: str):
        super().__init__(f"a publisher named {name!r} already exists")
        self.name = name


class WithdrawnDeliveryError(Exception):
    """
    Raised when an artifact would be created or updated on a delivery that is
    withdrawn or unknown.

    Without this guard a repeat ingestion run — which the idempotency rule
    requires to be safe — would re-create artifacts a publisher's withdrawal
    had just locked, and `classify()` would clear `revoked_at` outright. The
    withdrawal commitment depends on this staying closed.
    """

    def __init__(self, delivery_id: uuid.UUID):
        self.delivery_id = delivery_id
        super().__init__(f"delivery {delivery_id} is withdrawn or does not exist")


@dataclass(frozen=True)
class Source:
    id: uuid.UUID
    publisher: str
    retrieval_path: str
    legal_basis_category: LegalBasisCategory
    jurisdiction: str
    reviewed_at: date
    responsible_person: str
    commercial_catalog: bool
    contract_reference: str | None
    tdm_opt_out_checked_at: date | None
    tdm_opt_out_result: TdmOptOutResult | None


@dataclass(frozen=True)
class Delivery:
    id: uuid.UUID
    source_id: uuid.UUID
    content_hash: str
    ingested_at: datetime
    withdrawn_at: datetime | None


@dataclass(frozen=True)
class Document:
    id: uuid.UUID
    origin_issuer: str
    origin_number: str
    edition: str
    part: str | None
    work_id: uuid.UUID
    created_via_delivery_id: uuid.UUID
    created_at: datetime
    retired_at: datetime | None = None


@dataclass(frozen=True)
class DocumentDesignation:
    id: uuid.UUID
    document_id: uuid.UUID
    issuer: str
    designation: str
    language: str
    # If an adapter sets this, it MUST be a lexicographically-sortable
    # string whose sort order matches real chronological order (e.g.
    # ISO-8601 "YYYY-MM-DD", the only format any adapter emits today --
    # see the DGUV adapter's _normalise_issue_date()). This field is
    # compared with a plain `<` in
    # PostgresDocumentRepository.find_previous_edition (repositories.py) --
    # a non-sortable format there would silently produce a wrong result,
    # not an error.
    edition: str | None
    is_primary: bool
    delivery_id: uuid.UUID


@dataclass(frozen=True)
class DocumentTitle:
    id: uuid.UUID
    document_id: uuid.UUID
    language: str
    title: str
    delivery_id: uuid.UUID


@dataclass(frozen=True)
class Edge:
    id: uuid.UUID
    from_document_id: uuid.UUID
    to_document_id: uuid.UUID
    edge_type: EdgeType
    jurisdiction: str | None
    layer: Layer
    delivery_id: uuid.UUID
    revoked_at: datetime | None
    created_at: datetime


@dataclass(frozen=True)
class RightsClassification:
    document_id: uuid.UUID
    jurisdiction: str
    may_process: bool
    may_index_fulltext: bool
    may_cite_passages: bool
    may_export_free: bool
    legal_basis_reference: str
    classified_at: datetime
    classified_by: str
    delivery_id: uuid.UUID
    revoked_at: datetime | None


@dataclass(frozen=True)
class WorkStructureEntry:
    document_id: uuid.UUID
    origin_issuer: str
    origin_number: str
    edition: str
    designation: str | None
    status: str


@dataclass(frozen=True)
class WorkStructure:
    work_id: uuid.UUID
    editions: list[WorkStructureEntry]
    national_adoptions: list[WorkStructureEntry]


class SourceRepository(Protocol):
    def create_source(
        self,
        *,
        publisher: str,
        retrieval_path: str,
        legal_basis_category: LegalBasisCategory,
        jurisdiction: str,
        reviewed_at: date,
        responsible_person: str,
        commercial_catalog: bool = False,
        contract_reference: str | None = None,
        tdm_opt_out_checked_at: date | None = None,
        tdm_opt_out_result: TdmOptOutResult | None = None,
    ) -> Source: ...

    def get_source(self, source_id: uuid.UUID) -> Source | None: ...

    def find_by_publisher(self, publisher: str) -> Source | None: ...


class DeliveryRepository(Protocol):
    def record_delivery(
        self, *, source_id: uuid.UUID, content_hash: str, ingested_at: datetime
    ) -> Delivery: ...

    def get_delivery(self, delivery_id: uuid.UUID) -> Delivery | None: ...

    def find_delivery(self, source_id: uuid.UUID, content_hash: str) -> Delivery | None: ...

    def revoke_delivery(self, delivery_id: uuid.UUID) -> None: ...


class DocumentRepository(Protocol):
    """
    The rights-gated read and write surface for document nodes.

    Every read declared here takes a jurisdiction and filters through
    `rights_classification`; there is deliberately no method that returns
    documents unfiltered.

    `PostgresDocumentRepository` additionally carries six ungated methods
    that are **not** part of this Protocol and must not be treated as
    content-serving API: `get_document_unchecked` (existence check for
    pipeline and administrative use, e.g. proving a document node survived a
    delivery revocation), `list_documents_for_work_unchecked` (every Document
    for a Work, regardless of jurisdiction or rights classification —
    notify-watchers, Task 6; batch variants `documents_for_works_unchecked` and
    `documents_by_ids_unchecked` serve the personal-data export and return
    identifiers only), `list_designations` and `list_titles` (identity
    resolution and pipeline metadata — designations are the identity of a node
    across national adoptions, independent of any rights question). They are
    internal implementation methods.

    Exception: `get_document_unchecked` may be invoked by a public-facing read
    path only as a pure existence check—to decide 404 vs. content, e.g.
    distinguishing "no such document" from "document exists but has no visible
    content in this jurisdiction"—provided its result is never exposed in a
    response body or used to reveal anything about rights-gated content.

    Any public-facing read path — the API sub-project above all — MUST use
    `get_document_for_jurisdiction` / `list_documents_for_jurisdiction`.
    """

    def create_document(
        self,
        *,
        origin_issuer: str,
        origin_number: str,
        edition: str,
        part: str | None,
        delivery_id: uuid.UUID,
        work_id: uuid.UUID | None = None,
    ) -> Document:
        """
        `work_id` is the pipeline's explicit assignment when an ingestion
        signal (REPLACES/WITHDRAWN_BY/ADOPTED_FROM to a known document)
        resolved one -- see `normly_core.pipeline.work_assignment`. Omitted,
        the repository creates a fresh 1:1 Work for this document, which is
        the correct default whenever nothing links it to an existing one.
        """
        ...

    def add_designation(
        self,
        *,
        document_id: uuid.UUID,
        issuer: str,
        designation: str,
        language: str,
        edition: str | None,
        is_primary: bool,
        delivery_id: uuid.UUID,
    ) -> DocumentDesignation: ...

    def add_title(
        self, *, document_id: uuid.UUID, language: str, title: str, delivery_id: uuid.UUID
    ) -> DocumentTitle: ...

    def get_document_for_jurisdiction(
        self, document_id: uuid.UUID, jurisdiction: str
    ) -> Document | None: ...

    def list_documents_for_jurisdiction(self, jurisdiction: str) -> list[Document]: ...

    def search_documents_for_jurisdiction(
        self, jurisdiction: str, *, q: str | None = None, issuer: str | None = None,
        limit: int = 20, offset: int = 0,
    ) -> tuple[list[Document], int]:
        """
        Free-text (designation/title, case-insensitive substring) and/or
        issuer-filtered listing, paginated. Returns (page, total_matching) --
        `total` reflects the full filtered set, not just this page's length.
        An empty q and issuer returns the whole jurisdiction, paginated --
        this is also how "browse by issuer" and "browse everything" work,
        without a separate method.
        """
        ...

    def search_works_for_jurisdiction(
        self, jurisdiction: str, *, q: str | None = None, issuer: str | None = None,
        query_vector: list[float] | None = None, embedding_model_name: str | None = None,
        limit: int = 20, offset: int = 0,
    ) -> tuple[list[WorkSearchHit], int]:
        """
        Hybrid, Work-grouped search: exact ILIKE matches on designation/title
        (Tier 1, via search_documents_for_jurisdiction) rank first, then
        documents ranked by cosine distance to `query_vector` (Tier 2) fill
        the rest. Both tiers are deduplicated by work_id -- exactly one hit
        per Work, led by its best-ranked Document. `total` counts distinct
        Works matched, not raw document rows.

        `query_vector` must already be computed (via
        `EmbeddingModel.embed_query`) by the caller -- this repository never
        calls the embedding model itself. `embedding_model_name` is required
        whenever `query_vector` is given (mixing vectors from different
        models in one ORDER BY compares distances from unrelated vector
        spaces); if either is omitted, Tier 2 is skipped and this behaves as
        Tier-1-only, Work-grouped search.
        """
        ...

    def list_exportable_documents_for_jurisdiction(self, jurisdiction: str) -> list[Document]:
        """
        Stricter than `list_documents_for_jurisdiction`: additionally requires
        `may_export_free=True`. A document may be processable/servable in a
        jurisdiction (`may_process=True`) without being licensed for
        redistribution in the public free-tier export — e.g. content received
        under a contract that permits internal processing but not
        republication. This is the correct method for any public/free-tier
        export or dump; never for internal/authenticated content-serving
        reads, which should keep using `get_document_for_jurisdiction` /
        `list_documents_for_jurisdiction`.
        """
        ...

    def find_by_designation(
        self, issuer: str, designation: str, edition: str | None = None
    ) -> Document | None: ...

    def find_previous_edition(
        self, issuer: str, designation: str, before_edition: str
    ) -> Document | None:
        """
        The edition immediately preceding `before_edition` for this
        (issuer, designation) -- the greatest `edition` value strictly less
        than `before_edition` among that designation's other documents, or
        None if none exists (including when `before_edition` is itself the
        oldest known edition).

        Unlike `find_by_designation`'s edition-less fallback (which answers
        "most recently INSERTED"), this answers "the true predecessor in
        edition order" -- out-of-order ingestion (an older archive edition
        arriving after its newer successor is already known) or same-
        transaction batches (where created_at ties are common) must not
        produce an inverted or nondeterministic REPLACES edge.
        """
        ...


def canonical_email(email: str) -> str:
    """
    The one spelling an account address is stored and compared in: trimmed and
    lower-cased. Mail providers treat the local part case-insensitively in
    practice, so `A@x.org` and `a@x.org` are one person and must be one account.
    """
    return email.strip().lower()


class RateLimitRepository(Protocol):
    """
    A generic, jurisdiction-independent request counter used to enforce
    REQ-ACC-003's anonymous quota. Not part of the graph model, but kept in
    the same repository layer as everything else that touches the database,
    per AGENTS.md's "Database access only through the repository layer".
    """

    def record_and_check(
        self, *, key: str, window_start: datetime, limit: int
    ) -> bool:
        """
        Atomically increments the request counter for `key` within the
        window starting at `window_start`, and reports whether the caller
        is still within `limit`. Returns True when the request should be
        allowed (count <= limit after incrementing), False when it should
        be rejected.
        """
        ...


class RightsRepository(Protocol):
    def classify(
        self,
        *,
        document_id: uuid.UUID,
        jurisdiction: str,
        may_process: bool,
        may_index_fulltext: bool,
        may_cite_passages: bool,
        may_export_free: bool,
        legal_basis_reference: str,
        classified_at: datetime,
        classified_by: str,
        delivery_id: uuid.UUID,
    ) -> RightsClassification: ...

    def get_classification(
        self, document_id: uuid.UUID, jurisdiction: str
    ) -> RightsClassification | None: ...


class EdgeRepository(Protocol):
    def create_edge(
        self,
        *,
        from_document_id: uuid.UUID,
        to_document_id: uuid.UUID,
        edge_type: EdgeType,
        jurisdiction: str | None,
        layer: Layer,
        delivery_id: uuid.UUID,
    ) -> Edge: ...

    def list_edges_for_jurisdiction(
        self, document_id: uuid.UUID, jurisdiction: str
    ) -> list[Edge]:
        """
        Outgoing edges (document_id == from_document_id), rights-gated on BOTH
        endpoints (may_process, unrevoked, matching jurisdiction) and nothing
        else. In particular this applies NO layer filter: COMMERCIAL-layer
        edges are returned.

        Callers in this repository: pipeline and processing code only. No HTTP
        endpoint may call this -- a public, anonymous caller would receive
        commercial-tier relationships. Public read paths use
        `list_free_layer_edges_for_jurisdiction`; the bulk export uses
        `list_exportable_edges_for_jurisdiction`.
        """
        ...

    def list_incoming_edges_for_jurisdiction(
        self, document_id: uuid.UUID, jurisdiction: str
    ) -> list[Edge]:
        """
        Incoming edges (document_id == to_document_id) -- e.g. the
        REPLACES/WITHDRAWN_BY edges a successor or withdrawal-notice document
        points at document_id. Same dual rights-gating as
        `list_edges_for_jurisdiction`, direction reversed, and likewise NO
        layer filter: COMMERCIAL-layer edges are returned.

        Callers in this repository: pipeline and processing code only. No HTTP
        endpoint may call this; the public validity endpoint uses
        `list_free_layer_incoming_edges_for_jurisdiction`.
        """
        ...

    def list_free_layer_edges_for_jurisdiction(
        self, document_id: uuid.UUID, jurisdiction: str
    ) -> list[Edge]:
        """
        `list_edges_for_jurisdiction` plus `layer == Layer.FREE`. Nothing else
        differs: same outgoing direction, same dual may_process gating, same
        ordering.

        This is the method for public, anonymous read paths that must not
        disclose commercial-tier relationships (REQ-GRAPH-002 reserves
        section-level references within licensed norms for the paid tier). It
        is deliberately NOT the bulk-export case: it does not require
        `may_export_free`, because "may this specific relationship be shown to
        a free-tier caller" is a narrower question than "is this document
        flagged for inclusion in the bulk dump". A document that is
        may_process=True but may_export_free=False still answers questions
        about itself over the API; it just does not appear in `/v1/export`.

        Caller in this repository: GET /v1/documents/{id}/edges.
        """
        ...

    def list_free_layer_incoming_edges_for_jurisdiction(
        self, document_id: uuid.UUID, jurisdiction: str
    ) -> list[Edge]:
        """
        `list_incoming_edges_for_jurisdiction` plus `layer == Layer.FREE`.
        Incoming direction (document_id == to_document_id), otherwise the same
        relationship to its sibling as
        `list_free_layer_edges_for_jurisdiction` has to
        `list_edges_for_jurisdiction` -- see there for why this is distinct
        from the `may_export_free`-gated export methods.

        Caller in this repository: GET /v1/documents/{id}/validity.
        """
        ...

    def list_exportable_edges_for_jurisdiction(
        self, document_id: uuid.UUID, jurisdiction: str
    ) -> list[Edge]:
        """
        `list_edges_for_jurisdiction` plus `layer == Layer.FREE` plus
        `may_export_free` on BOTH endpoints. The strictest of the four
        listings, and the only one that consults `may_export_free`.

        This is the bulk free-tier dump gate, not general public visibility:
        an endpoint answering about one document should use
        `list_free_layer_edges_for_jurisdiction` instead, which does not
        require the export flag.

        Caller in this repository: GET /v1/export.
        """
        ...

    def get_work_structure_for_jurisdiction(
        self, document_id: uuid.UUID, jurisdiction: str
    ) -> WorkStructure | None:
        """
        None if `document_id` is not visible in `jurisdiction` (same gate as
        get_document_for_jurisdiction). Otherwise: every Document sharing this
        document's work_id and visible in this jurisdiction, split into two
        lists by edge type among a BOUNDED set (this Work's documents and the
        edges between them only -- not an unbounded graph traversal, matches
        ADR-006's "graph queries stay shallow"):

        `editions` -- every Work member connected to `document_id` via a path
        of ONLY REPLACES/WITHDRAWN_BY edges (same-lineage chain, typically one
        issuer), including `document_id` itself -- UNLESS `document_id` is
        the only visible Work member, in which case both lists are empty
        (nothing to list itself against).

        `national_adoptions` -- every OTHER Work member (not in the editions
        chain). Together the two lists cover every visible Work member
        exactly once (or are both empty in the single-member case above).

        Each entry's `status` is computed the same way GET .../validity
        computes it for a single document: an entry with an incoming
        REPLACES edge (within this bounded edge set) is "replaced", an
        incoming WITHDRAWN_BY edge is "withdrawn", otherwise "valid".
        """
        ...


@dataclass(frozen=True)
class Segment:
    id: uuid.UUID
    document_id: uuid.UUID
    delivery_id: uuid.UUID
    sequence_number: int
    heading: str | None
    text: str
    language: str
    created_at: datetime


class SegmentRepository(Protocol):
    def add_segment(
        self,
        *,
        document_id: uuid.UUID,
        delivery_id: uuid.UUID,
        sequence_number: int,
        heading: str | None,
        text: str,
        language: str,
    ) -> tuple[Segment, bool]:
        """
        Store one segment; return it together with whether this call created it.

        The flag is what keeps a run summary honest: on the idempotent path the
        segment comes back unchanged and nothing was created.
        """
        ...

    def list_segments_for_jurisdiction(
        self, document_id: uuid.UUID, jurisdiction: str
    ) -> list[Segment]: ...

    def list_citable_segments_for_jurisdiction(
        self, document_id: uuid.UUID, jurisdiction: str
    ) -> list[Segment]:
        """Segments whose text may be shown to a reader (may_cite_passages)."""
        ...

    def list_segment_headings_for_jurisdiction(
        self, segment_ids: list[uuid.UUID], jurisdiction: str
    ) -> dict[uuid.UUID, str | None]:
        """Headings of the visible segments among segment_ids; others are absent."""
        ...

    def find_similar_segments_for_jurisdiction(
        self, query_vector: list[float], jurisdiction: str, model_name: str, limit: int = 5,
    ) -> list[Segment]: ...


@dataclass(frozen=True)
class Embedding:
    id: uuid.UUID
    segment_id: uuid.UUID
    delivery_id: uuid.UUID
    model_name: str
    vector: list[float]
    created_at: datetime


class EmbeddingRepository(Protocol):
    """
    The write surface for segment embeddings.

    `PostgresEmbeddingRepository` additionally carries `get_embedding_unchecked`,
    which is **not** part of this Protocol: it takes no jurisdiction and joins no
    rights classification, so it is a pipeline and administrative method, never a
    content-serving read — the same split `DocumentRepository` documents for
    `get_document_unchecked`.
    """

    def add_embedding(
        self,
        *,
        segment_id: uuid.UUID,
        delivery_id: uuid.UUID,
        model_name: str,
        vector: list[float],
    ) -> tuple[Embedding, bool]:
        """Store one embedding; return it and whether this call created it."""
        ...


@dataclass(frozen=True)
class DocumentEmbedding:
    id: uuid.UUID
    document_id: uuid.UUID
    model_name: str
    vector: list[float]
    delivery_id: uuid.UUID
    created_at: datetime


class DocumentEmbeddingRepository(Protocol):
    """
    The write surface for per-Document search embeddings.

    Unlike `EmbeddingRepository.add_embedding` (segment-scoped, create-if-
    absent -- segment text never changes, so no update is ever needed),
    `upsert_document_embedding` always (re)writes the vector: a Document's
    primary designation/title can change across re-ingestion, so the
    embedding must track it rather than freeze on the first value ever seen.
    """

    def upsert_document_embedding(
        self,
        *,
        document_id: uuid.UUID,
        delivery_id: uuid.UUID,
        model_name: str,
        vector: list[float],
    ) -> DocumentEmbedding: ...

    def list_documents_without_embedding(self, model_name: str) -> list[Document]:
        """
        Every Document with no DocumentEmbedding row for `model_name` yet.
        Pipeline/administrative method (used by the `backfill-document-
        embeddings` CLI command) -- nothing here is served to a public
        caller, it only decides what the backfill still has to do.
        """
        ...


@dataclass(frozen=True)
class WorkSearchHit:
    work_id: uuid.UUID
    best_match: Document
    other_editions_count: int


class WorkStatus(str, Enum):
    ACTIVE = "active"
    MERGED = "merged"


class WorkCreatedVia(str, Enum):
    AUTO_MATCHED = "auto_matched"
    MANUAL = "manual"


@dataclass(frozen=True)
class Work:
    id: uuid.UUID
    status: WorkStatus
    merged_into_work_id: uuid.UUID | None
    created_via: WorkCreatedVia
    created_at: datetime


class WorkRepository(Protocol):
    def create_work(self, *, created_via: WorkCreatedVia) -> Work: ...

    def get_work(self, work_id: uuid.UUID) -> Work | None:
        """
        Look up a Work by id. If it has been merged into another Work
        (`status == MERGED`), returns the target Work it was merged into
        instead -- callers never see a retired Work as if it were current.
        """
        ...


@dataclass(frozen=True)
class Watchlist:
    id: uuid.UUID
    account_id: uuid.UUID
    work_id: uuid.UUID
    created_at: datetime


class WatchlistRepository(Protocol):
    def add_watch(self, *, account_id: uuid.UUID, work_id: uuid.UUID) -> Watchlist:
        """Idempotent: a second call for the same pair returns the existing row."""
        ...

    def remove_watch(self, *, account_id: uuid.UUID, work_id: uuid.UUID) -> None:
        """Idempotent: no error if the pair is not currently watched."""
        ...

    def list_watches_for_account(self, account_id: uuid.UUID) -> list[Watchlist]: ...

    def list_all_watches(self) -> list[Watchlist]:
        """
        Every watch, across every account -- unscoped. The only caller is the
        notify-watchers CLI job (normly_core.notifications.detection), which
        must see every account's watches in a single run. No HTTP endpoint
        may call this.
        """
        ...


@dataclass(frozen=True)
class Notification:
    id: uuid.UUID
    account_id: uuid.UUID
    work_id: uuid.UUID
    trigger_type: NotificationTriggerType
    trigger_edge_id: uuid.UUID | None
    trigger_document_id: uuid.UUID | None
    trigger_jurisdiction: str | None
    may_process: bool | None
    may_index_fulltext: bool | None
    may_cite_passages: bool | None
    may_export_free: bool | None
    created_at: datetime
    read_at: datetime | None
    emailed_at: datetime | None


class NotificationRepository(Protocol):
    def create(
        self,
        *,
        account_id: uuid.UUID,
        work_id: uuid.UUID,
        trigger_type: NotificationTriggerType,
        trigger_edge_id: uuid.UUID | None,
        trigger_document_id: uuid.UUID | None,
        trigger_jurisdiction: str | None,
        may_process: bool | None,
        may_index_fulltext: bool | None,
        may_cite_passages: bool | None,
        may_export_free: bool | None,
        emailed_at: datetime | None,
    ) -> Notification: ...

    def list_for_account(self, account_id: uuid.UUID) -> list[Notification]:
        """Newest first -- the shape the in-app feed renders directly."""
        ...

    def mark_read(
        self, notification_id: uuid.UUID, *, account_id: uuid.UUID, read_at: datetime
    ) -> bool:
        """
        Sets read_at only when the row belongs to account_id. Returns True if
        a row was updated, False for a missing id or one owned by a
        different account -- the only thing stopping one account from
        marking another account's notification as read.
        """
        ...

    def delete_read_before(self, cutoff: datetime) -> int: ...

    def delete_unread_before(self, cutoff: datetime) -> int: ...


@dataclass(frozen=True)
class RightsNotificationBaseline:
    account_id: uuid.UUID
    work_id: uuid.UUID
    trigger_document_id: uuid.UUID
    trigger_jurisdiction: str
    may_process: bool
    may_index_fulltext: bool
    may_cite_passages: bool
    may_export_free: bool
    updated_at: datetime


class RightsNotificationBaselineRepository(Protocol):
    """
    Pure internal bookkeeping for the notify-watchers RIGHTS_CHANGE detector:
    the last rights state an account/work/document/jurisdiction tuple has
    already been diffed against. Deliberately separate from
    NotificationRepository -- a row here must never be exposed via any
    HTTP-reachable method or joined into a user-facing feed.
    """

    def get_baseline(
        self,
        *,
        account_id: uuid.UUID,
        work_id: uuid.UUID,
        trigger_document_id: uuid.UUID,
        trigger_jurisdiction: str,
    ) -> RightsNotificationBaseline | None: ...

    def upsert_baseline(
        self,
        *,
        account_id: uuid.UUID,
        work_id: uuid.UUID,
        trigger_document_id: uuid.UUID,
        trigger_jurisdiction: str,
        may_process: bool,
        may_index_fulltext: bool,
        may_cite_passages: bool,
        may_export_free: bool,
    ) -> RightsNotificationBaseline: ...


class NotifiedEdgeRepository(Protocol):
    """
    Pure internal bookkeeping for the notify-watchers NEW_EDITION/
    NATIONAL_ADOPTION dedup check. Deliberately separate from
    NotificationRepository so cleanup-notifications' deletion of read
    Notification rows never causes a re-notification -- a row here must
    never be exposed via any HTTP-reachable method or joined into a
    user-facing feed.
    """

    def has_been_notified(
        self,
        *,
        account_id: uuid.UUID,
        work_id: uuid.UUID,
        trigger_type: NotificationTriggerType,
        trigger_edge_id: uuid.UUID,
    ) -> bool: ...

    def mark_notified(
        self,
        *,
        account_id: uuid.UUID,
        work_id: uuid.UUID,
        trigger_type: NotificationTriggerType,
        trigger_edge_id: uuid.UUID,
    ) -> None: ...


class NotifiedRetirementRepository(Protocol):
    """
    Pure internal bookkeeping for the notify-watchers NO_LONGER_AVAILABLE
    dedup check. Like NotifiedEdgeRepository, kept apart from Notification so
    cleanup of read notifications never causes a re-notification. The
    retirement timestamp is part of the key: a retirement after a return of
    the document is a new event and notifies again.
    """

    def has_been_notified(
        self,
        *,
        account_id: uuid.UUID,
        work_id: uuid.UUID,
        document_id: uuid.UUID,
        retired_at: datetime,
    ) -> bool: ...

    def mark_notified(
        self,
        *,
        account_id: uuid.UUID,
        work_id: uuid.UUID,
        document_id: uuid.UUID,
        retired_at: datetime,
    ) -> None: ...


class ContradictoryWorkMergeError(Exception):
    def __init__(self, source_work_id: uuid.UUID, target_work_id: uuid.UUID):
        self.source_work_id = source_work_id
        self.target_work_id = target_work_id
        super().__init__(
            f"cannot merge work {source_work_id} into {target_work_id}: "
            "same work, or target is not active"
        )


class IdentityResolutionStatus(str, Enum):
    PENDING = "pending"
    RESOLVED = "resolved"
    REJECTED = "rejected"


class IdentityResolutionCaseType(str, Enum):
    NEW_DOCUMENT = "new_document"
    WORK_MERGE = "work_merge"


@dataclass(frozen=True)
class IdentityResolutionCase:
    id: uuid.UUID
    delivery_id: uuid.UUID
    case_type: IdentityResolutionCaseType
    raw_designation: str | None
    raw_issuer: str | None
    reason: str
    status: IdentityResolutionStatus
    resolved_document_id: uuid.UUID | None
    source_work_id: uuid.UUID | None
    target_work_id: uuid.UUID | None
    resolved_at: datetime | None
    resolved_by: str | None
    created_at: datetime


class IdentityResolutionRepository(Protocol):
    def enqueue_case(
        self,
        *,
        delivery_id: uuid.UUID,
        raw_designation: str,
        raw_issuer: str | None,
        reason: str,
    ) -> IdentityResolutionCase: ...

    def enqueue_work_merge_case(
        self,
        *,
        delivery_id: uuid.UUID,
        source_work_id: uuid.UUID,
        target_work_id: uuid.UUID,
        reason: str,
    ) -> IdentityResolutionCase: ...

    def list_pending_cases(self) -> list[IdentityResolutionCase]: ...

    def resolve_case(
        self, case_id: uuid.UUID, *, resolved_document_id: uuid.UUID, resolved_by: str
    ) -> IdentityResolutionCase: ...

    def resolve_work_merge_case(
        self, case_id: uuid.UUID, *, resolved_by: str
    ) -> IdentityResolutionCase:
        """
        Reassign every Document.work_id from the case's source_work_id to its
        target_work_id, mark the source Work MERGED, and mark the case
        RESOLVED. Raises ContradictoryWorkMergeError -- writing nothing -- if
        source_work_id == target_work_id or the target Work is not ACTIVE
        (already merged elsewhere).
        """
        ...

    def reject_case(
        self, case_id: uuid.UUID, *, resolved_by: str
    ) -> IdentityResolutionCase: ...


class ChatMessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"


class ChatAnswerType(str, Enum):
    STRUCTURAL = "structural"
    SYNTHESIS = "synthesis"
    FALLBACK = "fallback"


@dataclass(frozen=True)
class ChatSession:
    id: uuid.UUID
    session_token: str
    account_id: uuid.UUID | None
    jurisdiction: str
    language: str
    created_at: datetime
    title: str | None = None


@dataclass(frozen=True)
class ChatMessage:
    id: uuid.UUID
    session_id: uuid.UUID
    role: ChatMessageRole
    content: str
    answer_type: ChatAnswerType | None
    created_at: datetime


@dataclass(frozen=True)
class ChatMessageCitation:
    id: uuid.UUID
    message_id: uuid.UUID
    document_id: uuid.UUID
    segment_id: uuid.UUID | None
    paragraph_index: int | None = None


class ChatRepository(Protocol):
    """
    Chat session identity and message history.

    Only conversations of signed-in accounts are stored: `chat/` creates a
    session with the account id it verified over HTTP against `accounts/`
    (this repository has no opinion on accounts beyond storing the id).
    Rows without an account id are legacy data; the cleanup command deletes
    them. The user can delete one session or all of theirs.
    """

    def create_session(
        self, *, session_token: str, jurisdiction: str, language: str,
        created_at: datetime, account_id: uuid.UUID | None = None,
    ) -> ChatSession: ...

    def get_session_by_token(self, session_token: str) -> ChatSession | None: ...

    def get_session_for_account(
        self, session_id: uuid.UUID, account_id: uuid.UUID
    ) -> ChatSession | None:
        """The session only if it belongs to account_id; None for unknown and foreign ids alike."""
        ...

    def set_session_title(self, session_id: uuid.UUID, title: str) -> None: ...

    def first_user_messages_for_sessions(
        self, session_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, str]:
        """The earliest user message per session; sessions without one are absent."""
        ...

    def list_sessions_for_account(self, account_id: uuid.UUID) -> list[ChatSession]: ...

    def lock_chat_storage(self, account_id: uuid.UUID) -> None:
        """
        Serialises the account's stored-chat limit checks until the current
        transaction ends, so concurrent requests cannot both pass a count.
        """
        ...

    def count_sessions_created_since(self, account_id: uuid.UUID, since: datetime) -> int:
        """Sessions of the account created at or after `since` (REQ-SEC-010)."""
        ...

    def count_questions_since(self, account_id: uuid.UUID, since: datetime) -> int:
        """Questions (user messages) the account stored at or after `since`."""
        ...

    def delete_anonymous_chat_sessions(self) -> int:
        """Deletes every session without an account (legacy rows); returns the count."""
        ...

    def delete_chat_session(self, session_id: uuid.UUID, account_id: uuid.UUID) -> bool:
        """Deletes the session only if it belongs to account_id; True if deleted."""
        ...

    def delete_chat_session_by_id(self, session_id: uuid.UUID) -> bool:
        """
        Deletes the session whoever owns it. Internal: only the rollback replay
        of the deletion log uses it; requests must use delete_chat_session.
        """
        ...

    def delete_chat_sessions_for_account(self, account_id: uuid.UUID) -> int: ...

    def create_message(
        self, *, session_id: uuid.UUID, role: ChatMessageRole, content: str,
        answer_type: ChatAnswerType | None, created_at: datetime,
    ) -> ChatMessage: ...

    def list_messages_for_session(self, session_id: uuid.UUID) -> list[ChatMessage]: ...

    def add_citation(
        self, *, message_id: uuid.UUID, document_id: uuid.UUID,
        segment_id: uuid.UUID | None, paragraph_index: int | None = None,
    ) -> ChatMessageCitation: ...

    def citations_for_messages(
        self, message_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[ChatMessageCitation]]:
        """
        Citations of the given messages, grouped by message id (messages
        without citations are absent from the result).

        Deliberately ungated by rights classification: a citation row holds
        only two identifiers (document id, segment id) of the account
        holder's own chat history and never any content, so the personal-data
        export (Art. 15/20 GDPR) can read it without a jurisdiction. Callers
        pass message ids they already resolved through the owning session.
        """
        ...


class NotificationPreference(str, Enum):
    NONE = "none"
    IN_APP = "in_app"
    EMAIL = "email"
    BOTH = "both"


class NotificationTriggerType(str, Enum):
    NEW_EDITION = "new_edition"
    NATIONAL_ADOPTION = "national_adoption"
    RIGHTS_CHANGE = "rights_change"
    NO_LONGER_AVAILABLE = "no_longer_available"


@dataclass(frozen=True)
class Account:
    id: uuid.UUID
    email: str
    password_hash: str | None
    email_verified_at: datetime | None
    created_at: datetime
    first_name: str | None
    last_name: str | None
    avatar_image: bytes | None
    avatar_content_type: str | None
    notification_preference: NotificationPreference
    locale: str | None  # None = unknown (account created before it was stored)
    role: Role = Role.USER
    publisher_id: uuid.UUID | None = None
    blocked_at: datetime | None = None
    block_reason: BlockReason | None = None


@dataclass(frozen=True)
class AccountSession:
    id: uuid.UUID
    account_id: uuid.UUID
    session_token: str
    created_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class AccountGoogleIdentity:
    account_id: uuid.UUID
    google_subject_id: str


@dataclass(frozen=True)
class AccountToken:
    id: uuid.UUID
    account_id: uuid.UUID | None
    purpose: AccountTokenPurpose
    token: str
    created_at: datetime
    expires_at: datetime
    used_at: datetime | None
    email: str | None


@dataclass(frozen=True)
class OAuthState:
    """
    An anonymous, single-use CSRF-protection token for an OAuth `state`
    parameter. Created before any account or email is known -- unlike
    AccountToken, which always has exactly one of account_id/email, this
    carries no identity at all. binding_hash is the SHA-256 of a random value
    the BFF keeps in the starting browser's cookie: only that browser can
    complete the callback (REQ-SEC-009). code_verifier (PKCE) and nonce stay
    on the server until the code exchange.
    """
    id: uuid.UUID
    state: str
    binding_hash: str
    code_verifier: str
    nonce: str
    created_at: datetime
    expires_at: datetime
    used_at: datetime | None


@dataclass(frozen=True)
class Publisher:
    """A contract partner whose content usage a publisher account may later see."""
    id: uuid.UUID
    name: str
    created_at: datetime


@dataclass(frozen=True)
class AccountInvitation:
    id: uuid.UUID
    email: str
    role: Role
    publisher_id: uuid.UUID | None
    locale: str
    token: str
    invited_by: uuid.UUID | None
    created_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class AdminAuditEntry:
    id: uuid.UUID
    occurred_at: datetime
    action: AdminAction
    actor_account_id: uuid.UUID | None
    target_account_id: uuid.UUID | None
    target_invitation_id: uuid.UUID | None
    target_publisher_id: uuid.UUID | None
    details: dict


@dataclass(frozen=True)
class AdminUserRow:
    """One row of the admin table: an account or an open/expired invitation."""
    kind: str  # "account" | "invitation"
    id: uuid.UUID
    email: str
    first_name: str | None
    last_name: str | None
    sign_in_methods: tuple[str, ...]  # subset of ("email", "google"), in that order
    role: Role
    publisher_id: uuid.UUID | None
    publisher_name: str | None
    last_login_at: datetime | None
    created_at: datetime | None  # None for invitations
    status: str  # "active" | "blocked" | "invited" | "expired"
    block_reason: BlockReason | None
    expires_at: datetime | None  # invitations only


@dataclass(frozen=True)
class AdminUserPage:
    rows: list[AdminUserRow]
    total: int


@dataclass(frozen=True)
class AdminSummary:
    accounts_total: int
    accounts_active: int
    accounts_by_role: dict[Role, int]
    publishers_with_accounts: int
    open_invitations: int
    blocked: int
    most_frequent_block_reason: BlockReason | None


class AccountRepository(Protocol):
    """
    Account identity — email/password accounts. Google-only accounts have
    `password_hash=None`.

    `create_account` is deliberately NOT idempotent on a duplicate email like
    `record_delivery`/`add_designation` elsewhere in this file — two different
    registrants submitting the same email must never silently share an
    account. It raises `EmailAlreadyRegisteredError` instead.
    """

    def create_account(
        self, *, email: str, password_hash: str | None, locale: str = "de"
    ) -> Account: ...

    def get_account_by_id(self, account_id: uuid.UUID) -> Account | None: ...

    def get_account_by_email(self, email: str) -> Account | None: ...

    def lock_account(self, account_id: uuid.UUID) -> Account | None:
        """Re-reads the committed row and locks it until the transaction ends."""
        ...

    def mark_email_verified(self, account_id: uuid.UUID, verified_at: datetime) -> None: ...

    def set_password_hash(self, account_id: uuid.UUID, password_hash: str) -> None: ...

    def clear_password_hash(self, account_id: uuid.UUID) -> None: ...

    def update_email(self, account_id: uuid.UUID, new_email: str) -> None: ...

    def update_profile_names(
        self, account_id: uuid.UUID, *, first_name: str | None, last_name: str | None
    ) -> None: ...

    def update_notification_preference(
        self, account_id: uuid.UUID, *, preference: NotificationPreference
    ) -> None: ...

    def update_locale(self, account_id: uuid.UUID, *, locale: str) -> None: ...

    def set_avatar(
        self, account_id: uuid.UUID, *, avatar_image: bytes, avatar_content_type: str
    ) -> None: ...

    def clear_avatar(self, account_id: uuid.UUID) -> None: ...

    def reset_unverified_account_content(self, account_id: uuid.UUID, *, locale: str) -> None:
        """
        Deletes what the account accumulated (chats, watches, notifications
        and their bookkeeping), clears names and avatar, resets the
        notification preference and sets `locale`. Keeps the account row and
        leaves credentials to the caller (invitation accept, ADR-030).
        """
        ...

    def delete_account(self, account_id: uuid.UUID) -> None:
        """Deletes the account and everything it owns; writes a deletion_log entry."""
        ...

    def delete_unverified_accounts_created_before(
        self, cutoff: datetime, *, warned_before: datetime
    ) -> int:
        """
        Same cascade as delete_account, for abandoned registrations (never
        verified, no Google link, no account session) that were warned by
        e-mail before `warned_before`. Never deletes an unwarned account.
        """
        ...

    def reset_deletion_warnings(self, cutoff: datetime) -> int:
        """Clears the warning of accounts that are no longer abandoned."""
        ...

    def abandoned_registrations_to_warn(
        self, cutoff: datetime
    ) -> list[tuple[uuid.UUID, str, str | None]]:
        """(account id, email, locale or None if unknown) of abandoned registrations not yet warned."""
        ...

    def mark_deletion_warned(self, account_id: uuid.UUID, warned_at: datetime) -> None: ...

    def set_role(
        self, account_id: uuid.UUID, *, role: Role, publisher_id: uuid.UUID | None
    ) -> None: ...

    def block_account(
        self, account_id: uuid.UUID, *, reason: BlockReason, blocked_at: datetime
    ) -> None: ...

    def unblock_account(self, account_id: uuid.UUID) -> None: ...

    def lock_active_administrator_ids(self) -> list[uuid.UUID]:
        """Unblocked administrators, row-locked until the transaction ends."""
        ...


class PublisherRepository(Protocol):
    def create_publisher(self, *, name: str, created_at: datetime) -> Publisher: ...

    def get_publisher(self, publisher_id: uuid.UUID) -> Publisher | None: ...

    def list_publishers(self) -> list[Publisher]: ...


class InvitationRepository(Protocol):
    """
    Open and expired invitations. A row exists only until it is accepted or
    withdrawn; one row per address (case-insensitive).
    """

    def save_invitation(
        self, *, email: str, role: Role, publisher_id: uuid.UUID | None, locale: str,
        token: str, invited_by: uuid.UUID | None, created_at: datetime, expires_at: datetime,
    ) -> AccountInvitation: ...

    def get_invitation(self, invitation_id: uuid.UUID) -> AccountInvitation | None: ...

    def get_invitation_by_email(self, email: str) -> AccountInvitation | None: ...

    def get_invitation_by_token(
        self, token: str, *, lock: bool = False
    ) -> AccountInvitation | None: ...

    def renew_invitation(
        self, invitation_id: uuid.UUID, *, token: str, expires_at: datetime
    ) -> AccountInvitation | None: ...

    def delete_invitation(self, invitation_id: uuid.UUID) -> bool: ...

    def delete_expired_before(self, cutoff: datetime) -> int: ...


class AdminDirectoryRepository(Protocol):
    """The admin table: accounts and invitations in one paged list."""

    def list_users(
        self, *, query: str | None, role: Role | None, status: str | None, sort: str,
        descending: bool, page: int, page_size: int, now: datetime,
    ) -> AdminUserPage: ...

    def summarize(self, *, now: datetime, active_since: datetime) -> AdminSummary: ...


class AdminAuditRepository(Protocol):
    """Administrative actions. IDs only, never an e-mail address (ADR-030)."""

    def record(
        self, *, action: AdminAction, actor_account_id: uuid.UUID | None,
        occurred_at: datetime, target_account_id: uuid.UUID | None = None,
        target_invitation_id: uuid.UUID | None = None,
        target_publisher_id: uuid.UUID | None = None, details: dict | None = None,
    ) -> None: ...

    def list_for_target_account(self, account_id: uuid.UUID) -> list[AdminAuditEntry]: ...

    def delete_older_than(self, cutoff: datetime) -> int: ...


class DeletionLogRepository(Protocol):
    """
    Identifiers of deleted accounts and chat sessions, no personal data. Lets a
    rollback to an older backup delete them again. `record` is idempotent.
    """

    def record(self, *, kind: str, entity_id: uuid.UUID, deleted_at: datetime) -> None: ...

    def entries_since(self, since: datetime) -> list[tuple[str, uuid.UUID, datetime]]: ...

    def delete_older_than(self, cutoff: datetime) -> int: ...


class EmailAlreadyRegisteredError(Exception):
    def __init__(self, email: str):
        self.email = email
        super().__init__(f"an account already exists for {email!r}")


class AccountGoogleIdentityRepository(Protocol):
    """
    An account carries at most one Google identity: `account_id` is the
    primary key of `account_google_identity`, and `google_subject_id` is
    unique across it.

    `link_google_identity` is idempotent for a link that already exists
    exactly as requested, following the same convention as `record_delivery`
    and `add_designation`. Any other collision — a second Google subject for
    an already-linked account, or a subject already linked to a different
    account — raises `GoogleIdentityAlreadyLinkedError` rather than an
    `IntegrityError` that would leave the session unusable.
    """

    def link_google_identity(
        self, *, account_id: uuid.UUID, google_subject_id: str
    ) -> AccountGoogleIdentity: ...

    def get_account_by_google_subject(self, google_subject_id: str) -> Account | None: ...

    def has_google_identity(self, account_id: uuid.UUID) -> bool: ...

    def unlink_all_for_account(self, account_id: uuid.UUID) -> int:
        """Removes the account's Google link, if any; returns the rows deleted."""
        ...


class GoogleIdentityAlreadyLinkedError(Exception):
    def __init__(self, account_id: uuid.UUID, google_subject_id: str):
        self.account_id = account_id
        self.google_subject_id = google_subject_id
        super().__init__(
            f"cannot link Google subject {google_subject_id!r} to account "
            f"{account_id}: a conflicting link already exists"
        )


class AccountSessionRepository(Protocol):
    def create_session(
        self, *, account_id: uuid.UUID, session_token: str, created_at: datetime,
        expires_at: datetime,
    ) -> AccountSession: ...

    def get_session_by_token(self, session_token: str) -> AccountSession | None: ...

    def extend_session(self, session_id: uuid.UUID, new_expires_at: datetime) -> bool:
        """False when the session no longer exists (deleted concurrently)."""
        ...

    def revoke_session(self, session_token: str) -> None: ...

    def list_sessions_for_account(self, account_id: uuid.UUID) -> list[AccountSession]: ...

    def revoke_session_by_id(self, session_id: uuid.UUID, account_id: uuid.UUID) -> bool: ...

    def delete_sessions_expired_before(self, cutoff: datetime) -> int: ...

    def delete_sessions_for_account(
        self, account_id: uuid.UUID, *, except_session_id: uuid.UUID | None = None
    ) -> int:
        """Deletes the account's sessions, keeping `except_session_id` if given."""
        ...


class AccountTokenRepository(Protocol):
    """
    One-time tokens for password reset, email verification, and magic-link
    login, distinguished by `purpose`.

    `consume_token` MUST be a single atomic UPDATE ... WHERE used_at IS NULL
    AND expires_at > now ... RETURNING statement, not a SELECT followed by a
    separate UPDATE — two concurrent requests with the same token must not
    both succeed.

    A token names either an existing account or a bare email address that has
    no account yet: magic-link is a registration path too, and the account for
    an unknown address is created when the link is confirmed, not when it is
    requested — otherwise anyone could conjure an account for any address they
    can type without proving they can read that mailbox. `create_token`
    therefore takes exactly one of `account_id` and `email`; passing both or
    neither is a programming error and raises `ValueError`. The exceptions are
    `EMAIL_CHANGE`, which needs both: the account to change and the pending
    address, bound server-side so the confirm link cannot redirect the change;
    and `EMAIL_REVERT`, which carries the account and the address it restores.
    """

    def create_token(
        self, *, account_id: uuid.UUID | None = None, email: str | None = None,
        purpose: AccountTokenPurpose, token: str, created_at: datetime,
        expires_at: datetime,
    ) -> AccountToken: ...

    def consume_token(
        self, token: str, purpose: AccountTokenPurpose
    ) -> AccountToken | None: ...

    def find_unconsumed_token(
        self, token: str, purpose: AccountTokenPurpose
    ) -> AccountToken | None:
        """An unused, unexpired token without locking it; consume_token still decides."""
        ...

    def delete_for_account(
        self, account_id: uuid.UUID, *,
        purposes: Collection[AccountTokenPurpose] | None = None,
    ) -> int:
        """
        Deletes the tokens bound to the account, all of them or only those of
        `purposes`; returns the rows deleted.
        """
        ...

    def delete_tokens_done_before(self, cutoff: datetime) -> int:
        """Deletes tokens whose expires_at or used_at lies before cutoff."""
        ...


class OAuthStateRepository(Protocol):
    """
    consume_state MUST be a single atomic UPDATE ... WHERE used_at IS NULL
    AND expires_at > now ... RETURNING statement, not a SELECT followed by a
    separate UPDATE -- two concurrent callback requests with the same state
    must not both succeed. Mirrors AccountTokenRepository.consume_token's
    identical requirement and rationale.
    """

    def create_state(
        self, *, state: str, binding_hash: str, code_verifier: str, nonce: str,
        created_at: datetime, expires_at: datetime,
    ) -> OAuthState: ...

    def consume_state(self, state: str, binding_hash: str) -> OAuthState | None:
        """
        Marks the state used and returns it only if it is open and bound to
        binding_hash. A state presented with another binding stays open for
        the browser it belongs to.
        """
        ...

    def delete_states_before(self, cutoff: datetime) -> None: ...


@dataclass(frozen=True)
class ExchangeColumn:
    name: str
    kind: str  # "string"|"bool"|"int"|"float"|"timestamp"|"date"|"vector"


@dataclass(frozen=True)
class ImportRecord:
    dump_version: str
    exchange_schema_version: int
    embedding_model_revision: str
    imported_at: datetime


class ImportBlockedError(Exception):
    """
    Last guard of the import (ADR-026): a statement hit a foreign key nobody
    anticipated. User data no longer blocks an import -- missing identifier
    rows become tombstones and citations of purged segments are detached --
    so this signals a table that is missing from the import classes. Nothing
    is changed once the caller has rolled back (or used a savepoint): the
    methods never commit, and the transaction is left in a failed state.
    """

    def __init__(self, step: str, detail: str):
        super().__init__(f"import blocked at step {step}: {detail}")
        self.step = step
        self.detail = detail


RowBatches = Callable[[], Iterator[list[dict[str, Any]]]]


class KnowledgeExchangeRepository(Protocol):
    """
    Bulk access to the free knowledge base for the versioned dump (ADR-025).

    Deliberately no `get_`/`list_` names: those prefixes trigger the
    jurisdiction guard in test_architecture.py, and the export gate here is
    the rights classification itself (may_process AND may_export_free, not
    revoked, delivery not withdrawn, source category A/B/D and not a
    commercial catalogue), evaluated across all jurisdictions.

    Exported rows never carry personal names: `source.responsible_person` and
    `rights_classification.classified_by` are replaced by the constant role
    label `PUBLISHED_ROLE` ("normly maintainers"). The names stay in the local
    ingestion database; an import overwrites them with the label.
    """

    def exchange_columns(self, table: str) -> list[ExchangeColumn]: ...

    def iter_exportable_rows(
        self, table: str, *, batch_size: int = 5000
    ) -> Iterator[list[dict[str, Any]]]: ...

    def exportable_deliveries(self) -> list[tuple[str, str, str]]: ...

    def replace_knowledge_base(
        self, tables: Mapping[str, RowBatches], *, record: ImportRecord
    ) -> None:
        """
        Replace the knowledge base with the dump; a takedown always wins.
        Content missing from the dump is deleted, missing identifier rows
        (work, document, edge) are kept with `retired_at`, a missing delivery
        gets `withdrawn_at`. User data never blocks the import; only an
        unexpected foreign key raises ImportBlockedError. Never commits.
        """
        ...

    def has_documents(self) -> bool:
        """True when the database holds at least one document (retired or not)."""
        ...

    def export_tombstone_support(self) -> dict[str, list[dict[str, Any]]]:
        """
        All retired identifier rows (work, document, edge) plus their foreign-key
        parents among source, delivery, work, document, edge, with every column
        (also retired_at / revoked_at), per table sorted by primary key. Never
        content, never user data. Used by the backup so a rollback can restore
        the identifiers that no dump contains (ADR-026).
        """
        ...

    def restore_tombstone_support(
        self, rows: Mapping[str, list[dict[str, Any]]], *, restored_at: datetime
    ) -> None:
        """
        Insert the rows in foreign-key order, never changing an existing row.
        Inserted identifier rows without `retired_at` get `restored_at`, so they
        count as retired. Never commits.
        """
        ...

    def imported_version(self) -> ImportRecord | None: ...


@dataclass(frozen=True)
class LlmPoolTotals:
    """Tokens (input + output) a cost pool has used today and this month."""

    day_tokens: int
    month_tokens: int


class LlmUsageRepository(Protocol):
    """Counters for the LLM cost caps (issue #40). Never commits."""

    def add_tokens(
        self, *, pool: str, day: date, input_tokens: int, output_tokens: int,
    ) -> LlmPoolTotals: ...

    def pool_totals(self, *, pool: str, day: date) -> LlmPoolTotals: ...

    def record_question(self, *, key: str, day: date, limit: int) -> tuple[int, bool]: ...

    def question_count(self, *, key: str, day: date) -> int: ...

    def claim_alert(self, *, pool: str, period: str, threshold: int, now: datetime) -> bool: ...

    def delete_expired(self, *, question_before: date, usage_before: date) -> None: ...
