"""Read application emails from a company mailbox (brief: job portals → "reading application
emails"). IMAP via the Python standard library; config lives encrypted in integrations
(kind=app_mailbox): {"host", "port", "username", "password", "folder"}.

Microsoft Graph mail polling can be added as another reader with the same `fetch_unseen` shape.
"""

from __future__ import annotations

import email
import imaplib
from collections.abc import Iterator
from email.header import decode_header, make_header
from email.utils import parseaddr, parsedate_to_datetime

from django.utils import timezone

from apps.jobs.services.intake import InboundEmail

MAX_MESSAGES_PER_POLL = 50


def _text(value: str | None) -> str:
    return str(make_header(decode_header(value))) if value else ""


def parse_message(raw: bytes) -> InboundEmail:
    msg = email.message_from_bytes(raw)
    name, address = parseaddr(msg.get("From", ""))
    try:
        received = parsedate_to_datetime(msg.get("Date"))
    except (TypeError, ValueError):
        received = timezone.now()
    if received.tzinfo is None:
        received = timezone.make_aware(received)
    attachments = []
    for part in msg.walk():
        filename = part.get_filename()
        if filename and part.get_content_disposition() in ("attachment", "inline"):
            attachments.append((_text(filename), part.get_payload(decode=True) or b""))
    return InboundEmail(
        message_id=(msg.get("Message-ID") or "").strip() or f"no-id-{hash(raw)}",
        from_address=address,
        from_name=_text(name),
        subject=_text(msg.get("Subject")),
        received_at=received,
        attachments=attachments,
    )


class ImapMailbox:
    def __init__(self, config: dict):
        self.config = config or {}

    def fetch_unseen(self) -> Iterator[tuple[InboundEmail, callable]]:
        """Yields (email, mark_seen). Mark seen only after the email has been stored."""
        cfg = self.config
        conn = imaplib.IMAP4_SSL(cfg["host"], int(cfg.get("port", 993)), timeout=30)
        try:
            conn.login(cfg["username"], cfg["password"])
            conn.select(cfg.get("folder", "INBOX"))
            _, data = conn.search(None, "UNSEEN")
            for num in (data[0] or b"").split()[:MAX_MESSAGES_PER_POLL]:
                _, parts = conn.fetch(num, "(BODY.PEEK[])")
                raw = parts[0][1] if parts and isinstance(parts[0], tuple) else b""
                yield parse_message(raw), (lambda n=num: conn.store(n, "+FLAGS", "\\Seen"))
        finally:
            try:
                conn.logout()
            except Exception:
                pass
