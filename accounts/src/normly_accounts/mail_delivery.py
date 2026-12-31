# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""
Account mails go out after the response, not inside the request.

Several endpoints mail only when an account exists (password reset,
verification resend) or only when it is not blocked. Sending inside the
request made those answers slower by an SMTP round trip, which told an
attacker whether an account exists despite the identical body (REQ-SEC-006).
"""

from __future__ import annotations

import logging

from fastapi import BackgroundTasks

from normly_core.notifications.email import EmailSender
from normly_core.notifications.mail import RenderedEmail

logger = logging.getLogger(__name__)


def _deliver(email_sender: EmailSender, to: str, mail: RenderedEmail, what: str) -> None:
    try:
        email_sender.send(to=to, subject=mail.subject, body=mail.text, html=mail.html)
    except Exception:
        # Delivery is best effort and decoupled from the request, which has
        # already been answered (no retry mechanism yet, an accepted open
        # point). Log for on-call observability, but never the token.
        logger.exception("%s email delivery failed for %s", what, to)


def send_after_response(
    background_tasks: BackgroundTasks, email_sender: EmailSender, *, to: str,
    mail: RenderedEmail, what: str,
) -> None:
    """Queues the mail; it is sent once the response is out."""
    background_tasks.add_task(_deliver, email_sender, to, mail, what)
