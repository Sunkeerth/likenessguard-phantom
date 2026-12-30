"""
Evidence pack (PDF) generator.

The PDF is what the owner attaches to platform complaints and, if needed,
legal notices. It contains: case facts, detection scores, the annotated
evidence frame with its SHA-256 hash, the owner's signed declaration, the
complaint text and the audit timeline.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from ..config import settings
from ..models import AuditLog, Case, CaseType, User
from .media import storage_path
from .platforms import ESCALATION_NOTE, complaint_text, get_playbook


def _esc(text: str) -> str:
    """Escape text for ReportLab's mini-HTML markup."""
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_evidence_pdf(db: Session, case: Case, owner: User) -> Path:
    """Render the evidence PDF for a blocked case and return its path."""
    path = storage_path("reports", f"{case.id}.pdf")
    styles = getSampleStyleSheet()
    body, h2 = styles["BodyText"], styles["Heading2"]
    reuse = case.case_type == CaseType.CONTENT_REUSE
    title = "Content Re-use / AI-Edit Evidence Report" if reuse else "Likeness Misuse Evidence Report"
    story = [
        Paragraph(f"{settings.app_name} — {title}", styles["Title"]),
        Paragraph(f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}", body),
        Spacer(1, 0.4 * cm),
        Paragraph("1. Case details", h2),
    ]
    rows = [
        ["Case ID", case.id],
        ["Case type", "Re-post of original content" if reuse else "Use of likeness (face)"],
        ["Affected person", owner.full_name],
        ["Contact email", owner.email],
        ["Identity verified", "Yes" if owner.identity_verified else "Pending"],
        ["Platform", case.platform],
        ["Content URL", case.content_url or "—"],
        ["Detected at", f"{case.created_at:%Y-%m-%d %H:%M UTC}"],
    ]
    if reuse and case.original is not None:
        o = case.original
        rows += [
            ["Original work", o.title],
            ["Original post", o.original_url or "—"],
            ["Original registered", f"{o.created_at:%Y-%m-%d %H:%M UTC}"],
            ["Original file SHA-256", o.file_sha256],
            ["Fingerprint similarity", f"{case.similarity:.1%}"],
            ["Frames matched", str(case.matched_frames)],
            ["Frame area changed", f"{(case.modified_ratio or 0):.1%} — "
                                   + ("MODIFIED copy" if case.is_modified else "unmodified re-upload")],
        ]
    else:
        rows += [
            ["Face similarity", f"{case.similarity:.1%} (threshold {settings.face_match_threshold:.0%})"],
            ["Frames matched", str(case.matched_frames)],
            ["AI-generated likelihood", f"{case.deepfake_score:.1%}" if case.deepfake_score is not None
             else "Not scored (human-reviewed)"],
        ]
    rows += [
        ["Human review", f"Confirmed — {case.review_note or 'no note'}"],
        ["Evidence SHA-256", case.evidence_sha256 or "—"],
    ]
    table = Table([[Paragraph(f"<b>{_esc(k)}</b>", body), Paragraph(_esc(v), body)] for k, v in rows],
                  colWidths=[5 * cm, 11.5 * cm])
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [table, Spacer(1, 0.4 * cm)]

    if case.evidence_frame_path and Path(case.evidence_frame_path).exists():
        label = ("2. Original vs. repost (changed regions in red)" if reuse else "2. Evidence frame")
        story += [Paragraph(label, h2), Image(case.evidence_frame_path, width=16.5 * cm,
                                              height=9 * cm, kind="proportional")]

    declaration = (
        f"I, {case.owner_signature or owner.full_name}, declare that I created and own the original work "
        f"identified above, that I did not authorise the repost or its modification, and that the "
        f"information in this report is accurate to the best of my knowledge."
        if reuse else
        f"I, {case.owner_signature or owner.full_name}, declare that the person shown in the content "
        f"above is me, that I did not authorise this use of my likeness, and that the information in "
        f"this report is accurate to the best of my knowledge."
    )
    story += [
        Paragraph("3. Owner declaration", h2),
        Paragraph(_esc(declaration), body),
        Paragraph(f"Signed electronically: <b>{_esc(case.owner_signature or '')}</b> on "
                  f"{case.decided_at:%Y-%m-%d %H:%M UTC}" if case.decided_at else "", body),
        Paragraph("4. Complaint text", h2),
        Paragraph(_esc(complaint_text(case, owner)), body),
        Paragraph("5. How to submit", h2),
    ]
    pb = get_playbook(case.platform, case.case_type)
    if pb.form_url:
        story.append(Paragraph(f"Official form: {_esc(pb.form_url)}", body))
    story += [Paragraph(f"{i}. {_esc(s)}", body) for i, s in enumerate(pb.steps, 1)]
    story += [Paragraph(_esc(ESCALATION_NOTE), body), Paragraph("6. Audit timeline", h2)]

    logs = db.query(AuditLog).filter_by(entity="case", entity_id=case.id).order_by(AuditLog.id).all()
    story += [Paragraph(f"{l.created_at:%Y-%m-%d %H:%M} — {_esc(l.action)} by {_esc(l.actor)}", body) for l in logs]

    SimpleDocTemplate(str(path), pagesize=A4, title=f"Evidence {case.id}",
                      leftMargin=2 * cm, rightMargin=2 * cm).build(story)
    return path
