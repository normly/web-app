# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator, BaseModel, BeforeValidator, EmailStr, Field, model_validator,
)
from pydantic_core import PydanticCustomError

from normly_core.graph.domain import canonical_email
from normly_core.input_validation import OpaqueToken, single_line_text

from normly_accounts.password_policy import MATCHES_EMAIL, password_problem

Locale = Literal["de", "en"]

# An address as typed, in the one spelling accounts are stored and compared in
# (trimmed, lower-cased): `A@x.org` and `a@x.org` are one account.
CanonicalEmail = Annotated[
    EmailStr,
    BeforeValidator(lambda value: value.strip() if isinstance(value, str) else value),
    AfterValidator(canonical_email),
]


def _keeps_password_policy(password: str) -> str:
    problem = password_problem(password)
    if problem is not None:
        # The error type is the code the caller receives (errors.py); the
        # password itself is never part of the error.
        raise PydanticCustomError(problem, "the password does not meet the password policy")
    return password


# A password someone chooses: registration, reset and change all take this
# type, so one rule covers every way a password is set (REQ-SEC-007). Sign-in
# and the other password checks keep a plain str, so an account from before
# the rule still signs in.
NewPassword = Annotated[str, AfterValidator(_keeps_password_policy)]


class RegisterRequest(BaseModel):
    email: CanonicalEmail
    password: NewPassword
    locale: Locale = "de"

    @model_validator(mode="after")
    def _password_is_not_the_address(self) -> RegisterRequest:
        if password_problem(self.password, email=self.email) == MATCHES_EMAIL:
            raise PydanticCustomError(MATCHES_EMAIL, "the password is the email address")
        return self


class RegisterResponse(BaseModel):
    # The same for a new and an existing address (REQ-SEC-006): the session
    # comes with the verification link, not with the registration.
    status: Literal["check_your_email"] = "check_your_email"


class LoginRequest(BaseModel):
    email: CanonicalEmail
    password: str


class LogoutRequest(BaseModel):
    session_token: OpaqueToken


# A name is shown in every session lookup, the admin lists and the export, so
# it is bounded and single-line (REQ-SEC-010).
PersonName = single_line_text(100)


class UpdateProfileRequest(BaseModel):
    first_name: PersonName | None = None
    last_name: PersonName | None = None
    notification_preference: str | None = None
    locale: Locale | None = None


class AccountResponse(BaseModel):
    id: uuid.UUID
    email: str
    email_verified: bool
    first_name: str | None
    last_name: str | None
    has_avatar: bool
    has_password: bool
    notification_preference: str
    locale: str


class SessionResponse(BaseModel):
    session_token: str
    account: AccountResponse


# The BFF's per-browser binding value (REQ-SEC-009): random, at least 32
# characters; the bound only keeps oversized input out.
OAuthBinding = Annotated[str, Field(min_length=32, max_length=256)]


class GoogleLoginRequest(BaseModel):
    binding: OAuthBinding


class GoogleLoginResponse(BaseModel):
    authorization_url: str


class GoogleCallbackRequest(BaseModel):
    # Google sends EITHER `code` or `error` -- "Cancel" on the consent screen
    # yields `error=access_denied` and no code -- so neither is required.
    state: OpaqueToken
    binding: OAuthBinding
    code: str | None = Field(default=None, max_length=2048)
    error: str | None = Field(default=None, max_length=256)
    locale: Literal["de", "en"] = "de"


class PasswordResetRequestRequest(BaseModel):
    email: CanonicalEmail
    locale: Locale = "de"


class VerifyEmailRequest(BaseModel):
    token: OpaqueToken
    # Required when the account has a password: the link alone cannot tell
    # the registrant from the owner of a mailbox someone else registered.
    password: str | None = None


class VerifyEmailResendRequest(BaseModel):
    email: CanonicalEmail
    locale: Locale = "de"


class PasswordResetConfirmRequest(BaseModel):
    token: OpaqueToken
    new_password: NewPassword


