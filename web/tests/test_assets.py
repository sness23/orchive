import pytest


@pytest.fixture
def mp3(assets_dir):
    p = assets_dir / "recordings" / "1985" / "001A"
    p.mkdir(parents=True)
    (p / "audio.mp3").write_bytes(bytes(range(256)) * 3 + bytes(232))   # 1000 bytes
    (assets_dir.parent / "secret.db").write_bytes(b"x")
    return "/assets/recordings/1985/001A/audio.mp3"


def get(client, url, rng):
    return client.get(url, headers={"Range": rng})


def test_full_get(client, mp3):
    r = client.get(mp3)
    assert r.status_code == 200 and len(r.data) == 1000 and r.headers["Accept-Ranges"] == "bytes"
    assert r.mimetype == "audio/mpeg"


def test_range_open_ended(client, mp3):
    r = get(client, mp3, "bytes=900-")
    assert r.status_code == 206 and r.headers["Content-Range"] == "bytes 900-999/1000" and len(r.data) == 100


def test_range_closed(client, mp3):
    r = get(client, mp3, "bytes=0-99")
    assert r.status_code == 206 and len(r.data) == 100 and r.data[:3] == b"\x00\x01\x02"


def test_range_unsatisfiable(client, mp3):
    assert get(client, mp3, "bytes=5000-").status_code == 416


def test_traversal_blocked(client, mp3):
    assert client.get("/assets/../secret.db").status_code == 404
    assert client.get("/assets/%2e%2e/secret.db").status_code == 404
    assert client.get("/assets/recordings/../../secret.db").status_code == 404


def test_missing_is_404(client, mp3):
    assert client.get("/assets/recordings/1985/001B/audio.mp3").status_code == 404
