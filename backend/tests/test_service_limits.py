import logging

import pytest
from fastapi.testclient import TestClient

from backend.app import examples, main

client = TestClient(main.app)


def send(data, options=""):
    return client.post("/api/audit"+options, files={"file": ("private.csv", data, "text/csv")})


@pytest.mark.parametrize("data", [
    b"assigned_treatment,converted,converted\n0,0,1",
    b"assigned_treatment,converted\n0,1,1",
    b"assigned_treatment,converted\n1,\x00",
    b"assigned_treatment,converted\n1,\xff",
    b'assigned_treatment,converted\n0,"1',
    b"assigned_treatment,converted\n1," + b"a"*257,
])
def test_malformed_csv_is_rejected(data):
    assert send(data).status_code == 422


def test_large_request_never_reaches_parser(monkeypatch):
    monkeypatch.setattr(main, "parse_csv", lambda raw: pytest.fail("should not parse"))
    response = client.post("/api/audit", headers={"Content-Length": "900000000"})
    assert response.status_code == 413
    assert response.headers["x-request-id"]


def test_work_limits_and_cardinality(monkeypatch):
    data = client.get("/api/examples/rare").content
    settings = "?control_arm=Control&randomization_inference=true"
    assert send(data, settings+"&randomization_resamples=1000000").status_code == 422
    monkeypatch.setattr(main, "MAX_STRATA", 1)
    assert send(data, settings).status_code == 413


def test_logs_do_not_echo_csv_query_or_filename(caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    response = send("assigned_treatment,converted\n0,SECRET_TEXT", "?control_arm=PRIVATE_LABEL")
    assert response.status_code == 422
    assert response.headers["x-request-id"] in caplog.text
    for value in ["SECRET_TEXT", "private.csv", "PRIVATE_LABEL"]:
        assert value not in caplog.text


def test_ready_cors_and_capacity():
    response = client.get("/api/ready", headers={"Origin":"https://example.invalid"})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
    assert response.headers["cache-control"] == "no-store"
    slots = 0
    try:
        while main.SLOTS.acquire(blocking=False):
            slots += 1
        assert client.get("/api/ready").status_code == 503
        assert client.get("/api/health").status_code == 200
    finally:
        for _ in range(slots):
            main.SLOTS.release()


@pytest.fixture
def synthetic_hillstrom(monkeypatch, tmp_path):
    path = tmp_path / "synthetic.csv"
    rows = "No E-Mail,0,x\nMens E-Mail,1,y\nWomens E-Mail,0,z\n"
    path.write_text("segment,conversion,private\n" + rows * 21333 + "No E-Mail,1,x\n")
    monkeypatch.setattr(examples, "HILLSTROM", path)
    monkeypatch.setenv("ENABLE_HILLSTROM", "1")
    examples.hillstrom.cache_clear()
    try:
        yield path
    finally:
        examples.hillstrom.cache_clear()


def test_local_data_requires_explicit_opt_in(synthetic_hillstrom, monkeypatch):
    monkeypatch.delenv("ENABLE_HILLSTROM")
    assert client.get("/api/examples/hillstrom").status_code == 404
    monkeypatch.setenv("ENABLE_HILLSTROM", "1")
    monkeypatch.setattr(examples, "HILLSTROM", synthetic_hillstrom.with_name("absent.csv"))
    assert client.get("/api/ready").json()["hillstrom_available"] is False
    assert client.get("/api/examples/hillstrom").status_code == 404


def test_hillstrom_returns_only_two_analysis_fields(synthetic_hillstrom):
    example = client.get("/api/examples/hillstrom")
    assert example.text.splitlines()[0] == "assigned_arm,converted"
    assert len(example.text.splitlines()) == 64001
    assert client.get("/api/examples/unknown").status_code == 404


def test_query_and_chunked_upload_limits():
    assert client.get("/api/health?q=" + "x"*8200).status_code == 414
    response = client.post("/api/audit", content=iter([b"x" * 65536] * 162))
    assert response.status_code == 413


def test_request_deadline_and_slot_release():
    import asyncio
    from backend.app.limits import RequestLimits

    async def slow(scope, receive, send):
        await asyncio.sleep(1)

    async def request():
        return {"type": "http.request", "body": b""}

    messages = []

    async def record(message):
        messages.append(message)

    guard = RequestLimits(slow, 100)
    guard.seconds = .02
    scope = dict(type="http", path="/api/audit", query_string=b"", headers=[])
    asyncio.run(guard(scope, request, record))
    assert messages[0]["status"] == 504
    assert guard.active == 0


def test_public_mode_disables_hillstrom_even_after_caching(monkeypatch, synthetic_hillstrom):
    assert client.get("/api/examples/hillstrom").status_code == 200
    monkeypatch.setenv("ENABLE_HILLSTROM", "0")
    assert client.get("/api/ready").json()["hillstrom_available"] is False
    assert client.get("/api/examples/hillstrom").status_code == 404
    assert client.get("/api/examples/healthy").status_code == 200
