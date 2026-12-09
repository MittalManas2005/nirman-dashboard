def test_login_and_me(client, auth):
    r = client.get("/api/auth/me", headers=auth)
    assert r.status_code == 200
    assert r.json()["role"] == "admin"


def test_bad_password(client):
    r = client.post("/api/auth/login", json={"email": "admin@nirmaan.local", "password": "nope"})
    assert r.status_code == 401


def test_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401


def test_health(client):
    assert client.get("/api/health").json() == {"ok": True}
