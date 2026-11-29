import time


def test_all_checks_ok_with_real_services(make_client):
    """AC4: /ready reports ok for redis, chroma, storage and worker."""
    r = make_client().get("/api/v1/ready")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "ok"
    assert set(body["checks"]) == {"redis", "chroma", "storage", "worker"}
    assert all(c["ok"] for c in body["checks"].values())


def test_wrong_chroma_host_gives_503_and_others_still_report(make_client):
    """AC5: a broken dependency flips /ready to 503 without hiding the others."""
    r = make_client(chroma_host="203.0.113.1", chroma_port=1).get("/api/v1/ready")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "degraded"
    assert body["checks"]["chroma"]["ok"] is False
    assert body["checks"]["chroma"]["detail"]
    assert body["checks"]["redis"]["ok"] is True
    assert body["checks"]["storage"]["ok"] is True


def test_unreachable_dependencies_answer_in_bounded_time(make_client):
    """RF 4: closed-port Redis and Chroma still get a prompt 503 envelope."""
    client = make_client(
        redis_url="redis://127.0.0.1:1/0", chroma_host="127.0.0.1", chroma_port=1
    )
    start = time.monotonic()
    r = client.get("/api/v1/ready")
    assert time.monotonic() - start < 10
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "degraded"
    assert body["checks"]["redis"]["ok"] is False
    assert body["checks"]["chroma"]["ok"] is False
    assert body["checks"]["worker"]["ok"] is False


def test_health_needs_no_dependencies(make_client):
    """/health stays 200 even when Redis and Chroma settings are broken."""
    client = make_client(
        redis_url="redis://127.0.0.1:1/0", chroma_host="127.0.0.1", chroma_port=1
    )
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
