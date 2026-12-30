"""
End-to-end tests of the full LikenessGuard flow:

enroll → scan finds the face → reviewer confirms → owner gets link →
owner blocks via form → evidence PDF + submission pack → platform status.
Plus the consent API used by AI generator apps.
"""
import re

import cv2
import numpy as np

from app.cli import create_user


def _img(seed: int) -> bytes:
    """Deterministic random JPEG — the mock engine treats each distinct image as a distinct 'person'."""
    arr = np.random.default_rng(seed).integers(0, 255, (240, 240, 3), dtype=np.uint8)
    return cv2.imencode(".jpg", arr)[1].tobytes()


def _token(client, email, password="password123"):
    """Log in and return auth headers."""
    r = client.post("/api/v1/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _register(client, email, name):
    """Register an owner and return auth headers."""
    r = client.post("/api/v1/auth/register", json={"email": email, "full_name": name, "password": "password123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_full_detection_and_block_flow(client, monkeypatch):
    owner = _register(client, "priya@example.com", "Priya Sharma")
    face = _img(1)

    # 1. Enroll
    r = client.post("/api/v1/enroll", headers=owner, files=[("photos", ("me.jpg", face, "image/jpeg"))])
    assert r.status_code == 200 and r.json()["accepted"] == 1

    # 2. Scan content containing the same face (someone else submits it)
    other = _register(client, "watcher@example.com", "Watcher")
    r = client.post("/api/v1/scans/upload", headers=other,
                    files={"file": ("reel.jpg", face, "image/jpeg")},
                    data={"content_url": "https://www.instagram.com/reel/ABC123/", "platform": "instagram"})
    assert r.status_code == 202, r.text
    job = client.get(f"/api/v1/scans/{r.json()['id']}", headers=other).json()
    assert job["status"] == "done" and job["cases_opened"] == 1

    # Owner must NOT see unreviewed detections
    assert client.get("/api/v1/cases", headers=owner).json() == []

    # 3. Reviewer confirms
    create_user("rev@example.com", "Reviewer", "reviewer", "password123")
    rev = _token(client, "rev@example.com")
    pending = [c for c in client.get("/api/v1/cases?status=pending_review", headers=rev).json()
               if c["content_url"] == "https://www.instagram.com/reel/ABC123/"]
    assert len(pending) == 1 and pending[0]["case_type"] == "likeness"
    case_id = pending[0]["id"]

    sent = {}
    import app.services.notifier as notifier
    monkeypatch.setattr(notifier, "send_email", lambda to, subj, body: sent.update(to=to, body=body))
    r = client.post(f"/api/v1/cases/{case_id}/review", headers=rev, json={"confirm": True, "note": "clear match"})
    assert r.json()["status"] == "awaiting_owner"
    assert sent["to"] == "priya@example.com"
    link = re.search(r"http\S+/decision/(\S+)", sent["body"]).group(1)

    # 4. Owner opens form; blocking without signature fails
    page = client.get(f"/decision/{link}")
    assert page.status_code == 200 and "Allow" in page.text
    bad = client.post(f"/decision/{link}", data={"decision": "block"})
    assert bad.status_code == 422

    # 5. Owner blocks with signature
    r = client.post(f"/decision/{link}", data={"decision": "block", "signature": "Priya Sharma",
                                                "declaration": "on"})
    assert r.status_code == 200 and "report is ready" in r.text
    assert client.get(f"/decision/{link}/report.pdf").content[:4] == b"%PDF"

    # 6. Submission pack for Instagram
    pack = client.get(f"/api/v1/cases/{case_id}/submission-pack", headers=owner).json()
    assert pack["official_form_url"].startswith("https://help.instagram.com")
    assert "Priya Sharma" in pack["complaint_text"]

    # 7. Track platform outcome
    r = client.post(f"/api/v1/cases/{case_id}/platform-status", headers=owner,
                    json={"status": "submitted", "reference": "IG-778899"})
    assert r.json()["status"] == "submitted"
    r = client.post(f"/api/v1/cases/{case_id}/platform-status", headers=owner, json={"status": "removed"})
    assert r.json()["status"] == "removed"

    # Other users cannot see the case
    assert client.get(f"/api/v1/cases/{case_id}", headers=other).status_code == 404


def test_unknown_face_opens_no_case(client):
    h = _register(client, "x@example.com", "Xavier")
    r = client.post("/api/v1/scans/upload", headers=h, files={"file": ("a.jpg", _img(999), "image/jpeg")})
    assert client.get(f"/api/v1/scans/{r.json()['id']}", headers=h).json()["cases_opened"] == 0


def test_consent_api_for_ai_apps(client):
    owner = _register(client, "rahul@example.com", "Rahul")
    face = _img(42)
    client.post("/api/v1/enroll", headers=owner, files=[("photos", ("me.jpg", face, "image/jpeg"))])

    create_user("admin@example.com", "Admin", "admin", "password123")
    admin = _token(client, "admin@example.com")
    key = client.post("/api/v1/admin/api-clients", headers=admin, json={"name": "FaceSwapApp"}).json()["api_key"]
    app_h = {"X-API-Key": key}

    # Unregistered face → not_registered
    r = client.post("/api/v1/consent/check", headers=app_h, files={"image": ("u.jpg", _img(7), "image/jpeg")},
                    data={"requester_name": "user1", "purpose": "meme"})
    assert r.json()["decision"] == "not_registered"

    # Registered face → pending, owner asked
    r = client.post("/api/v1/consent/check", headers=app_h, files={"image": ("r.jpg", face, "image/jpeg")},
                    data={"requester_name": "user1", "purpose": "birthday video"}).json()
    assert r["decision"] == "pending"
    req_id = r["consent_request_id"]

    reqs = client.get("/api/v1/consent/requests", headers=owner).json()
    assert reqs[0]["id"] == req_id
    client.post(f"/api/v1/consent/requests/{req_id}/decision", headers=owner, json={"approve": False})
    assert client.get(f"/api/v1/consent/status/{req_id}", headers=app_h).json()["decision"] == "denied"

    # Bad key rejected
    assert client.get(f"/api/v1/consent/status/{req_id}", headers={"X-API-Key": "nope"}).status_code == 401


def test_home_page(client):
    """The control panel at / loads and shows status, counts and next steps."""
    r = client.get("/")
    assert r.status_code == 200
    assert "Server running" in r.text and "Next steps" in r.text and "Check a file" in r.text
