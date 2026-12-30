"""
Protection + publish-gate tests.

Scenario the product exists for:
  1. Creator protects a photo/video before posting (watermark + signed certificate).
  2. Someone downloads it, AI-edits it, and tries to upload it.
  3. The platform calls the gate → upload is HELD, the creator is asked.
  4. Creator allows → upload may go live; creator blocks → it must not.
"""
import re

import cv2
import numpy as np

from app.cli import create_user
from app.services import watermark as wm
from app.services.signing import verify_manifest
from media_fixtures import ai_edit, jpg, repost_transform, scene, write_video


def _register(client, email, name="Test User"):
    """Register a user and return auth headers."""
    r = client.post("/api/v1/auth/register", json={"email": email, "full_name": name, "password": "password123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _platform_key(client, name):
    """Create an API client (a platform / AI app) and return its headers."""
    create_user("gate-admin@example.com", "Gate Admin", "admin", "password123")
    tok = client.post("/api/v1/auth/login", data={"username": "gate-admin@example.com", "password": "password123"})
    admin = {"Authorization": f"Bearer {tok.json()['access_token']}"}
    return {"X-API-Key": client.post("/api/v1/admin/api-clients", headers=admin, json={"name": name}).json()["api_key"]}


def _decode(img):
    """Decode raw → error-corrected candidate ids."""
    return wm.decode_payload(wm.read_bits(img))


# ---- Unit: watermark ----------------------------------------------------------
def test_watermark_survives_platform_processing_and_rejects_unmarked():
    for seed, (w, h) in [(61, (1080, 1350)), (62, (1920, 1080)), (63, (1080, 1080))]:
        original = scene(seed, w=w, h=h)
        marked = wm.embed_frame(original, 123456789)
        assert cv2.PSNR(original, marked) > 35  # invisible
        ig = cv2.imdecode(cv2.imencode(".jpg", cv2.resize(marked, (1080, round(h * 1080 / w))),
                                       [cv2.IMWRITE_JPEG_QUALITY, 75])[1], 1)
        small = cv2.imdecode(cv2.imencode(".jpg", cv2.resize(marked, (720, round(h * 720 / w))),
                                          [cv2.IMWRITE_JPEG_QUALITY, 70])[1], 1)
        assert 123456789 in _decode(ig)
        assert 123456789 in _decode(small)
    assert sum(bool(_decode(scene(s, w=1080, h=1350))) for s in range(300, 340)) <= 1  # CRC rejects noise


def test_payload_error_correction():
    bits = np.array(wm.encode_payload(42))
    bits[[3, 17]] ^= 1  # two flipped bits
    assert 42 in wm.decode_payload(bits)
    assert 42 in wm.decode_payload(1 - np.array(wm.encode_payload(42)))  # inverted read


# ---- End to end ---------------------------------------------------------------
def test_protect_verify_and_gate_allow_flow(client, monkeypatch):
    owner = _register(client, "asha@example.com", "Asha Iyer")
    photo = scene(71, w=1080, h=1350)
    r = client.post("/api/v1/protect", headers=owner, files={"file": ("beach.jpg", jpg(photo), "image/jpeg")},
                    data={"title": "Beach day", "original_url": "https://www.instagram.com/p/ASHA1/",
                          "creator_handle": "@asha"})
    assert r.status_code == 201, r.text
    prot = r.json()
    cert = prot["certificate"]
    assert cert["manifest"]["terms"]["ai_modification"] == "prohibited_without_owner_consent"
    assert verify_manifest(cert["manifest"], cert["signature"])
    tampered = {**cert["manifest"], "creator_handle": "@thief"}
    assert not verify_manifest(tampered, cert["signature"])  # certificate can't be forged
    assert "BEGIN PUBLIC KEY" in client.get("/.well-known/likenessguard-signing-key.pem").text

    protected = client.get(f"/api/v1/protect/{prot['id']}/download", headers=owner).content
    protected_img = cv2.imdecode(np.frombuffer(protected, np.uint8), 1)

    # Anyone can verify a downloaded copy
    v = client.post("/api/v1/verify", files={"file": ("x.jpg", protected, "image/jpeg")}).json()
    assert v["protected"] and v["found_by"] == "watermark" and v["signature_valid"]
    assert v["certificate"]["manifest"]["creator_handle"] == "@asha"

    # Someone downloads it, AI-edits it, and the platform resizes + recompresses it on upload
    e = cv2.resize(ai_edit(protected_img), (1080, 1350))
    edited = cv2.imencode(".jpg", e, [cv2.IMWRITE_JPEG_QUALITY, 75])[1].tobytes()
    platform = _platform_key(client, "Instagram")
    sent = {}
    import app.services.usage_flow as uf
    monkeypatch.setattr(uf, "send_email", lambda to, subj, body: sent.update(to=to, subj=subj, body=body))
    g = client.post("/api/v1/gate/check", headers=platform, files={"file": ("e.jpg", edited, "image/jpeg")},
                    data={"uploader_handle": "@remixer", "platform": "instagram",
                          "intended_use": "funny AI remix"}).json()
    assert g["decision"] == "hold", g
    assert "watermark" in g["detected_by"] and g["is_modified"] is True
    assert sent["to"] == "asha@example.com" and "@remixer" in sent["body"]

    # Same upload again while pending → still hold, owner not spammed
    sent.clear()
    g2 = client.post("/api/v1/gate/check", headers=platform, files={"file": ("e.jpg", edited, "image/jpeg")},
                     data={"uploader_handle": "@remixer", "platform": "instagram"}).json()
    assert g2["decision"] == "hold" and g2["usage_request_id"] == g["usage_request_id"] and not sent

    # Owner sees it in the app with a comparison image
    reqs = client.get("/api/v1/usage-requests", headers=owner).json()
    assert reqs[0]["status"] == "pending"
    assert client.get(f"/api/v1/usage-requests/{g['usage_request_id']}/comparison",
                      headers=owner).headers["content-type"] == "image/jpeg"

    # Owner allows via the email link → gate now says approved
    token = re.search(r"/usage/(\S+)", g and (uf.usage_link(_load_req(g["usage_request_id"])))).group(1)
    page = client.get(f"/usage/{token}")
    assert "@remixer wants to post your content" in page.text
    assert "Their upload can go live" in client.post(f"/usage/{token}", data={"decision": "allow"}).text
    assert client.get(f"/api/v1/gate/status/{g['usage_request_id']}", headers=platform).json()["decision"] == "approved"
    g3 = client.post("/api/v1/gate/check", headers=platform, files={"file": ("e.jpg", edited, "image/jpeg")},
                     data={"uploader_handle": "@remixer", "platform": "instagram"}).json()
    assert g3["decision"] == "approved"

    # A cropped AI edit destroys the watermark — the fingerprint layer still catches it
    cropped = jpg(repost_transform(ai_edit(protected_img)))
    g4 = client.post("/api/v1/gate/check", headers=platform, files={"file": ("c.jpg", cropped, "image/jpeg")},
                     data={"uploader_handle": "@cropper", "platform": "instagram"}).json()
    assert g4["decision"] == "hold" and g4["detected_by"] == "fingerprint" and g4["is_modified"] is True

    # Another platform can't read this request
    other = _platform_key(client, "OtherApp")
    assert client.get(f"/api/v1/gate/status/{g['usage_request_id']}", headers=other).status_code == 404


def _load_req(req_id):
    """Fetch a UsageRequest directly (to build the owner's signed link in tests)."""
    from app.database import SessionLocal
    from app.models import UsageRequest

    db = SessionLocal()
    req = db.get(UsageRequest, req_id)
    _ = req.owner, req.original
    db.close()
    return req


def test_gate_block_and_unprotected(client):
    owner = _register(client, "ravi@example.com", "Ravi")
    photo = scene(81, w=1080, h=1080)
    prot = client.post("/api/v1/protect", headers=owner, files={"file": ("p.jpg", jpg(photo), "image/jpeg")},
                       data={"title": "Portrait"}).json()
    protected = client.get(f"/api/v1/protect/{prot['id']}/download", headers=owner).content
    platform = _platform_key(client, "YouTube")

    # Unrelated upload → not_protected
    g = client.post("/api/v1/gate/check", headers=platform,
                    files={"file": ("u.jpg", jpg(scene(82, w=1080, h=1080)), "image/jpeg")},
                    data={"uploader_handle": "@someone"}).json()
    assert g["decision"] == "not_protected"

    # Re-upload of the protected photo → hold → owner blocks in the app → denied
    g = client.post("/api/v1/gate/check", headers=platform, files={"file": ("p.jpg", protected, "image/jpeg")},
                    data={"uploader_handle": "@copycat", "platform": "youtube"}).json()
    assert g["decision"] == "hold"
    r = client.post(f"/api/v1/usage-requests/{g['usage_request_id']}/decision", headers=owner,
                    json={"approve": False, "note": "Not allowed"})
    assert r.json()["status"] == "denied"
    assert client.get(f"/api/v1/gate/status/{g['usage_request_id']}", headers=platform).json()["decision"] == "denied"

    # Someone else can't re-protect (claim) Ravi's protected photo
    thief = _register(client, "claim@example.com")
    r = client.post("/api/v1/protect", headers=thief, files={"file": ("p.jpg", protected, "image/jpeg")},
                    data={"title": "Mine"})
    assert r.status_code == 409


def test_protect_video_keeps_watermark_after_reencode(client, tmp_path):
    import shutil

    import pytest

    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    owner = _register(client, "neha@example.com", "Neha")
    src = write_video(tmp_path / "clip.mp4", seed=91, seconds=3, fps=10)
    r = client.post("/api/v1/protect", headers=owner, files={"file": ("clip.mp4", src.read_bytes(), "video/mp4")},
                    data={"title": "Dance clip"})
    assert r.status_code == 201, r.text
    prot = r.json()
    data = client.get(f"/api/v1/protect/{prot['id']}/download", headers=owner).content
    marked = tmp_path / "marked.mp4"
    marked.write_bytes(data)
    reenc = tmp_path / "reenc.mp4"  # simulate the platform re-encoding at lower quality and 720 px
    import subprocess
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(marked), "-vf", "scale=720:-2",
                    "-c:v", "libx264", "-crf", "28", str(reenc)], check=True)
    assert prot["mark_id"] in wm.detect_in_file(reenc)
    v = client.post("/api/v1/verify", files={"file": ("r.mp4", reenc.read_bytes(), "video/mp4")}).json()
    assert v["protected"] and v["certificate"]["manifest"]["title"] == "Dance clip"


def test_cloak_pgd_moves_encoding_towards_grey():
    """The cloak's optimisation loop works with any encoder (here a small random CNN stands in for the SD VAE)."""
    import pytest

    torch = pytest.importorskip("torch")  # optional dependency (requirements-cloak.txt)

    from app.services.cloak import cloak_tensor

    torch.manual_seed(0)
    enc_net = torch.nn.Sequential(torch.nn.Conv2d(3, 8, 3, stride=2), torch.nn.ReLU(), torch.nn.Conv2d(8, 4, 3, stride=2))
    x = torch.from_numpy(cv2.cvtColor(scene(5, w=128, h=128), cv2.COLOR_BGR2RGB)).permute(2, 0, 1)[None].float() / 255
    target = enc_net(torch.full_like(x, 0.5) * 2 - 1)
    before = torch.nn.functional.mse_loss(enc_net(x * 2 - 1), target).item()
    xc = cloak_tensor(x, enc_net, eps=0.06, steps=150, step_size=0.004)
    after = torch.nn.functional.mse_loss(enc_net(xc * 2 - 1), target).item()
    assert after < before * 0.5  # encoder now "sees" something much closer to grey
    assert (xc - x).abs().max().item() <= 0.06 + 1e-6  # perturbation stays within budget
