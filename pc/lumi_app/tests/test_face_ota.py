"""face_ota.py against a fake XIAO (a local HTTP server that checks the token like firmware/xiao_head/src/faceota.cpp does)."""
from __future__ import annotations

import hashlib
import json
import struct
import threading
import zlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

import face_ota

PASSWORD = "bench123"
NONCE = "00112233445566778899aabbccddeeff"
IMAGE = b"\xe9" + bytes(range(256)) * 500  # 128 001 bytes, starts with the ESP image magic


class FakeXiao(BaseHTTPRequestHandler):
    enabled = True
    received: list[bytes] = []
    face_ok_after = 0  # VER calls that fail before the face board "comes back"
    ver_calls = 0
    last_path = ""

    def log_message(self, *a):  # quiet
        pass

    def _json(self, code: int, obj: dict) -> None:
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        if u.path == "/face_ota":
            self._json(200, {"face_ota": True, "enabled": type(self).enabled, "nonce": NONCE if type(self).enabled else ""})
        elif u.path == "/face":
            type(self).ver_calls += 1
            ok = type(self).ver_calls > type(self).face_ok_after
            self._json(200, {"sent": "VER", "ok": ok, "reply": "OK face_board 2 ota" if ok else "no reply"})
        else:
            self._json(404, {})

    def do_POST(self):  # noqa: N802
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        body = self.rfile.read(int(self.headers["Content-Length"]))
        want = hashlib.md5(f"{NONCE}:{PASSWORD}".encode()).hexdigest()
        if q.get("token") != want:
            self._json(403, {"ok": False, "error": "wrong password or the nonce is too old"})
        elif int(q["size"]) != len(body) or q["md5"] != hashlib.md5(body).hexdigest():
            self._json(400, {"ok": False, "error": "size or md5 do not match the body"})
        else:
            type(self).received.append(body)
            type(self).last_path = u.path
            self._json(200, {"ok": True, "bytes": len(body), "baud": 921600, "seconds": 1.0})


@pytest.fixture()
def xiao():
    FakeXiao.enabled, FakeXiao.received, FakeXiao.face_ok_after, FakeXiao.ver_calls = True, [], 0, 0
    srv = HTTPServer(("127.0.0.1", 0), FakeXiao)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"127.0.0.1:{srv.server_port}"
    srv.shutdown()


def host_port(addr: str) -> tuple[str, int]:
    h, p = addr.split(":")
    return h, int(p)


def test_token_matches_the_firmware_definition():
    assert face_ota.token(NONCE, PASSWORD) == hashlib.md5(f"{NONCE}:{PASSWORD}".encode()).hexdigest()


def test_upload_sends_the_image_with_a_valid_token(xiao):
    h, p = host_port(xiao)
    res = face_ota.upload(h, IMAGE, PASSWORD, port=p)
    assert res["ok"] and res["bytes"] == len(IMAGE)
    assert FakeXiao.received == [IMAGE]


def test_xiao_target_uses_its_own_route_and_limit(xiao):
    h, p = host_port(xiao)
    res = face_ota.upload(h, IMAGE, PASSWORD, port=p, target="xiao")
    assert res["ok"] and FakeXiao.received == [IMAGE] and FakeXiao.last_path == "/xiao_ota"
    with pytest.raises(face_ota.OtaError, match="xiao accepts"):
        face_ota.check_image(b"\xe9" * 3_300_000, "xiao")
    face_ota.check_image(b"\xe9" * 3_300_000, "face")


def test_wrong_password_is_reported_and_nothing_is_stored(xiao):
    h, p = host_port(xiao)
    with pytest.raises(face_ota.OtaError, match="403.*wrong password"):
        face_ota.upload(h, IMAGE, "not-the-password", port=p)
    assert FakeXiao.received == []


def test_xiao_without_password_build_is_named(xiao):
    FakeXiao.enabled = False
    h, p = host_port(xiao)
    with pytest.raises(face_ota.OtaError, match="LUMI_OTA_PASSWORD"):
        face_ota.upload(h, IMAGE, PASSWORD, port=p)


def test_bad_images_are_refused_before_any_network_traffic():
    with pytest.raises(face_ota.OtaError, match="bytes"):
        face_ota.check_image(b"\xe9" * 10)
    with pytest.raises(face_ota.OtaError, match="0xE9"):
        face_ota.check_image(b"\x00" * 200_000)
    face_ota.check_image(IMAGE)


def test_no_robot_gives_a_readable_error():
    with pytest.raises(face_ota.OtaError, match="no answer"):
        face_ota.status("127.0.0.1", port=9, timeout=1.0)


def test_wait_for_face_polls_until_it_answers(xiao, monkeypatch):
    monkeypatch.setattr(face_ota.time, "sleep", lambda s: None)
    FakeXiao.face_ok_after = 3
    h, p = host_port(xiao)
    assert face_ota.wait_for_face(h, p, seconds=5).startswith("OK face_board 2")
    assert FakeXiao.ver_calls == 4


def test_main_end_to_end_exit_codes(xiao, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(face_ota.time, "sleep", lambda s: None)
    img = tmp_path / "firmware.bin"
    img.write_bytes(IMAGE)
    h, p = host_port(xiao)
    base = [str(img), "--host", h, "--port", str(p)]
    assert face_ota.main(base + ["--password", PASSWORD]) == 0
    assert "PASS" in capsys.readouterr().out
    assert face_ota.main(base + ["--password", "wrong"]) == 1
    monkeypatch.delenv("LUMI_OTA_PASSWORD", raising=False)
    assert face_ota.main(base) == 1  # no password given
    assert "no password" in capsys.readouterr().err
    assert face_ota.main(["--check", "--host", h, "--port", str(p)]) == 0


def test_frame_fixture_for_the_firmware_test():
    """the bytes firmware/common/lumi_ota/test_lumi_ota.cpp expects (zlib CRC-32, little endian)"""
    payload = b"Lumi OTA"
    head = struct.pack("<HH", 7, len(payload))
    frame = b"\xa5\x5a" + head + payload + struct.pack("<I", zlib.crc32(head + payload) & 0xFFFFFFFF)
    assert frame.hex() == "a55a070008004c756d69204f544117c248f8"
