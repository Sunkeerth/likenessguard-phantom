"""
Owner notifications: email (SMTP) and push (via a webhook relay such as an
FCM/APNs microservice). If neither is configured, messages are logged — handy
in development, where you copy the decision link from the console.
"""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

import httpx

from ..config import settings
from ..models import Case, ConsentRequest, User
from ..security import create_decision_token

log = logging.getLogger(__name__)


def decision_link(case: Case) -> str:
    """Build the signed one-case Allow/Block link sent to the owner."""
    return f"{settings.public_base_url}/decision/{create_decision_token(case.id, case.owner_id)}"


def send_email(to: str, subject: str, body: str) -> None:
    """Send a plain-text email, or log it when SMTP isn't configured."""
    if not settings.smtp_host:
        log.warning("EMAIL (SMTP not configured) to=%s subject=%s\n%s", to, subject, body)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.mail_from, to, subject
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as s:
        s.starttls()
        if settings.smtp_user:
            s.login(settings.smtp_user, settings.smtp_password or "")
        s.send_message(msg)


def send_push(user: User, title: str, body: str, data: dict) -> None:
    """Forward a push notification to the relay webhook (no-op if not configured)."""
    if not (settings.push_webhook_url and user.push_token):
        return
    try:
        httpx.post(settings.push_webhook_url, json={"token": user.push_token, "title": title,
                                                    "body": body, "data": data}, timeout=10)
    except httpx.HTTPError:
        log.exception("push failed for user %s", user.id)


def notify_owner_of_case(owner: User, case: Case) -> str:
    """Tell the owner their likeness was found and ask them to Allow or Block.

    Returns the decision link (also useful for tests and the reviewer UI).
    """
    from ..models import CaseType

    link = decision_link(case)
    where = case.content_url or "content submitted for scanning"
    if case.case_type == CaseType.CONTENT_REUSE:
        title = case.original.title if case.original else "your original"
        what = (f"a MODIFIED copy of your original \"{title}\" — about {case.modified_ratio:.0%} of the frame "
                f"was changed (possible AI edits)" if case.is_modified
                else f"a re-upload of your original \"{title}\"")
        detail = f"We found {what} on {case.platform}:\n{where}\n\nMatch confidence: {case.similarity:.0%}\n"
        subject, push_title = "Action needed: your content was re-posted", "Your video was re-posted"
    else:
        detail = (f"We found content on {case.platform} that appears to use your face:\n{where}\n\n"
                  f"Face match confidence: {case.similarity:.0%}\n"
                  + (f"AI-generated likelihood: {case.deepfake_score:.0%}\n" if case.deepfake_score is not None else ""))
        subject, push_title = "Action needed: your likeness was found online", "Your face was found online"
    body = (
        f"Hi {owner.full_name},\n\n{detail}"
        f"\nDid you give permission for this?\nReview and choose ALLOW or BLOCK here (valid "
        f"{settings.decision_link_hours}h):\n{link}\n\n— {settings.app_name}"
    )
    send_email(owner.email, subject, body)
    send_push(owner, push_title, "Tap to Allow or Block", {"case_id": case.id})
    return link


def notify_owner_decision_confirmed(owner: User, case: Case) -> None:
    """Send the owner a confirmation email after they make an Allow or Block decision."""
    decision = (case.owner_decision or "").upper()
    where = case.content_url or "content submitted for scanning"

    if case.owner_decision == "allow":
        subject = "✅ Confirmed: you allowed this content usage"
        summary = (
            f"You chose to ALLOW the content found on {case.platform}:\n{where}\n\n"
            f"The platform has been notified that you grant permission for this usage."
        )
    else:
        subject = "🚫 Confirmed: you blocked this content — takedown notice ready"
        summary = (
            f"You chose to BLOCK the content found on {case.platform}:\n{where}\n\n"
            f"A DMCA takedown notice has been generated. Download it from the dashboard "
            f"and submit it to {case.platform} to have the content removed."
        )

    body = (
        f"Hi {owner.full_name},\n\n"
        f"This is a confirmation of your decision for Case {case.id[:8].upper()}.\n\n"
        f"Decision: {decision}\n"
        f"Match confidence: {case.similarity:.0%}\n\n"
        f"{summary}\n\n"
        f"{'Your note: ' + case.owner_note + chr(10) if case.owner_note else ''}"
        f"\nView case: {settings.public_base_url.replace(':8000', ':5173')}/cases/{case.id}\n\n"
        f"— {settings.app_name}"
    )
    send_email(owner.email, subject, body)


def notify_owner_of_consent_request(owner: User, req: ConsentRequest, client_name: str) -> None:
    """Ask the owner to approve/deny an AI app that wants to generate content of them."""
    body = (
        f"Hi {owner.full_name},\n\n{client_name} (user: {req.requester_name}) wants to create AI "
        f"content using your likeness.\nPurpose: {req.purpose}\n\n"
        f"Open the {settings.app_name} app to approve or deny (request id {req.id})."
    )
    send_email(owner.email, "Permission request: AI content of you", body)
    send_push(owner, "Permission request", f"{client_name} wants to use your likeness", {"consent_id": req.id})
