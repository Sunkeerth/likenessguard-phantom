"""
Tests for original-content protection: an owner registers a video/image,
someone re-posts it with AI edits, the system detects it, localises the
edits, and the owner gets the Allow/Block flow with a COPYRIGHT report pack.
"""
import re

import cv2

from app.cli import create_user
from media_fixtures import ai_edit, jpg, repost_transform, scene, write_video


def _register(client, email, name="Test User"):
    """Register a user and return auth headers."""
    r = client.post("/api/v1/auth/register", json={"email": email, "full_name": name, "password": "password123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _login(client, email):
    """Log in an existing user."""
    r = client.post("/api/v1/auth/login", data={"username": email, "password": "password123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _scan(client, headers, name, data, ctype, url, platform="instagram"):
    """Upload content for scanning and return the finished job."""
    r = client.post("/api/v1/scans/upload", headers=headers, files={"file": (name, data, ctype)},
                    data={"content_url": url, "platform": platform})
    assert r.status_code == 202, r.text
    return client.get(f"/api/v1/scans/{r.json()['id']}", headers=headers).json()


def _reviewer(client):
    """Ensure a reviewer exists and return their headers."""
    create_user("rev-cr@example.com", "Reviewer CR", "reviewer", "password123")
    return _login(client, "rev-cr@example.com")


def _case_for(client, headers, url):
    """Find the awaiting-owner content_reuse case for a post URL.

    Content-reuse cases skip review and go straight to awaiting_owner.
    """
    cases = client.get("/api/v1/cases?status=awaiting_owner", headers=headers).json()
    return next(c for c in cases if c["content_url"] == url and c["case_type"] == "content_reuse")


def test_ai_edited_image_repost_detected_and_blocked(client, monkeypatch):
    # Monkeypatch before the scan so the auto-notification is captured.
    sent = {}
    import app.services.notifier as notifier
    monkeypatch.setattr(notifier, "send_email", lambda to, subj, body: sent.update(to=to, subj=subj, body=body))

    owner = _register(client, "maya@example.com", "Maya Rao")
    original = scene(11)
    r = client.post("/api/v1/originals", headers=owner, files={"file": ("sunset.jpg", jpg(original), "image/jpeg")},
                    data={"title": "Sunset vlog thumbnail", "original_url": "https://www.instagram.com/p/MAYA1/"})
    assert r.status_code == 201, r.text
    assert r.json()["frames_indexed"] == 1

    # Someone AI-edits it, crops/resizes/recompresses, and re-posts it.
    # The owner should be notified immediately — no reviewer step needed.
    thief = _register(client, "thief@example.com")
    url = "https://www.instagram.com/p/STOLEN1/"
    job = _scan(client, thief, "repost.jpg", jpg(repost_transform(ai_edit(original))), "image/jpeg", url)
    assert job["status"] == "done", job
    assert job["cases_opened"] == 1

    # Owner was notified the moment the scan finished.
    assert sent["to"] == "maya@example.com" and "re-posted" in sent["subj"]
    assert "MODIFIED copy" in sent["body"]
    token = re.search(r"/decision/(\S+)", sent["body"]).group(1)

    rev = _reviewer(client)
    case = _case_for(client, rev, url)
    assert case["status"] == "awaiting_owner"  # skipped pending_review
    assert case["is_modified"] is True
    assert 0.03 < case["modified_ratio"] < 0.15  # the edit covers ~7.5% of the frame
    assert client.get(f"/api/v1/cases/{case['id']}/evidence", headers=rev).headers["content-type"] == "image/jpeg"

    page = client.get(f"/decision/{token}")
    assert "re-posted your content with changes" in page.text
    r = client.post(f"/decision/{token}", data={"decision": "block", "signature": "Maya Rao", "declaration": "on"})
    assert "report is ready" in r.text
    assert client.get(f"/decision/{token}/report.pdf").content[:4] == b"%PDF"

    pack = client.get(f"/api/v1/cases/{case['id']}/submission-pack", headers=owner).json()
    assert pack["official_form_url"] == "https://help.instagram.com/contact/552695131608132"  # copyright form
    assert "copyright owner" in pack["complaint_text"] and "Sunset vlog thumbnail" in pack["complaint_text"]


def test_ai_edited_video_repost_detected(client, tmp_path):
    owner = _register(client, "vik@example.com", "Vikram")
    orig = write_video(tmp_path / "orig.mp4", seed=21)
    r = client.post("/api/v1/originals", headers=owner,
                    files={"file": ("orig.mp4", orig.read_bytes(), "video/mp4")},
                    data={"title": "Travel reel", "original_url": "https://youtube.com/watch?v=ORIGINAL001"})
    assert r.status_code == 201, r.text
    assert r.json()["media_type"] == "video" and r.json()["frames_indexed"] >= 10

    edited = write_video(tmp_path / "edited.mp4", seed=21, edit=True, transform=True)
    other = _register(client, "uploader@example.com")
    url = "https://youtube.com/watch?v=FAKECOPY001"
    job = _scan(client, other, "edited.mp4", edited.read_bytes(), "video/mp4", url, platform="youtube")
    assert job["cases_opened"] == 1, job

    rev = _reviewer(client)
    case = _case_for(client, rev, url)
    assert case["status"] == "awaiting_owner"
    assert case["is_modified"] is True and case["matched_frames"] >= 3


def test_plain_and_mirrored_reupload_flagged_as_unmodified(client):
    owner = _register(client, "lee@example.com")
    original = scene(31)
    client.post("/api/v1/originals", headers=owner, files={"file": ("a.jpg", jpg(original), "image/jpeg")},
                data={"title": "Art"})
    other = _register(client, "copier@example.com")
    rev = _reviewer(client)

    for name, img in (("plain", repost_transform(original)), ("mirror", cv2.flip(repost_transform(original), 1))):
        url = f"https://www.instagram.com/p/{name}/"
        assert _scan(client, other, f"{name}.jpg", jpg(img), "image/jpeg", url)["cases_opened"] == 1
        case = _case_for(client, rev, url)
        assert case["status"] == "awaiting_owner"
        assert case["is_modified"] is False, (name, case["modified_ratio"])


def test_unrelated_content_and_claim_conflicts(client):
    owner = _register(client, "zara@example.com")
    original = scene(41)
    client.post("/api/v1/originals", headers=owner, files={"file": ("z.jpg", jpg(original), "image/jpeg")},
                data={"title": "Zara original", "original_url": "https://www.instagram.com/p/ZARA/"})
    other = _register(client, "random@example.com")

    # Different content → no content-reuse case
    job = _scan(client, other, "x.jpg", jpg(scene(42)), "image/jpeg", "https://www.instagram.com/p/unrelated/")
    assert job["cases_opened"] == 0

    # Someone else trying to register Zara's content as theirs → refused
    r = client.post("/api/v1/originals", headers=other, files={"file": ("z.jpg", jpg(original), "image/jpeg")},
                    data={"title": "Mine now"})
    assert r.status_code == 409

    # The owner's own post is never flagged
    job = _scan(client, owner, "z.jpg", jpg(original), "image/jpeg", "https://www.instagram.com/p/ZARA/")
    assert job["cases_opened"] == 0

    # A caption/logo shared with an unrelated video must not cause a match
    logo_only = scene(43)
    logo_only[20:120, 20:300] = original[20:120, 20:300]
    job = _scan(client, other, "logo.jpg", jpg(logo_only), "image/jpeg", "https://www.instagram.com/p/logo/")
    assert job["cases_opened"] == 0