class EmailChangeRequest(BaseModel):
    new_email: CanonicalEmail
    # Required when the account has a password (REQ-SEC-005).
    current_password: str | None = None
    locale: Locale = "de"


class EmailConfirmRequest(BaseModel):
    token: OpaqueToken
    # The address the link names, if any; it must match the one stored with
    # the token. Compared only, never stored.
    email: str | None = Field(default=None, max_length=320)


class EmailRevertRequest(BaseModel):
    token: OpaqueToken


class MagicLinkRequestRequest(BaseModel):
    email: CanonicalEmail
    locale: Locale = "de"


class MagicLinkConfirmRequest(BaseModel):
    token: OpaqueToken
    locale: Locale = "de"


class SessionValidationResponse(BaseModel):
    account_id: uuid.UUID
    email: str
    first_name: str | None
    last_name: str | None
    has_avatar: bool
    has_password: bool
    # This endpoint is the frontend's only source of account state on initial
    # page load -- login returns no account data -- so every field the
    # profile overlay renders has to be here, not only on AccountResponse.
    notification_preference: str
    # Read by the frontend to show the administrator menu; the server checks
    # the role again on every admin request.
    role: str
    publisher_id: uuid.UUID | None


class SetPasswordRequest(BaseModel):
    current_password: str | None
    new_password: NewPassword


class SessionSummaryResponse(BaseModel):
    id: uuid.UUID
    created_at: datetime
    expires_at: datetime
    is_current: bool


class ErrorResponse(BaseModel):
    detail: str


class DeleteAccountRequest(BaseModel):
    password: str | None


class ExportAccountFields(BaseModel):
    email: str
    created_at: datetime
    email_verified: bool
    google_linked: bool
    first_name: str | None
    last_name: str | None
    avatar_data_url: str | None
    notification_preference: str
    role: str
    publisher_name: str | None


class ExportDocumentRef(BaseModel):
    id: uuid.UUID
    origin_issuer: str
    origin_number: str
    edition: str
    part: str | None


class ExportCitation(BaseModel):
    document: ExportDocumentRef
    # None once the cited segment is gone (takedown); the document reference
    # stays readable because the tombstone keeps its identifiers.
    segment_id: uuid.UUID | None
    paragraph_index: int | None


class ExportChatMessage(BaseModel):
    role: str
    content: str
    answer_type: str | None
    created_at: datetime
    citations: list[ExportCitation]


class ExportChatSession(BaseModel):
    id: uuid.UUID
    jurisdiction: str
    language: str
    title: str | None
    created_at: datetime
    messages: list[ExportChatMessage]


class ExportWatchlistEntry(BaseModel):
    work_id: uuid.UUID
    created_at: datetime
    documents: list[ExportDocumentRef]


class ExportNotification(BaseModel):
    id: uuid.UUID
    work_id: uuid.UUID
    trigger_type: str
    trigger_document_id: uuid.UUID | None
    trigger_jurisdiction: str | None
    created_at: datetime
    read_at: datetime | None
    emailed_at: datetime | None


class ExportAdminAction(BaseModel):
    action: str
    occurred_at: datetime
    # Values before/after; the acting administrator is deliberately left out.
    details: dict


class ExportResponse(BaseModel):
    account: ExportAccountFields
    chat_sessions: list[ExportChatSession]
    watchlist: list[ExportWatchlistEntry]
    notifications: list[ExportNotification]
    admin_actions: list[ExportAdminAction]


class AddWatchlistEntryRequest(BaseModel):
    work_id: uuid.UUID


class WatchlistEntryResponse(BaseModel):
    work_id: uuid.UUID
    created_at: datetime


class NotificationResponse(BaseModel):
    id: uuid.UUID
    work_id: uuid.UUID
    trigger_type: str
    trigger_document_id: uuid.UUID | None
    trigger_jurisdiction: str | None
    created_at: datetime
    read_at: datetime | None


class AcceptInvitationRequest(BaseModel):
    token: OpaqueToken
