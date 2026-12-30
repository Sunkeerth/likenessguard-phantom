"""
Platform reporting playbooks.

Neither YouTube nor Instagram offers a public API to file privacy,
impersonation or copyright complaints, and they expect the affected person
(or their authorised representative) to file. So LikenessGuard prepares a
complete "submission pack" — official form link, steps, pre-written complaint
text and an evidence PDF — and the owner submits it in one sitting.

Which route depends on the case type:
  likeness       → PRIVACY / synthetic-likeness complaint (it's your face)
  content_reuse  → COPYRIGHT complaint (it's your video/photo, re-posted or AI-edited)

When you join a platform partner programme (e.g. YouTube Priority Flagger),
add an automated submitter here behind the same interface.

Official links last checked 2026-10. Re-verify periodically; platforms move forms.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..models import Case, CaseType, User


@dataclass(frozen=True)
class Playbook:
    """How to report on one platform for one kind of case."""

    form_url: str
    steps: tuple[str, ...]
    notes: tuple[str, ...]


_GENERIC = Playbook(form_url="", steps=("Use the platform's privacy or copyright report flow and attach the "
                                         "evidence PDF.",), notes=())

_COPYRIGHT_NOTE = ("A copyright complaint is a legal request. Only file it for content you created or own; "
                   "false claims can lead to penalties, and the uploader may see your name and email.")

PLAYBOOKS: dict[tuple[str, str], Playbook] = {
    ("youtube", CaseType.LIKENESS): Playbook(
        form_url="https://support.google.com/youtube/contact/YT_privacy_AI_complaint",
        steps=(
            "Open the official form link (YouTube Privacy Complaint for AI-generated/altered content).",
            "Enter your full legal name and email exactly as in the evidence pack.",
            "Paste the video URL.",
            "Paste the complaint text below into the description field.",
            "Describe where you appear in the video (timestamp is in the evidence PDF).",
            "Sign with your full name exactly as entered at the top of the form, then submit.",
            "Copy the confirmation/reference ID back into LikenessGuard.",
        ),
        notes=(
            "YouTube requires the person shown to file (no third-party complaints).",
            "YouTube usually gives the uploader ~48h to remove/edit before it reviews.",
            "Content must be a realistic altered/synthetic version of you to qualify.",
        ),
    ),
    ("youtube", CaseType.CONTENT_REUSE): Playbook(
        form_url="https://support.google.com/youtube/answer/2807622",
        steps=(
            "Open the link and choose to submit a copyright removal request (sign in to YouTube).",
            "Select that the content is yours and identify your original work: give its title and the "
            "link to your original post (both are in the evidence PDF).",
            "Paste the infringing video URL; add the timestamps where your content appears.",
            "Paste the complaint text below into the additional information field.",
            "Accept the legal statements and sign with your full legal name, then submit.",
            "Copy the confirmation/reference ID back into LikenessGuard.",
        ),
        notes=(_COPYRIGHT_NOTE,
               "If the repost also shows your face altered by AI, you can additionally file a privacy complaint."),
    ),
    ("instagram", CaseType.LIKENESS): Playbook(
        form_url="https://help.instagram.com/contact/636276399721841",
        steps=(
            "If the account itself pretends to be you: use the official impersonation form link.",
            "If a specific post/reel uses your face: open it in the app → ••• → Report → choose the "
            "option for false information / AI-manipulated media or a privacy violation, then follow prompts.",
            "Paste the complaint text below where a description is requested.",
            "Have a government ID ready — Instagram may ask you to verify identity by email.",
            "Copy any confirmation/reference ID back into LikenessGuard.",
        ),
        notes=("Report one account at a time on the impersonation form.",
               "Keep the evidence PDF; you may need it for escalation."),
    ),
    ("instagram", CaseType.CONTENT_REUSE): Playbook(
        form_url="https://help.instagram.com/contact/552695131608132",
        steps=(
            "Open the official Copyright Report Form link.",
            "Choose that you are the rights owner and that content you created was copied.",
            "Give the link to your original post (in the evidence PDF) and the link to the infringing post.",
            "Paste the complaint text below into the description field.",
            "Sign with your full legal name and submit.",
            "Copy the confirmation/reference ID back into LikenessGuard.",
        ),
        notes=(_COPYRIGHT_NOTE,),
    ),
}

ESCALATION_NOTE = (
    "If the platform does not act, you can write to its Grievance Officer (in India, "
    "significant social media platforms must publish one under the IT Rules) and attach this "
    "evidence pack. Consider legal advice for serious cases."
)


def get_playbook(platform: str, case_type: str = CaseType.LIKENESS) -> Playbook:
    """Return the playbook for this platform + case type, falling back to generic steps."""
    return PLAYBOOKS.get((platform, case_type), _GENERIC)


def complaint_text(case: Case, owner: User) -> str:
    """Pre-written complaint the owner pastes into the platform form."""
    ref = f"Evidence reference: case {case.id}, evidence SHA-256 {(case.evidence_sha256 or '')[:16]}…."
    if case.case_type == CaseType.CONTENT_REUSE and case.original is not None:
        o = case.original
        edit = (f"The repost was altered: about {case.modified_ratio:.0%} of the frame was changed compared "
                f"with my original (for example added or replaced elements), which misrepresents my work."
                if case.is_modified else "The repost is a copy of my original work.")
        return (
            f"My name is {owner.full_name}. I am the creator and copyright owner of \"{o.title}\""
            f"{f' originally published at {o.original_url}' if o.original_url else ''}. I registered this work "
            f"on {o.created_at:%Y-%m-%d} (file SHA-256 {o.file_sha256[:16]}…). The content at "
            f"{case.content_url or '[URL]'} reproduces my work without permission: {case.matched_frames} sampled "
            f"frame(s) were verified as copies of my original by perceptual fingerprinting and keypoint "
            f"matching. {edit} I did not "
            f"authorise this use. {ref} I request its removal. I have a good-faith belief that this use is not "
            f"authorised by me, my agent, or the law, and the information in this notice is accurate."
        )

    synthetic = (
        f" An automated analysis rated the face in this content {case.deepfake_score:.0%} likely to be "
        f"AI-generated or manipulated." if case.deepfake_score is not None else ""
    )
    return (
        f"My name is {owner.full_name}. The content at {case.content_url or '[URL]'} uses my face/likeness "
        f"without my permission. I did not consent to its creation or publication. Face-matching against my "
        f"verified reference photos found a {case.similarity:.0%} similarity match across "
        f"{case.matched_frames} frame(s).{synthetic} {ref} I request that this content be removed under your "
        f"privacy and altered/synthetic content policies."
    )
