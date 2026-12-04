"""Integration checks for the API. Set KRIO_TEST_DATABASE_URL to a disposable DB."""

import os
import socket
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import httpx
import jwt
import psycopg2
import pytest
import uvicorn
import yaml
from fastapi.testclient import TestClient

from scripts.seed import seed, seed_id
from services.api.main import app, scan_once
from services.emulator.device_keys import device_key
from services.emulator.fleet import Simulation, build_fleet
from services.emulator.payload import DeviceConfig, build_payload
from services.emulator.sinks import HttpSink

JWT_SECRET = "test-jwt-secret-long-enough-for-demo-api"
DEVICE_SECRET = "test-device-secret-long-enough-for-demo-api"


def test_checked_in_openapi_matches_the_application():
    with open("docs/openapi.yaml", encoding="utf-8") as document:
        assert yaml.safe_load(document) == app.openapi()


@pytest.fixture(scope="module")
def database(tmp_path_factory):
    dsn = os.getenv("KRIO_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Set KRIO_TEST_DATABASE_URL to a migrated, empty test database")
    with pytest.MonkeyPatch.context() as env:
        for key, value in (
            ("DATABASE_URL", dsn),
            ("JWT_SECRET_KEY", JWT_SECRET),
            ("KRIO_DEVICE_SECRET", DEVICE_SECRET),
            ("KRIO_DATA_DIR", str(tmp_path_factory.mktemp("krio-api"))),
        ):
            env.setenv(key, value)

        conn = psycopg2.connect(dsn)
        try:
            with conn, conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM tenants")
                if cur.fetchone()[0]:
                    pytest.fail("Integration tests require an empty database")
            seed(conn, "password123")
            seed(conn, "password123")
            with conn, conn.cursor() as cur:
                cur.execute("INSERT INTO tenants (name) VALUES ('Other tenant') RETURNING id")
                tenant_id = cur.fetchone()[0]
                cur.execute(
                    "INSERT INTO users (tenant_id, email, password_hash, role) "
                    "VALUES (%s, 'other@test.local', %s, 'owner')",
                    (tenant_id, bcrypt.hashpw(b"password123", bcrypt.gensalt()).decode()),
                )
            yield conn
        finally:
            conn.close()


@pytest.fixture
def client(database):
    with TestClient(app) as client:
        yield client


def login(client, email="admin@demo.com", password="password123"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def headers(client, email="admin@demo.com"):
    response = login(client, email)
    assert response.status_code == 200
    # Tests authenticate with explicit bearer headers; drop the session cookie so
    # requests without headers stay anonymous.
    client.cookies.clear()
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def device_headers(code):
    return {"X-Device-Key": device_key(DEVICE_SECRET, code)}


def test_health_auth_and_tenant_isolation(client):
    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    assert health["models"]["freshness"] in ("loading", "loaded", "unavailable")
    assert client.get("/api/auth/me").status_code == 401
    assert login(client, password="invalid").status_code == 401
    auth = headers(client)
    assert client.get("/api/auth/me", headers=auth).json()["role"] == "owner"

    now = datetime.now(timezone.utc)
    expired = jwt.encode(
        {"sub": seed_id("admin"), "iat": now - timedelta(hours=2), "exp": now - timedelta(hours=1)},
        JWT_SECRET, algorithm="HS256",
    )
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    devices = client.get("/api/devices", headers=auth).json()
    assert len(devices) == 3
    assert all(device["temp_c"] is not None for device in devices)
    other = headers(client, "other@test.local")
    assert client.get("/api/devices", headers=other).json() == []
    assert client.get(f"/api/devices/{devices[0]['id']}", headers=other).status_code == 404
    assert client.get("/api/readings", params={"device_id": devices[0]["id"]}, headers=other).status_code == 404
    assert client.get("/api/alerts", headers=other).json() == []
    assert client.get("/api/shipments", headers=other).json() == []


def test_ingest_validation_idempotency_and_watermark(client, database):
    code = "KRIO-0002"
    now = datetime.now(timezone.utc)
    payload = build_payload(DeviceConfig(code), now, 1, 3.25, batt_v=4.1)
    auth = device_headers(code)
    assert client.post("/api/ingest", json=payload).status_code == 401
    assert client.post("/api/ingest", json=payload, headers=device_headers("KRIO-0001")).status_code == 401
    for invalid in (
        dict(payload, schema="invalid"), dict(payload, seq="1"), dict(payload, ts=123456789),
        dict(payload, link="lora"), dict(payload, padded="x" * 512),
        {key: value for key, value in payload.items() if key != "buffered"},
    ):
        assert client.post("/api/ingest", json=invalid, headers=auth).status_code == 400

    unknown = dict(payload, device_id="UNKNOWN")
    assert client.post("/api/ingest", json=unknown, headers=device_headers("UNKNOWN")).status_code == 404
    assert client.post("/api/ingest", json=payload, headers=auth).status_code == 201
    duplicate = client.post("/api/ingest", json=dict(payload, temp_c=9), headers=auth)
    assert duplicate.status_code == 200
    assert duplicate.json() == {"inserted": False}

    old = build_payload(DeviceConfig(code), now - timedelta(minutes=2), 0, 4.5, buffered=True)
    assert client.post("/api/ingest", json=old, headers=auth).status_code == 201
    with database, database.cursor() as cur:
        cur.execute(
            "SELECT d.last_seen_at = r.ts, r.temp_c FROM devices d JOIN readings r ON r.device_id=d.id "
            "WHERE d.device_id=%s AND r.ts=%s",
            (code, payload["ts"]),
        )
        assert cur.fetchall() == [(True, 3.25)]


def test_shipment_readings_and_alerts(client, database):
    auth = headers(client)
    listing = client.get("/api/shipments", headers=auth).json()
    assert len(listing) == 3
    shipment = next(item for item in listing if item["device_id"] == seed_id("KRIO-0001"))
    assert shipment["temp_max_c"] == 4
    assert client.get(f"/api/shipments/{shipment['id']}", headers=auth).json() == shipment
    end = datetime.now(timezone.utc)
    for hours in (1, 24):
        chart = client.get(
            "/api/readings",
            params={"device_id": shipment["device_id"], "from": (end - timedelta(hours=hours)).isoformat(),
                    "to": end.isoformat(), "bucket": "5m"},
            headers=auth,
        )
        assert chart.status_code == 200
        assert len(chart.json()) >= hours * 11

    # The seed creates no alerts; every alert in the demo comes from the scanner.
    baseline = client.get("/api/alerts", headers=auth).json()
    assert baseline == []
    code = "KRIO-0001"
    payload = build_payload(DeviceConfig(code), end, 1, 12)
    assert client.post("/api/ingest", json=payload, headers=device_headers(code)).status_code == 201
    scan_once()
    scan_once()
    active = client.get("/api/alerts", headers=auth).json()
    assert len(active) == len(baseline) + 1
    alert = active[0]
    assert alert["kind"] == "KEGAGALAN_PENDINGIN"
    assert alert["severity"] == "critical"
    assert alert["predicted_for"] is None
    ack_url = f"/api/alerts/{alert['id']}/ack"
    assert client.post(ack_url, headers=headers(client, "viewer@demo.com")).status_code == 403
    assert client.post(ack_url, headers=headers(client, "other@test.local")).status_code == 404
    ack = client.post(ack_url, headers=auth).json()
    assert ack["acked_by"] == seed_id("admin")
    assert ack["resolved_at"] is not None
    assert client.post(ack_url, headers=auth).json() == ack
    assert alert["id"] not in {item["id"] for item in client.get("/api/alerts", headers=auth).json()}

    with database, database.cursor() as cur:
        cur.execute(
            "UPDATE readings SET ts = ts - interval '3 days' WHERE device_id = %s",
            (shipment["device_id"],),
        )
        cur.execute(
            "UPDATE devices SET last_seen_at = last_seen_at - interval '3 days' WHERE id = %s",
            (shipment["device_id"],),
        )
    scan_once()
    offline = client.get("/api/alerts", headers=auth).json()[0]
    assert offline["kind"] == "DEVICE_OFFLINE"
    detail_url = f"/api/devices/{shipment['device_id']}"
    assert client.get(detail_url, headers=auth).json()["status"] == "offline"
    recovered_at = datetime.now(timezone.utc) + timedelta(seconds=1)
    recovery = build_payload(DeviceConfig(code), recovered_at, 2, 2)
    assert client.post("/api/ingest", json=recovery, headers=device_headers(code)).status_code == 201
    scan_once()
    resolved = client.get("/api/alerts", headers=auth, params={"status": "resolved"}).json()
    assert offline["id"] in {item["id"] for item in resolved}
    assert client.get(detail_url, headers=auth).json()["status"] == "online"


def test_emulator_http_to_postgres_to_devices(database):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.02)
            assert server.started
            with httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
                auth = headers(client)
                sink = HttpSink(f"http://127.0.0.1:{port}/api/ingest", DEVICE_SECRET)
                now = datetime.now(timezone.utc) + timedelta(seconds=2)
                devices = build_fleet([("KRIO-0003", "lora")], mode="normal", seed=42)
                Simulation(devices, sink, duration_s=0, started_at=now).run()
                data = client.get("/api/devices", headers=auth).json()
                lora = next(item for item in data if item["device_id"] == "KRIO-0003")
                assert lora["status"] == "online"
                with database, database.cursor() as cur:
                    cur.execute(
                        "SELECT temp_c FROM readings WHERE device_id = %s AND ts = %s",
                        (lora["id"], lora["last_seen_at"]),
                    )
                    assert cur.fetchone()[0] == pytest.approx(lora["temp_c"])
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive()


def scan_now():
    """Pemindaian yang pasti berjalan: scan_once dilewati selama pemindai terjadwal mengunci."""
    for _ in range(200):
        result = scan_once()
        if result is not None:
            return result
        time.sleep(0.05)
    pytest.fail("Alert scan never obtained its lock")


def _replace_readings(database, code, temps, step_min=5):
    """Ganti pembacaan satu perangkat dengan deret yang berakhir sekarang."""
    end = datetime.now(timezone.utc).replace(microsecond=0)
    device = seed_id(code)
    with database, database.cursor() as cur:
        cur.execute("SELECT id FROM shipments WHERE device_id = %s AND status = 'active'", (device,))
        shipment = cur.fetchone()[0]
        cur.execute("DELETE FROM alerts WHERE device_id = %s", (device,))
        cur.execute("DELETE FROM readings WHERE device_id = %s", (device,))
        for index, value in enumerate(temps):
            ts = end - timedelta(minutes=step_min * (len(temps) - 1 - index))
            cur.execute(
                "INSERT INTO readings (device_id, ts, shipment_id, seq, temp_c) VALUES (%s, %s, %s, %s, %s)",
                (device, ts, shipment, index, value),
            )
        cur.execute("UPDATE devices SET last_seen_at = %s WHERE id = %s", (end, device))
    return device, str(shipment)


def test_cooling_failure_and_door_opening_reach_shipment_timeline(client, database):
    auth = headers(client)
    failing, failing_shipment = _replace_readings(
        database, "KRIO-0001", [2.0] * 30 + [2.0 + 1.2 * step for step in range(1, 9)]
    )
    opened, opened_shipment = _replace_readings(database, "KRIO-0002", [2.0] * 30 + [7.0, 7.0, 2.0])

    scan_now()
    scan_now()
    listing = client.get("/api/alerts", headers=auth, params={"status": "all"}).json()

    failure = [a for a in listing if a["device_id"] == failing and "terduga" in a["message"]]
    assert [(a["kind"], a["severity"], a["shipment_id"]) for a in failure] == [
        ("KEGAGALAN_PENDINGIN", "critical", failing_shipment)
    ]
    assert "lgbm-forecast-v1" in failure[0]["message"]

    door = [a for a in listing if a["device_id"] == opened and a["kind"] == "PINTU_DIBUKA"]
    assert [(a["severity"], a["shipment_id"]) for a in door] == [("info", opened_shipment)]
    assert door[0]["resolved_at"] is not None
    assert door[0]["id"] not in {a["id"] for a in client.get("/api/alerts", headers=auth).json()}


def test_predicted_excursion_is_raised_before_the_limit_is_crossed(client, database):
    from services.alerting.scanner import scan
    from services.api.forecasts import refresh_forecasts

    auth = headers(client)
    device, shipment = _replace_readings(database, "KRIO-0002", [3.0] * 15)
    with database, database.cursor() as cur:
        cur.execute("""
            UPDATE readings SET ts = ts - interval '15 minutes' WHERE device_id = %s
            """, (device,))
        cur.execute("DELETE FROM forecasts WHERE device_id = %s", (device,))
        cur.execute("SELECT max(ts) FROM readings WHERE device_id = %s", (device,))
        issued_base = cur.fetchone()[0]

    class Fixed:
        peak = 4.812

        def forecast(self, readings, **_):
            issued = max(ts for ts, _ in readings)
            peak = self.peak if readings[-1][1] == 3.0 else 3.25
            return [{"issued_at": issued, "target_ts": issued + timedelta(minutes=30), "horizon_min": 30,
                     "predicted_c": peak, "model_version": "lgbm-forecast-v1"}]

    model = Fixed()
    with database:
        refresh_forecasts(database, model, now=issued_base)
        scan(database, now=issued_base)
    url = f"/api/shipments/{shipment}/forecast"
    shown = client.get(url, headers=auth).json()
    stored = client.get("/api/forecasts", params={"device_id": device}, headers=auth).json()
    hazard = next(row for row in stored if row["issued_at"] == shown["issued_at"])
    matching = [a for a in client.get("/api/alerts", headers=auth).json()
                if a["device_id"] == device and a["kind"] == "PREDICTED_EXCURSION"]
    assert len(matching) == 1 and matching[0]["severity"] == "warning"
    found = matching[0]
    assert shown["items"][0]["predicted_c"] == hazard["predicted_c"]
    assert f"diprediksi {hazard['predicted_c']:.2f} °C" in found["message"]
    assert datetime.fromisoformat(found["predicted_for"]) == datetime.fromisoformat(hazard["target_ts"])

    for attempt in (1, 2):
        issued = issued_base + timedelta(minutes=5 * attempt)
        with database, database.cursor() as cur:
            cur.execute("""
                INSERT INTO readings (device_id, ts, shipment_id, seq, temp_c)
                VALUES (%s, %s, %s, %s, 3.25)
                """, (device, issued, shipment, 20 + attempt))
            refresh_forecasts(database, model, now=issued)
            scan(database, now=issued)
            scan(database, now=issued)
        state = next(a for a in client.get("/api/alerts?status=all", headers=auth).json() if a["id"] == found["id"])
        assert (state["resolved_at"] is not None) == (attempt == 2)
        assert state["acked_by"] is None


def test_shelf_life_state_is_updated_and_served(client, database):
    from services.api.main import refresh_shelf_life_once

    auth = headers(client)
    device, shipment = _replace_readings(database, "KRIO-0001", [2.0] * 36)
    with database, database.cursor() as cur:
        cur.execute("DELETE FROM shelf_life_states WHERE shipment_id = %s", (shipment,))
    for _ in range(200):
        refresh_shelf_life_once()
        with database, database.cursor() as cur:
            cur.execute(
                "SELECT remaining_pct, projected_pct_60m, mkt_c, updated_at "
                "FROM shelf_life_states WHERE shipment_id = %s", (shipment,),
            )
            stored = cur.fetchone()
        if stored:
            break
        time.sleep(0.05)
    remaining, projected, mkt, updated_at = stored
    assert 98 < projected < remaining < 100
    assert mkt == pytest.approx(2.0, abs=0.01)

    url = f"/api/shipments/{shipment}/shelf-life"
    body = client.get(url, headers=auth).json()
    assert body["remaining_pct"] == pytest.approx(remaining, abs=0.01)
    assert body["projection_model_version"] == "lgbm-forecast-v1"
    assert datetime.fromisoformat(body["updated_at"]) == updated_at
    assert client.get(url).status_code == 401
    assert client.get(url, headers=headers(client, "other@test.local")).status_code == 404

    with database, database.cursor() as cur:
        cur.execute("DELETE FROM readings WHERE device_id = %s", (device,))
    empty = client.get(url, headers=auth).json()
    assert empty["remaining_pct"] is None and empty["shipment_id"] == shipment


class ClientSink:
    """Send emulator payloads through the in-process API, like HttpSink does."""

    def __init__(self, client):
        self.client = client

    def send(self, payload):
        response = self.client.post(
            "/api/ingest", json=payload,
            headers={**device_headers(payload["device_id"]), "X-KRIO-Source": "simulation"},
        )
        assert response.status_code in (200, 201), response.text

    def close(self):
        pass


def test_simulation_runs_scenario_through_ingest(client, database, monkeypatch):
    from services.api import simulation

    monkeypatch.setattr(simulation, "SPEED", 7200.0)
    monkeypatch.setattr(simulation, "make_sink", lambda: ClientSink(client))
    auth = headers(client)
    device = next(d for d in client.get("/api/devices", headers=auth).json() if d["device_id"] == "KRIO-0002")
    form = {"device_id": device["id"], "mode": "excursion"}

    viewer = headers(client, "viewer@demo.com")
    assert client.post("/api/simulation", json=form, headers=viewer).status_code == 403
    other = headers(client, "other@test.local")
    assert client.post("/api/simulation", json=form, headers=other).status_code == 404

    started = client.post("/api/simulation", json=form, headers=auth)
    assert started.status_code == 201
    assert client.post("/api/simulation", json=form, headers=auth).status_code == 409
    for _ in range(200):
        state = client.get("/api/simulation", headers=auth).json()
        if state["state"] != "running":
            break
        time.sleep(0.05)
    assert state["state"] == "finished", state
    assert state["sent"] > 0
    with database, database.cursor() as cur:
        cur.execute("SELECT count(*) FROM readings WHERE device_id = %s AND simulated", (device["id"],))
        assert cur.fetchone()[0] == state["sent"]
    assert [e["text"] for e in state["events"]][:2] == ["Simulasi dimulai", "Pendingin berhenti bekerja"]
    assert client.get("/api/simulation", headers=other).json() is None

    scan_now()
    active = client.get("/api/alerts", headers=auth).json()
    assert any(a["device_id"] == device["id"] and a["kind"] == "KEGAGALAN_PENDINGIN" for a in active)


def test_simulated_time_scales_offline_threshold():
    from services.alerting.rules import evaluate_offline

    now = datetime.now(timezone.utc)
    seen = now - timedelta(seconds=31)
    assert evaluate_offline(seen, now, "Boks", link_type="cellular") is None
    draft = evaluate_offline(seen, now, "Boks", link_type="cellular", time_scale=20)
    assert draft is not None and "waktu simulasi" in draft.message
    assert evaluate_offline(seen, now, "Boks", link_type="lora", time_scale=20) is None


def test_ingest_skips_other_sources_while_device_is_simulated(client, database, monkeypatch):
    from services.api import simulation

    code = "KRIO-0001"
    run = simulation.Run(
        id=uuid.uuid4(), tenant_id="t", device_id=str(uuid.uuid4()), device_code=code,
        device_label=code, link="cellular", mode="normal",
    )
    with simulation.registry(update=True) as runs:
        runs["t"] = {"view": run.view().model_dump(mode="json"), "pid": os.getpid(), "stop_requested": False}
    now = datetime.now(timezone.utc).replace(microsecond=0)
    auth = device_headers(code)

    background = build_payload(DeviceConfig(code), now, 1, 3.0)
    skipped = client.post("/api/ingest", json=background, headers=auth)
    assert skipped.status_code == 200 and skipped.json() == {"inserted": False}

    simulated = build_payload(DeviceConfig(code), now + timedelta(seconds=1), 2, 3.0)
    sim_auth = {**auth, simulation.SOURCE_HEADER: simulation.SOURCE_SIMULATION}
    assert client.post("/api/ingest", json=simulated, headers=sim_auth).status_code == 201

    with database, database.cursor() as cur:
        cur.execute("SELECT time_scale FROM readings WHERE device_id = %s AND ts = %s", (seed_id(code), now + timedelta(seconds=1)))
        assert cur.fetchone()[0] == simulation.SPEED
    run.state = "finished"
    simulation.publish(run)
    assert client.post("/api/ingest", json=background, headers=auth).status_code == 201


def test_device_location_and_track(client, database):
    from services.api.dashboard import MAX_TRACK_POINTS, _downsample_track

    auth = headers(client)
    other = headers(client, "other@test.local")

    # Seeded LoRa device exposes static location and has no track.
    lora_id = seed_id("KRIO-0003")
    lora = client.get(f"/api/devices/{lora_id}", headers=auth).json()
    assert lora["lat"] == pytest.approx(-7.7956)
    assert lora["lon"] == pytest.approx(110.3695)
    assert lora["location_source"] == "static"
    assert client.get(f"/api/devices/{lora_id}/track", headers=auth).json() == []
    assert client.get(f"/api/devices/{lora_id}/track", headers=other).status_code == 404

    # Fresh cellular device without GPS has null location until a GPS reading arrives.
    cell_code = "KRIO-TRACK-01"
    created = client.post(
        "/api/devices",
        json={"device_id": cell_code, "label": "Boks Track Test", "link_type": "cellular"},
        headers=auth,
    )
    assert created.status_code == 201
    before = created.json()
    cell_id = before["id"]
    assert before["lat"] is None and before["lon"] is None and before["location_source"] is None

    now = datetime.now(timezone.utc).replace(microsecond=0)
    dev_auth = {"X-Device-Key": before["device_key"]}
    p1 = build_payload(DeviceConfig(cell_code), now - timedelta(minutes=10), 1, 2.5)
    p1["gps"] = {"lat": -6.1754, "lon": 106.8272}
    p2 = build_payload(DeviceConfig(cell_code), now - timedelta(minutes=5), 2, 2.7)
    p2["gps"] = {"lat": -6.1801, "lon": 106.8315}
    # Newer reading with no GPS should fall back to p2's coordinates.
    p3 = build_payload(DeviceConfig(cell_code), now - timedelta(minutes=1), 3, 2.9)

    for payload in (p1, p2, p3):
        assert client.post("/api/ingest", json=payload, headers=dev_auth).status_code == 201

    after = client.get(f"/api/devices/{cell_id}", headers=auth).json()
    assert after["lat"] == pytest.approx(-6.1801)
    assert after["lon"] == pytest.approx(106.8315)
    assert after["location_source"] == "gps"

    track = client.get(
        f"/api/devices/{cell_id}/track",
        params={"from": (now - timedelta(hours=1)).isoformat(), "to": now.isoformat()},
        headers=auth,
    )
    assert track.status_code == 200
    pts = track.json()
    assert len(pts) == 2
    assert pts[0]["lat"] == pytest.approx(-6.1754)
    assert pts[1]["lat"] == pytest.approx(-6.1801)

    # Tenant isolation and >24h range rejection.
    assert client.get(f"/api/devices/{cell_id}/track", headers=other).status_code == 404
    too_wide = client.get(
        f"/api/devices/{cell_id}/track",
        params={"from": (now - timedelta(hours=25)).isoformat(), "to": now.isoformat()},
        headers=auth,
    )
    assert too_wide.status_code == 400
    reversed_range = client.get(
        f"/api/devices/{cell_id}/track",
        params={"from": now.isoformat(), "to": (now - timedelta(minutes=5)).isoformat()},
        headers=auth,
    )
    assert reversed_range.status_code == 400

    # Downsampling caps at 500 points while keeping first and last coordinates.
    dense = [{"ts": now + timedelta(seconds=i), "lat": -6.1 - i * 0.0001, "lon": 106.8} for i in range(650)]
    sampled = _downsample_track(dense)
    assert len(sampled) == MAX_TRACK_POINTS
    assert sampled[0] == dense[0]
    assert sampled[-1] == dense[-1]



def test_login_sets_http_only_session_cookie(database):
    with TestClient(app, base_url="https://testserver") as browser:
        response = login(browser)
        assert response.status_code == 200
        set_cookie = response.headers["set-cookie"].lower()
        for part in ("krio_session=", "httponly", "secure", "samesite=strict", "path=/api"):
            assert part in set_cookie
        assert browser.get("/api/auth/me").json()["email"] == "admin@demo.com"
        assert browser.post("/api/auth/logout").status_code == 204
        assert browser.get("/api/auth/me").status_code == 401


def test_forecast_job_stores_rows_once_per_reading_and_serves_them(client, database, monkeypatch):
    from services.api import forecasts, main

    class Fixed:
        def forecast(self, readings, **_):
            issued = max(ts for ts, _ in readings)
            return [
                {"issued_at": issued, "target_ts": issued + timedelta(minutes=h), "horizon_min": h,
                 "predicted_c": 2.5 + h / 60, "model_version": "lgbm-forecast-v1"}
                for h in (30, 60)
            ]

    class Broken:
        def forecast(self, readings, **_):
            raise RuntimeError("model failed")

    # The API scheduler runs in the background during tests and looks up the
    # same forecast_model, so assert on stored rows rather than return values.
    monkeypatch.setattr(main, "forecast_model", lambda: Broken())
    device, _ = _replace_readings(database, "KRIO-0001", [2.0] * 24)
    with database, database.cursor() as cur:
        cur.execute("DELETE FROM forecasts")
    assert main.refresh_forecasts_once() in (0, None)

    monkeypatch.setattr(main, "forecast_model", lambda: Fixed())
    for _ in range(100):
        if main.refresh_forecasts_once() is not None:
            break
        time.sleep(0.02)
    else:
        pytest.fail("Forecast refresh never obtained its lock")
    assert main.refresh_forecasts_once() in (0, None)  # no new reading, no new forecast

    auth = headers(client)
    rows = client.get("/api/forecasts", params={"device_id": device}, headers=auth).json()
    assert [(r["horizon_min"], r["predicted_c"]) for r in rows] == [(30, 3.0), (60, 3.5)]
    assert client.get("/api/forecasts", params={"device_id": device}).status_code == 401
    other = headers(client, "other@test.local")
    assert client.get("/api/forecasts", params={"device_id": device}, headers=other).status_code == 404

    # A device that stopped sending gets no new forecast.
    with database, database.cursor() as cur:
        cur.execute("UPDATE readings SET ts = ts - interval '2 hours' WHERE device_id = %s", (device,))
        cur.execute("DELETE FROM forecasts")
    forecasts.refresh_forecasts(database, Fixed())
    with database, database.cursor() as cur:
        cur.execute("SELECT count(*) FROM forecasts WHERE device_id = %s", (device,))
        assert cur.fetchone()[0] == 0


def test_product_crud_validation_and_access(client, database):
    auth = headers(client)
    viewer = headers(client, "viewer@demo.com")
    other = headers(client, "other@test.local")
    form = {"name": "Ikan Kakap", "temp_min_c": 0, "temp_max_c": 4, "shelf_life_ref_h": 200}

    assert client.post("/api/products", json=form, headers=viewer).status_code == 403
    assert client.post("/api/products", json=dict(form, temp_min_c=5), headers=auth).status_code == 422
    assert client.post("/api/products", json=dict(form, shelf_life_ref_h=0), headers=auth).status_code == 422
    created = client.post("/api/products", json=form, headers=auth)
    assert created.status_code == 201
    product = created.json()
    assert product["ea_j_per_mol"] == 60000 and product["t_ref_k"] == pytest.approx(273.15)

    url = f"/api/products/{product['id']}"
    assert client.get(url, headers=other).status_code == 404
    assert client.put(url, json=dict(form, name="Ikan Kakap Merah"), headers=auth).json()["name"] == "Ikan Kakap Merah"
    assert any(p["id"] == product["id"] for p in client.get("/api/products", headers=viewer).json())
    assert client.delete(url, headers=other).status_code == 404
    assert client.delete(url, headers=auth).status_code == 204
    assert client.get(url, headers=auth).status_code == 404

    used = client.get("/api/shipments", headers=auth).json()[0]["product_id"]
    assert client.delete(f"/api/products/{used}", headers=auth).status_code == 409


def test_device_crud_returns_ingest_key(client, database):
    auth = headers(client)
    form = {"device_id": "KRIO-0101", "label": "Boks C-01", "link_type": "cellular"}

    assert client.post("/api/devices", json=dict(form, link_type="lora"), headers=auth).status_code == 422
    assert client.post("/api/devices", json=dict(form, device_id="bad id"), headers=auth).status_code == 422
    assert client.post("/api/devices", json=form, headers=headers(client, "viewer@demo.com")).status_code == 403
    created = client.post("/api/devices", json=form, headers=auth)
    assert created.status_code == 201
    device = created.json()
    assert device["device_key"] == device_key(DEVICE_SECRET, "KRIO-0101")
    assert client.post("/api/devices", json=form, headers=auth).status_code == 409

    # The returned key lets the new device send telemetry right away.
    payload = build_payload(DeviceConfig("KRIO-0101"), datetime.now(timezone.utc), 1, 3.0)
    assert client.post("/api/ingest", json=payload, headers={"X-Device-Key": device["device_key"]}).status_code == 201

    url = f"/api/devices/{device['id']}"
    lora = dict(form, link_type="lora", static_lat=-7.8, static_lon=110.4, label="Gudang C")
    updated = client.put(url, json=lora, headers=auth)
    assert updated.status_code == 200 and updated.json()["label"] == "Gudang C"
    assert client.put(url, json=dict(form, device_id="KRIO-0001"), headers=auth).status_code == 409
    assert client.put(url, json=form, headers=headers(client, "other@test.local")).status_code == 404
    assert client.delete(url, headers=auth).status_code == 409  # it already sent a reading

    spare = client.post("/api/devices", json=dict(form, device_id="KRIO-0102"), headers=auth).json()
    assert client.delete(f"/api/devices/{spare['id']}", headers=auth).status_code == 204


def test_shipment_start_complete_and_abort(client, database):
    auth = headers(client)
    other = headers(client, "other@test.local")
    active = next(s for s in client.get("/api/shipments", headers=auth).json() if s["status"] == "active")
    form = {"device_id": active["device_id"], "product_id": active["product_id"],
            "origin": "Gudang Muara Baru", "destination": "Pasar Senen", "handler_name": "  Pak Joko  "}

    assert client.post("/api/shipments", json=form, headers=auth).status_code == 409
    assert client.post("/api/shipments", json=form, headers=other).status_code == 404
    assert client.patch(f"/api/shipments/{active['id']}/complete", headers=other).status_code == 404

    done = client.patch(f"/api/shipments/{active['id']}/complete", headers=auth)
    assert done.status_code == 200
    assert done.json()["status"] == "completed" and done.json()["ended_at"] is not None
    assert client.patch(f"/api/shipments/{active['id']}/abort", headers=auth).status_code == 409

    started = client.post("/api/shipments", json=form, headers=auth)
    assert started.status_code == 201 and started.json()["status"] == "active"
    assert started.json()["handler_name"] == "Pak Joko"
    detail = client.get(f"/api/shipments/{started.json()['id']}", headers=auth)
    assert detail.status_code == 200 and detail.json()["handler_name"] == "Pak Joko"
    aborted = client.patch(f"/api/shipments/{started.json()['id']}/abort", headers=auth)
    assert aborted.json()["status"] == "aborted"


def test_register_creates_owner_in_new_tenant(database):
    with TestClient(app, base_url="https://testserver") as browser:
        form = {"company": "CV Laut Biru", "email": "baru@lautbiru.test", "password": "rahasia-panjang"}
        assert browser.post("/api/auth/register", json=dict(form, password="pendek")).status_code == 422
        assert browser.post("/api/auth/register", json=dict(form, email="admin@demo.com")).status_code == 409
        created = browser.post("/api/auth/register", json=form)
        assert created.status_code == 201
        assert created.json()["user"]["role"] == "owner"
        assert browser.get("/api/auth/me").json()["email"] == "baru@lautbiru.test"
        assert browser.get("/api/devices").json() == []  # new tenant sees nothing from the demo tenant


def test_backlog_report_cache_and_tenant_isolation(client, tmp_path, monkeypatch):
    monkeypatch.setenv("KRIO_DATA_DIR", str(tmp_path))
    auth = headers(client)
    other = headers(client, "other@test.local")
    shipment = client.get("/api/shipments", headers=auth).json()[0]["id"]
    url = f"/api/shipments/{shipment}/report"
    assert client.get(url, headers=other).status_code == 404
    first = client.get(url, headers=auth)
    assert first.status_code == 200, first.text
    assert first.headers["content-type"] == "application/pdf"
    assert first.content.startswith(b"%PDF")
    assert client.get(url, headers=auth).content == first.content
    regenerated = client.get(url, headers=auth, params={"force": "true"})
    assert regenerated.status_code == 200
    assert len(list(tmp_path.rglob("*.pdf"))) == 2


def test_backlog_photos_public_link_expiry_and_retry(client, database, tmp_path, monkeypatch):
    from io import BytesIO

    from PIL import Image

    from services.api import quality

    monkeypatch.setenv("KRIO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(quality, "freshness_model", lambda: None)
    stream = BytesIO()
    Image.new("RGB", (20, 20), "blue").save(stream, "PNG")
    raw = stream.getvalue()
    auth = headers(client)
    other = headers(client, "other@test.local")
    shipment = next(row for row in client.get("/api/shipments", headers=auth).json()
                    if row["status"] == "active")["id"]
    checks = f"/api/shipments/{shipment}/quality-checks"
    links = f"/api/shipments/{shipment}/photo-links"

    assert client.get(checks, headers=other).status_code == 404
    assert client.post(links, headers=other).status_code == 404
    before = client.post(checks, headers={**auth, "Content-Type": "image/png"}, content=raw)
    assert before.status_code == 201, before.text
    assert before.json()["freshness_class"] is None
    photo = f"{checks}/{before.json()['id']}/photo"
    assert client.get(photo, headers=other).status_code == 404
    assert client.get(photo, headers=auth).content.startswith(b"\xff\xd8")

    token = client.post(links, headers=auth).json()["token"]
    public = f"/api/public/photo-links/{token}"
    assert set(client.get(public).json()) == {"expires_at"}
    assert client.post(public + "/upload", headers={"Content-Type": "image/png"}, content=b"invalid").status_code == 422
    assert client.post(public + "/upload", headers={"Content-Type": "image/png"}, content=raw).status_code == 204
    assert client.post(public + "/upload", headers={"Content-Type": "image/png"}, content=raw).status_code == 404
    assert client.get(public).status_code == 404

    from concurrent.futures import ThreadPoolExecutor

    concurrent_token = client.post(links, headers=auth).json()["token"]
    concurrent_path = f"/api/public/photo-links/{concurrent_token}/upload"

    def attempt(_):
        return client.post(concurrent_path, headers={"Content-Type": "image/png"}, content=raw).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, range(2))) == [204, 404]

    observed = client.get(checks, headers=auth).json()
    assert [row["stage"] for row in observed] == ["before", "after", "after"]
    older = client.post(links, headers=auth).json()["token"]
    with database, database.cursor() as cur:
        cur.execute("UPDATE shipment_photo_links SET created_at = now() - interval '2 days', "
                    "expires_at = now() - interval '1 day' WHERE token = %s", (quality.token_key(older),))
    assert client.get(f"/api/public/photo-links/{older}").status_code == 404


def test_freshness_model_loads_only_the_file_named_by_the_model_card(client, tmp_path, monkeypatch):
    import hashlib
    import json
    from io import BytesIO

    import numpy as np
    import onnxruntime
    from PIL import Image

    from services.api import quality

    class FakeSession:
        def __init__(self, path, providers=None):
            self.path = path

        def get_inputs(self):
            return [type("Input", (), {"name": "image"})()]

        def run(self, outputs, feed):
            assert feed["image"].shape == (1, 3, 224, 224)
            return [np.array([[0.9]], dtype=np.float32)]

    onnx = tmp_path / "models/cv-eye-v4.onnx"
    card = tmp_path / "card.json"
    monkeypatch.setenv("KRIO_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("KRIO_FRESHNESS_MODEL", raising=False)
    monkeypatch.setattr(quality, "MODEL_CARD", card)
    monkeypatch.setattr(onnxruntime, "InferenceSession", FakeSession)

    def load():
        quality._load_freshness_model.cache_clear()
        return quality.freshness_model()

    # Health is observational, even while startup is still loading.
    monkeypatch.setattr(quality, "FRESHNESS_STATE", "loading", raising=False)
    details = {"model_version": "cv-eye-v4", "model_file": onnx.name, "status": "dipakai"}

    def forbidden_load():
        pytest.fail("Health must not load the model")
    with monkeypatch.context() as check:
        check.setattr(quality, "freshness_model", forbidden_load)
        assert client.get("/api/health").json() == {"status": "ok", "models": {"freshness": "loading"}}

    try:
        card.write_text(json.dumps({**details, "onnx_sha256": "0" * 64}))
        assert load() is None  # file missing: photos are stored without a class
        assert client.get("/api/health").json()["models"]["freshness"] == "unavailable"
        onnx.parent.mkdir()
        onnx.write_bytes(b"model bytes")
        assert load() is None  # hash differs from the card
        assert client.get("/api/health").json()["models"]["freshness"] == "unavailable"
        card.write_text(json.dumps({**details, "onnx_sha256": hashlib.sha256(b"model bytes").hexdigest()}))
        model = load()
        assert model is not None and model.session.path == str(onnx)
        assert client.get("/api/health").json() == {"status": "ok", "models": {"freshness": "loaded"}}

        stream = BytesIO()
        Image.new("RGB", (64, 64), "gray").save(stream, "PNG")
        auth = headers(client)
        shipment = next(row for row in client.get("/api/shipments", headers=auth).json()
                        if row["status"] == "active")["id"]
        check = client.post(f"/api/shipments/{shipment}/quality-checks",
                            headers={**auth, "Content-Type": "image/png"}, content=stream.getvalue())
        assert check.status_code == 201, check.text
        body = check.json()
        assert (body["freshness_class"], body["confidence"], body["low_confidence"], body["model_version"]) == (
            "tidak_segar", 0.9, False, "cv-eye-v4")
    finally:
        quality._load_freshness_model.cache_clear()


def test_backlog_api_error_shape(client):
    unauthorized = client.get("/api/auth/me")
    assert unauthorized.status_code == 401
    assert unauthorized.headers["WWW-Authenticate"] == "Bearer"
    assert set(unauthorized.json()["error"]) == {"code", "message"}
    invalid = client.post("/api/auth/login", json={})
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "password" in invalid.json()["error"]["message"]


def test_backlog_packet_loss_tracks_wrap_and_late_readings(client, database):
    from services.api.packet_loss import missing_packets

    assert missing_packets(10, 12, 1, "cellular") == 1
    assert missing_packets(10, 10000, 1, "cellular") == 9989
    assert missing_packets(65535, 0, 1, "lora") == 0
    assert missing_packets(65534, 1, 2, "lora") == 1

    with database, database.cursor() as cur:
        cur.execute("""INSERT INTO devices (tenant_id, device_id, label, link_type)
                       VALUES (%s, 'KRIO-LOSS-TEST', 'Loss test', 'cellular') RETURNING id""",
                    (seed_id("tenant"),))
        device_id = cur.fetchone()[0]
    auth = headers(client)
    code = "KRIO-LOSS-TEST"
    start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=1)

    def ingest(offset, seq, buffered=False):
        message = build_payload(DeviceConfig(code), start + timedelta(seconds=offset), seq, 2.0,
                                buffered=buffered)
        assert client.post("/api/ingest", headers=device_headers(code), json=message).status_code == 201

    ingest(0, 1)
    ingest(3, 4)
    day = (start + timedelta(seconds=3)).date().isoformat()
    url = f"/api/devices/{device_id}/packet-loss"
    assert client.get(url, headers=auth, params={"day": day}).json()["missing_packets"] == 2
    ingest(1, 2, buffered=True)
    assert client.get(url, headers=auth, params={"day": day}).json()["missing_packets"] == 1
    history = client.get("/api/readings", headers=auth, params={"device_id": device_id}).json()
    assert any(row["buffered"] for row in history)


def test_backlog_smtp_uses_tenant_recipients_and_cooldown(database, monkeypatch):
    from services.api import alert_email

    sent = []

    class SMTP:
        def __init__(self, host, port, timeout):
            assert (host, port, timeout) == ("smtp.test", 587, 5)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def starttls(self, context):
            assert context

        def send_message(self, message, to_addrs):
            sent.append((message, to_addrs))
            return {}

    monkeypatch.setattr(alert_email.smtplib, "SMTP", SMTP)
    monkeypatch.setenv("KRIO_SMTP_HOST", "smtp.test")
    monkeypatch.setenv("KRIO_SMTP_PORT", "587")
    monkeypatch.setenv("KRIO_SMTP_FROM", "krio@test.local")
    monkeypatch.delenv("KRIO_SMTP_USERNAME", raising=False)
    with database, database.cursor() as cur:
        cur.execute("UPDATE alerts SET email_pending_at = NULL")
        cur.execute("""INSERT INTO devices (tenant_id, device_id, label, link_type)
                       VALUES (%s, 'KRIO-EMAIL-TEST', 'Email test', 'cellular') RETURNING id""",
                    (seed_id("tenant"),))
        device = cur.fetchone()[0]

    def alert():
        with database, database.cursor() as cur:
            cur.execute("""
                INSERT INTO alerts (tenant_id, device_id, kind, severity, raised_at, message)
                VALUES (%s, %s, 'DEVICE_OFFLINE', 'warning', now(), 'Perangkat offline')
                """, (seed_id("tenant"), device))

    alert()
    alert_email.send_pending()
    alert()
    alert_email.send_pending()
    assert len(sent) == 1
    email, recipients = sent[0]
    assert set(recipients) == {"admin@demo.com", "operator@demo.com"}
    assert f"/devices/?id={device}" in email.get_content()


def test_team_user_management(client, database):
    owner_h = headers(client, "admin@demo.com")
    admin_h = headers(client, "operator@demo.com")
    viewer_h = headers(client, "viewer@demo.com")
    other_h = headers(client, "other@test.local")

    # Viewer cannot read or write; admin can read only; owner can read & write.
    assert client.get("/api/users").status_code == 401
    assert client.get("/api/users", headers=viewer_h).status_code == 403
    team = client.get("/api/users", headers=owner_h)
    assert team.status_code == 200
    rows = team.json()
    assert {row["email"] for row in rows} == {
        "admin@demo.com", "operator@demo.com", "viewer@demo.com",
    }
    assert [row["created_at"] for row in rows] == sorted(row["created_at"] for row in rows)
    assert client.get("/api/users", headers=admin_h).json() == rows

    # Tenant isolation on GET: other tenant only sees its own owner.
    other_team = client.get("/api/users", headers=other_h).json()
    assert [row["email"] for row in other_team] == ["other@test.local"]
    other_user_id = other_team[0]["id"]

    # Admin and viewer cannot create users.
    payload = {"email": "rina.gudang@demo.com", "role": "admin", "password": "PasswordAman1"}
    for non_owner in (admin_h, viewer_h):
        resp = client.post("/api/users", headers=non_owner, json=payload)
        assert resp.status_code == 403
        assert resp.json()["error"]["message"] == "Only the owner can manage users"

    # Validation checks: owner role disallowed, short password, >72 byte password, invalid email.
    assert client.post("/api/users", headers=owner_h, json={**payload, "role": "owner"}).status_code == 422
    assert client.post("/api/users", headers=owner_h, json={**payload, "password": "short"}).status_code == 422
    assert client.post("/api/users", headers=owner_h, json={**payload, "password": "é" * 40}).status_code == 422
    assert client.post("/api/users", headers=owner_h, json={**payload, "email": "bukan-email"}).status_code == 422

    # Global duplicate email (same tenant & other tenant) rejected with 409.
    assert client.post("/api/users", headers=owner_h, json={**payload, "email": "ADMIN@demo.com"}).status_code == 409
    assert client.post("/api/users", headers=owner_h, json={**payload, "email": "other@test.local"}).status_code == 409

    # Create admin and viewer accounts.
    created_admin = client.post("/api/users", headers=owner_h, json=payload)
    assert created_admin.status_code == 201
    new_admin = created_admin.json()
    assert new_admin["email"] == "rina.gudang@demo.com"
    assert new_admin["role"] == "admin"

    created_viewer = client.post(
        "/api/users",
        headers=owner_h,
        json={"email": "pantau.baru@demo.com", "role": "viewer", "password": "PasswordViewer1"},
    )
    assert created_viewer.status_code == 201
    new_viewer = created_viewer.json()

    # Created admin can log in, create a product, list users, but not mutate users.
    new_admin_login = login(client, "rina.gudang@demo.com", "PasswordAman1")
    assert new_admin_login.status_code == 200
    client.cookies.clear()
    new_admin_h = {"Authorization": f"Bearer {new_admin_login.json()['access_token']}"}
    prod = client.post(
        "/api/products",
        headers=new_admin_h,
        json={"name": "Ikan Cakalang Uji", "temp_min_c": 0, "temp_max_c": 4, "shelf_life_ref_h": 180},
    )
    assert prod.status_code == 201
    assert client.delete(f"/api/products/{prod.json()['id']}", headers=new_admin_h).status_code == 204
    assert client.get("/api/users", headers=new_admin_h).status_code == 200
    assert client.patch(f"/api/users/{new_viewer['id']}", headers=new_admin_h, json={"role": "admin"}).status_code == 403
    assert client.post(f"/api/users/{new_viewer['id']}/password", headers=new_admin_h, json={"password": "PasswordBaru2"}).status_code == 403
    assert client.delete(f"/api/users/{new_viewer['id']}", headers=new_admin_h).status_code == 403

    # Created viewer can read devices, cannot write products, cannot read /api/users.
    new_viewer_login = login(client, "pantau.baru@demo.com", "PasswordViewer1")
    assert new_viewer_login.status_code == 200
    client.cookies.clear()
    new_viewer_h = {"Authorization": f"Bearer {new_viewer_login.json()['access_token']}"}
    assert client.get("/api/devices", headers=new_viewer_h).status_code == 200
    assert client.post(
        "/api/products",
        headers=new_viewer_h,
        json={"name": "Ditolak", "temp_min_c": 0, "temp_max_c": 4, "shelf_life_ref_h": 120},
    ).status_code == 403
    assert client.get("/api/users", headers=new_viewer_h).status_code == 403

    # Owner protection: cannot change owner role, reset own password here, or delete self.
    owner_id = seed_id("admin")
    assert client.patch(f"/api/users/{owner_id}", headers=owner_h, json={"role": "admin"}).status_code == 409
    assert client.patch(f"/api/users/{new_admin['id']}", headers=owner_h, json={"role": "owner"}).status_code == 422
    assert client.post(f"/api/users/{owner_id}/password", headers=owner_h, json={"password": "PasswordBaru9"}).status_code == 422
    assert client.delete(f"/api/users/{owner_id}", headers=owner_h).status_code == 409

    # Cross-tenant protection returns 404.
    assert client.patch(f"/api/users/{other_user_id}", headers=owner_h, json={"role": "viewer"}).status_code == 404
    assert client.post(f"/api/users/{other_user_id}/password", headers=owner_h, json={"password": "PasswordBaru9"}).status_code == 404
    assert client.delete(f"/api/users/{other_user_id}", headers=owner_h).status_code == 404
    assert client.patch(f"/api/users/{new_admin['id']}", headers=other_h, json={"role": "viewer"}).status_code == 404
    assert client.delete(f"/api/users/{new_admin['id']}", headers=other_h).status_code == 404

    # Change role admin -> viewer -> admin.
    demoted = client.patch(f"/api/users/{new_admin['id']}", headers=owner_h, json={"role": "viewer"})
    assert demoted.status_code == 200
    assert demoted.json()["role"] == "viewer"
    assert client.get("/api/users", headers=new_admin_h).status_code == 403
    promoted = client.patch(f"/api/users/{new_admin['id']}", headers=owner_h, json={"role": "admin"})
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "admin"

    # Reset member password: old password fails, new password succeeds.
    assert client.post(f"/api/users/{new_admin['id']}/password", headers=owner_h, json={"password": "short"}).status_code == 422
    reset = client.post(f"/api/users/{new_admin['id']}/password", headers=owner_h, json={"password": "SandiBaru2026"})
    assert reset.status_code == 204
    assert login(client, "rina.gudang@demo.com", "PasswordAman1").status_code == 401
    assert login(client, "rina.gudang@demo.com", "SandiBaru2026").status_code == 200
    client.cookies.clear()

    # Deleting a user who acknowledged an alert sets alerts.acked_by = NULL and succeeds (204).
    with database, database.cursor() as cur:
        cur.execute(
            """
            INSERT INTO alerts (tenant_id, device_id, kind, severity, raised_at, resolved_at, acked_by, message)
            VALUES (%s, %s, 'DEVICE_OFFLINE', 'warning', now(), now(), %s, 'Uji hapus acked_by')
            RETURNING id
            """,
            (seed_id("tenant"), seed_id("KRIO-0001"), new_admin["id"]),
        )
        alert_id = cur.fetchone()[0]
    assert client.delete(f"/api/users/{new_admin['id']}", headers=owner_h).status_code == 204
    with database, database.cursor() as cur:
        cur.execute("SELECT acked_by FROM alerts WHERE id = %s", (alert_id,))
        assert cur.fetchone()[0] is None
    # Deleted user can no longer log in or use an existing token.
    assert login(client, "rina.gudang@demo.com", "SandiBaru2026").status_code == 401
    assert client.get("/api/auth/me", headers=new_admin_h).status_code == 401

    # Deleting a user referenced by non-nullable shipment_photo_links.created_by returns 409.
    with database, database.cursor() as cur:
        cur.execute(
            """
            INSERT INTO shipment_photo_links (tenant_id, shipment_id, token, created_by)
            VALUES (%s, %s, %s, %s)
            RETURNING id
            """,
            (seed_id("tenant"), seed_id("active-shipment"), f"audit-link-{uuid.uuid4().hex}", new_viewer["id"]),
        )
        link_id = cur.fetchone()[0]
    blocked = client.delete(f"/api/users/{new_viewer['id']}", headers=owner_h)
    assert blocked.status_code == 409
    with database, database.cursor() as cur:
        cur.execute("DELETE FROM shipment_photo_links WHERE id = %s", (link_id,))
    assert client.delete(f"/api/users/{new_viewer['id']}", headers=owner_h).status_code == 204



def test_shipment_backfill_cursor_and_finishing(client, database):
    auth = headers(client)
    other = headers(client, "other@test.local")
    device = client.post("/api/devices", headers=auth, json={
        "device_id": "KRIO-BACKFILL", "label": "Boks backfill", "link_type": "cellular",
    }).json()
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    now -= timedelta(minutes=now.minute % 5)
    for i, minutes in enumerate((20, 15, 10, 5), 1):
        payload = build_payload(DeviceConfig(device["device_id"]), now - timedelta(minutes=minutes), i, 2.0)
        assert client.post("/api/ingest", json=payload, headers=device_headers(device["device_id"])).status_code == 201
    form = {
        "device_id": device["id"], "product_id": client.get("/api/products", headers=auth).json()[0]["id"],
        "origin": "Asal", "destination": "Tujuan", "started_at": (now - timedelta(minutes=15)).isoformat(),
        "origin_lat": -7.0, "origin_lon": 110.0, "destination_lat": -8.0,
        "destination_lon": 110.2, "route_distance_km": 113.0,
    }
    for invalid in (
        {"route_distance_km": 20001}, {"origin_lat": 91}, {"destination_lon": 181},
        {"started_at": (datetime.now(timezone.utc) + timedelta(minutes=3)).isoformat()},
        {"started_at": (now - timedelta(days=31)).isoformat()},
    ):
        assert client.post("/api/shipments", json=form | invalid, headers=auth).status_code == 422

    created = client.post("/api/shipments", json=form, headers=auth)
    assert created.status_code == 201, created.text
    shipment_id = created.json()["id"]
    url = f"/api/shipments/{shipment_id}"
    assert client.get(url, headers=headers(client, "operator@demo.com")).json()["route_distance_km"] == 113.0
    with database, database.cursor() as cur:
        cur.execute("SELECT shipment_id FROM readings WHERE device_id = %s ORDER BY ts", (device["id"],))
        assert cur.fetchall() == [(None,), (shipment_id,), (shipment_id,), (shipment_id,)]
        cur.execute("UPDATE readings SET simulated = true, buffered = true WHERE device_id = %s AND ts = %s",
                    (device["id"], now - timedelta(minutes=15)))

    for suffix in ("readings", "forecast"):
        assert client.get(f"{url}/{suffix}", headers=other).status_code == 404
    assert client.patch(url, json={"status": "completed"}, headers=other).status_code == 404

    query = {"limit": 2, "bucket": "5m", "from": (now - timedelta(hours=1)).isoformat()}
    first = client.get(f"{url}/readings", params=query, headers=auth).json()
    second = client.get(f"{url}/readings", params=query | {"cursor": first["next_cursor"]}, headers=auth).json()
    assert len(first["items"]) == 2 and len(second["items"]) == 1
    first_reading = first["items"][0]
    assert first_reading | {"ts": datetime.fromisoformat(first_reading["ts"])} == {
        "ts": datetime.fromisoformat(form["started_at"]), "temp_c": 2.0, "count": 1,
        "buffered": True, "simulated": True,
    }
    assert datetime.fromisoformat(first["items"][-1]["ts"]) < datetime.fromisoformat(second["items"][0]["ts"])
    assert second["next_cursor"] is None
    assert client.get(f"{url}/readings", headers=auth, params={"cursor": "!"}).status_code == 422
    assert client.get(f"{url}/readings", headers=auth, params={
        "from": (now - timedelta(days=32)).isoformat(), "to": now.isoformat(),
    }).status_code == 422

    assert client.get(f"{url}/forecast", headers=auth).json() == {"issued_at": None, "items": [], "stale": True}
    with database, database.cursor() as cur:
        cur.execute("""
            INSERT INTO forecasts (device_id, issued_at, horizon_min, target_ts, predicted_c, model_version)
            SELECT %s, %s, 30, %s, 3.25, 'test'
            """, (device["id"], now - timedelta(minutes=35), now - timedelta(minutes=5)))
    assert client.get(f"{url}/forecast", headers=auth).json()["stale"] is True
    with database, database.cursor() as cur:
        cur.execute("UPDATE forecasts SET issued_at = %s, target_ts = %s WHERE device_id = %s",
                    (now, now + timedelta(minutes=30), device["id"]))
    forecast = client.get(f"{url}/forecast", headers=auth).json()
    assert forecast["stale"] is False and forecast["items"][0]["predicted_c"] == 3.25

    for ended in (now - timedelta(minutes=16), datetime.now(timezone.utc) + timedelta(minutes=3)):
        assert client.patch(url, json={"status": "completed", "ended_at": ended.isoformat()},
                            headers=auth).status_code == 422
    ended = now - timedelta(minutes=8)
    done = client.patch(url, json={"status": "completed", "ended_at": ended.isoformat()}, headers=auth)
    assert done.status_code == 200, done.text
    assert datetime.fromisoformat(done.json()["ended_at"]) == ended
    assert client.patch(url, json={"status": "aborted"}, headers=auth).status_code == 409
    assert len(client.get(f"{url}/readings", headers=auth).json()["items"]) == 2
    overlap = client.post("/api/shipments", json=form, headers=auth)
    assert overlap.status_code == 409
    assert overlap.json()["error"]["message"] == "Shipment overlaps another shipment on this device"


def test_shipment_starts_are_serialized_per_device(client):
    from concurrent.futures import ThreadPoolExecutor

    auth = headers(client)
    device = client.post("/api/devices", headers=auth, json={
        "device_id": "KRIO-RACE", "label": "Boks paralel", "link_type": "cellular",
    }).json()
    form = {"device_id": device["id"], "product_id": client.get("/api/products", headers=auth).json()[0]["id"],
            "origin": "Asal", "destination": "Tujuan",
            "started_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()}
    barrier = threading.Barrier(2)

    def start():
        barrier.wait(timeout=5)
        return client.post("/api/shipments", headers=auth, json=form)

    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [pool.submit(start) for _ in range(2)]
        responses = sorted([request.result() for request in requests], key=lambda res: res.status_code)
    assert [res.status_code for res in responses] == [201, 409]
    assert responses[1].json()["error"]["message"] == "Shipment overlaps another shipment on this device"


def test_patch_device_and_reveal_key(client, caplog):
    owner = headers(client)
    admin = headers(client, "operator@demo.com")
    other = headers(client, "other@test.local")
    viewer = headers(client, "viewer@demo.com")
    device = client.post("/api/devices", headers=owner, json={
        "device_id": "KRIO-LORA-PATCH", "label": "Boks LoRa", "link_type": "lora",
        "static_lat": -7, "static_lon": 110,
    }).json()
    url = f"/api/devices/{device['id']}"
    for invalid in ({"static_lat": None}, {"static_lon": 181}, {"device_id": "changed"}, {"link_type": "cellular"}):
        assert client.patch(url, headers=owner, json=invalid).status_code == 422
    patched = client.patch(url, headers=admin, json={"label": "Gudang", "static_lat": -8})
    assert patched.status_code == 200
    assert (patched.json()["label"], patched.json()["lat"], patched.json()["lon"]) == ("Gudang", -8, 110)
    assert client.patch(url, headers=viewer, json={"label": "Gudang"}).status_code == 403
    assert client.patch(url, headers=other, json={"label": "Gudang"}).status_code == 404
    assert client.get(f"{url}/key", headers=viewer).status_code == 403
    assert client.get(f"{url}/key", headers=other).status_code == 404
    with caplog.at_level("INFO", logger="services.api.manage"):
        for auth in (owner, admin):
            key = client.get(f"{url}/key", headers=auth)
            assert key.json() == {"device_id": device["device_id"], "device_key": device["device_key"]}
            assert key.headers["cache-control"] == "private, no-store"
    assert caplog.text.count(device["device_id"]) == 2
    assert device["device_key"] not in caplog.text


def test_geocode_auth_cache_rate_limits_and_failure(client, database, monkeypatch):
    from services.api import geocode

    auth = headers(client)
    viewer = headers(client, "viewer@demo.com")
    queries = []

    def upstream(path, params):
        queries.append((path, params))
        if params.get("q") == "broken upstream":
            raise TimeoutError
        return [] if path == "search" else {"display_name": "Indonesia"}

    monkeypatch.setattr(geocode, "_fetch", upstream)
    timestamp = [geocode.monotonic()]
    monkeypatch.setattr(geocode, "monotonic", lambda: timestamp[0])
    monkeypatch.setattr(geocode, "sleep", lambda duration: None)
    search = "/api/geocode/search"
    reverse = "/api/geocode/reverse"
    assert client.get(search, params={"q": "Jakarta"}).status_code == 401
    assert client.get(search, params={"q": "Jo"}, headers=auth).status_code == 422
    assert client.get(reverse, params={"lat": 99, "lon": 110}, headers=auth).status_code == 422
    assert client.get(search, params={"q": " Jakarta "}, headers=auth).json() == []
    assert client.get(search, params={"q": "JAKARTA"}, headers=viewer).json() == []
    assert len(queries) == 1
    with database.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(%s)", (geocode.UPSTREAM_LOCK,))
        assert client.get(reverse, params={"lat": -7, "lon": 110}, headers=viewer).status_code == 429
    database.rollback()
    assert client.get(reverse, params={"lat": -7, "lon": 110}, headers=viewer).json()["display_name"] == "Indonesia"
    for _ in range(9):
        assert client.get(search, params={"q": "Jakarta"}, headers=auth).status_code == 200
    assert client.get(search, params={"q": "Jakarta"}, headers=auth).status_code == 429
    timestamp[0] += 61
    assert client.get(search, params={"q": "Broken upstream"}, headers=auth).status_code == 502
    timestamp[0] += 24 * 60 * 60
    assert client.get(search, params={"q": "Jakarta"}, headers=auth).status_code == 200
    assert len(queries) == 4


def test_compliance_pdf_sections_and_invalidation(client, database, tmp_path, monkeypatch):
    from io import BytesIO

    from PIL import Image
    from pypdf import PdfReader

    from services.api import quality

    monkeypatch.setenv("KRIO_DATA_DIR", str(tmp_path))
    auth = headers(client)
    viewer = headers(client, "viewer@demo.com")
    other = headers(client, "other@test.local")
    device = client.post("/api/devices", headers=auth, json={
        "device_id": "KRIO-PDF", "label": "Boks laporan", "link_type": "cellular",
    }).json()
    now = datetime.now(timezone.utc).replace(microsecond=0)
    shipment = client.post("/api/shipments", headers=auth, json={
        "device_id": device["id"], "product_id": client.get("/api/products", headers=auth).json()[0]["id"],
        "origin": "Gudang & es", "destination": "Pasar", "handler_name": "Pak Joko",
        "started_at": (now - timedelta(minutes=30)).isoformat(), "route_distance_km": 90,
    }).json()
    detail = f"/api/shipments/{shipment['id']}"
    report_url = detail + "/report"
    for seq, minutes, temp in ((1, 30, 2), (2, 25, 5), (4, 5, 3)):
        payload = build_payload(DeviceConfig(device["device_id"]), now - timedelta(minutes=minutes), seq, temp)
        assert client.post("/api/ingest", json=payload, headers=device_headers(device["device_id"])).status_code == 201
    with database, database.cursor() as cur:
        cur.execute("UPDATE readings SET buffered = true WHERE device_id = %s AND seq = 2", (device["id"],))
        cur.execute("UPDATE readings SET simulated = true WHERE device_id = %s AND seq = 4", (device["id"],))
        issued = now - timedelta(minutes=5)
        cur.execute("""
            INSERT INTO forecasts (device_id, issued_at, horizon_min, target_ts, predicted_c, model_version)
            VALUES (%s, %s, 60, %s, 3.5, 'internal-model')
            """, (device["id"], issued, issued + timedelta(hours=1)))
        cur.execute("""
            INSERT INTO alerts (tenant_id, device_id, shipment_id, kind, severity, raised_at,
                                resolved_at, acked_by, message, email_pending_at)
            SELECT u.tenant_id, %s::uuid, %s::uuid, 'PREDICTED_EXCURSION', 'warning', %s, %s, u.id, 'internal-model', NULL::timestamptz
            FROM users u WHERE u.email = 'admin@demo.com'
            UNION ALL
            SELECT u.tenant_id, %s::uuid, %s::uuid, 'KEGAGALAN_PENDINGIN', 'critical', %s, NULL, NULL,
                   'kegagalan pendingin terduga internal-model', NULL
            FROM users u WHERE u.email = 'admin@demo.com'
            """, (device["id"], shipment["id"], now, now, device["id"], shipment["id"], now))

    def photo_bytes(color):
        stream = BytesIO()
        Image.new("RGB", (720, 500), color).save(stream, "PNG")
        return stream.getvalue()

    monkeypatch.setattr(quality, "freshness_model", lambda: None)
    before = client.post(detail + "/quality-checks", headers={**auth, "Content-Type": "image/png"},
                         content=photo_bytes("blue"))
    assert before.status_code == 201
    token = client.post(detail + "/photo-links", headers=auth).json()["token"]
    assert client.post(f"/api/public/photo-links/{token}/upload", headers={"Content-Type": "image/png"},
                       content=photo_bytes("green")).status_code == 204
    with database, database.cursor() as cur:
        cur.execute("""
            UPDATE fish_quality_checks SET freshness_class = 'tidak_segar', confidence = 0.93,
                model_version = 'internal-model', low_confidence = false
            WHERE shipment_id = %s AND stage = 'after'
            """, (shipment["id"],))

    assert client.get(report_url, headers=other).status_code == 404
    first = client.get(report_url, headers=viewer)
    assert first.status_code == 200, first.text
    assert f"krio-{shipment['id']}-sementara.pdf" in first.headers["content-disposition"]
    pdf = PdfReader(BytesIO(first.content))
    body = " ".join(" ".join(page.extract_text() for page in pdf.pages).split())
    for expected in (
        "Laporan Compliance KRIO", "(Sementara, pengiriman masih berjalan)", "Boks laporan (KRIO-PDF, Seluler)",
        "Pak Joko", "Gudang & es", "Pasar (90 km)", "Masih berjalan", "WIB", "Ringkasan Suhu",
        "Rata-rata", "MKT", "Durasi total", "Jumlah pembacaan", "Durasi di luar rentang", "Paket hilang",
        "Data hasil sinkronisasi", "Tidak ada data", "Waktu (UTC)", "Pelanggaran Ambang Suhu",
        "Daftar Kejadian", "Suhu diperkirakan melewati batas", "Pendingin diduga bermasalah", "admin@demo.com",
        "Umur Simpan", "belum dikalibrasi lokal", "Pemeriksaan Visual", "Tautan sopir",
        "Penilaian visual tidak aktif", "Tidak segar", "93%", "belum divalidasi uji organoleptik",
        "Hasil visual tidak sejalan", "Laporan ini memuat pembacaan simulasi",
    ):
        assert expected in body, expected
    assert "internal-model" not in body
    assert "Jumlah pembacaan 3" in body
    assert "Data hasil sinkronisasi 33.3%" in body
    assert "Proyeksi 60 menit" in body
    images = [img for page in pdf.pages for img in page.images]
    assert len(images) == 2
    assert all(max(img.image.size) == 600 for img in images)

    # An active report can reuse a recent result after observations change.
    with database, database.cursor() as cur:
        cur.execute("UPDATE readings SET simulated = false WHERE device_id = %s", (device["id"],))
    assert client.get(report_url, headers=auth).content == first.content
    assert client.patch(detail, headers=auth, json={"status": "completed"}).status_code == 200
    final = client.get(report_url, headers=auth)
    assert f"krio-{shipment['id']}.pdf" in final.headers["content-disposition"]
    assert final.content != first.content
    final_body = "\n".join(page.extract_text() for page in PdfReader(BytesIO(final.content)).pages)
    assert "Masih berjalan" not in final_body
    assert "Laporan ini memuat pembacaan simulasi" not in final_body
    assert client.get(report_url, headers=auth).content == final.content

    # Old rows without a fingerprint are refreshed even if the file still exists.
    with database, database.cursor() as cur:
        cur.execute("UPDATE reports SET fingerprint = NULL WHERE shipment_id = %s", (shipment["id"],))
    assert client.get(report_url, headers=auth).status_code == 200
    with database, database.cursor() as cur:
        cur.execute("SELECT fingerprint FROM reports WHERE shipment_id = %s ORDER BY generated_at DESC LIMIT 1",
                    (shipment["id"],))
        assert len(cur.fetchone()[0]) == 64

    # A missing image should leave a readable record.
    for path in tmp_path.rglob("*.jpg"):
        path.unlink()
    missing = client.get(report_url, headers=auth, params={"force": "true"})
    missing_body = "\n".join(page.extract_text() for page in PdfReader(BytesIO(missing.content)).pages)
    assert "Foto tidak ditemukan di penyimpanan" in missing_body


def test_pdf_discrepancy_matches_frontend_thresholds():
    import re
    from pathlib import Path

    from services.api.discrepancy import (
        discrepancy_note, visual_bad_min_remaining_pct, visual_good_max_remaining_pct,
    )

    ts = (Path(__file__).resolve().parents[1] / "apps/web/lib/freshness.ts").read_text()
    for field, value in (("visualBadMinRemainingPct", visual_bad_min_remaining_pct),
                         ("visualGoodMaxRemainingPct", visual_good_max_remaining_pct)):
        assert int(re.search(rf"\b{field}:\s*(\d+)", ts).group(1)) == value
    assert discrepancy_note(None, True, 95) is None
    assert discrepancy_note("tidak_segar", True, None).startswith("Hasil visual berkeyakinan rendah")
    assert discrepancy_note("tidak_segar", False, 75).startswith("Hasil visual tidak sejalan")
    assert discrepancy_note("tidak_segar", False, 74.99) is None
    assert discrepancy_note("segar", False, 40) is None
    assert discrepancy_note("sangat_segar", False, 39.99).startswith("Estimasi suhu")
    assert discrepancy_note("unknown", False, 39.99) is None


def test_new_shipment_residual_without_a_worker_local_simulation(client, database):
    """Only the sending worker owns the demo. The scanning worker sees persisted readings."""
    from services.alerting.scanner import scan

    auth = headers(client)
    device = client.post("/api/devices", headers=auth, json={
        "device_id": "KRIO-RESIDUAL", "label": "Boks baru", "link_type": "cellular",
    }).json()
    now = datetime.now(timezone.utc).replace(microsecond=0)
    started = now - timedelta(minutes=15)
    shipment = client.post("/api/shipments", headers=auth, json={
        "device_id": device["id"], "product_id": client.get("/api/products", headers=auth).json()[0]["id"],
        "origin": "Gudang", "destination": "Pasar", "started_at": started.isoformat(),
    }).json()

    for minute in range(0, 76, 5):
        measured = 2.0 if minute <= 30 else 2.0 + (minute - 30) * 0.32
        ts = started + timedelta(minutes=minute / 20)
        with database, database.cursor() as cur:
            cur.execute("""
                INSERT INTO readings (device_id, shipment_id, ts, seq, temp_c, simulated, time_scale)
                VALUES (%s, %s, %s, %s, %s, true, 20)
                """, (device["id"], shipment["id"], ts, minute // 5, measured))
            scan(database, now=ts)

    with database, database.cursor() as cur:
        cur.execute("""
            SELECT min(raised_at) FROM alerts
            WHERE shipment_id = %s AND severity = 'critical' AND message LIKE '%%kegagalan pendingin terduga%%'
            """, (shipment["id"],))
        first = cur.fetchone()[0]
    assert first is not None
    assert (first - started) * 20 < timedelta(minutes=60)


def test_shelf_life_integrates_each_interval_on_its_reading_clock(client, database):
    from services.shelflife.kinetics import KineticParams, accumulate_decay
    from services.shelflife.repository import load_state

    auth = headers(client)
    product = client.get("/api/products", headers=auth).json()[0]
    params = KineticParams.from_product(product)
    start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=20)
    series = [(start + timedelta(minutes=i), temperature) for i, temperature in enumerate([2.0, 2.5, 3.0])]
    states = []
    for scale in (1, 20):
        device = client.post("/api/devices", headers=auth, json={
            "device_id": f"KRIO-LIFESCALE-{scale}", "label": "Boks umur simpan", "link_type": "cellular",
        }).json()
        shipment = client.post("/api/shipments", headers=auth, json={
            "device_id": device["id"], "product_id": product["id"],
            "origin": "Gudang", "destination": "Pasar", "started_at": start.isoformat(),
        }).json()
        with database, database.cursor() as cur:
            for seq, (ts, temp_c) in enumerate(series):
                cur.execute("""
                    INSERT INTO readings (device_id, shipment_id, ts, seq, temp_c, simulated, time_scale)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """, (device["id"], shipment["id"], ts, seq, temp_c, scale != 1, scale))
            cur.execute("SELECT tenant_id FROM shipments WHERE id = %s", (shipment["id"],))
            tenant = cur.fetchone()[0]
            _, state = load_state(cur, shipment["id"], tenant)
            states.append(state)
    real, simulated = states
    assert real.accumulated_decay == accumulate_decay(series, params)
    assert simulated.accumulated_decay == pytest.approx(real.accumulated_decay * 20)
    assert simulated.remaining_pct < real.remaining_pct
    assert simulated.mkt_c == real.mkt_c


def test_simulation_markers_follow_readings_for_alerts_and_shelf_life(client, database):
    auth = headers(client)
    other = headers(client, "other@test.local")
    device = client.post("/api/devices", headers=auth, json={
        "device_id": "KRIO-DEMO-MARKERS", "label": "Boks penanda", "link_type": "cellular",
    }).json()
    start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=30)
    shipment = client.post("/api/shipments", headers=auth, json={
        "device_id": device["id"], "product_id": client.get("/api/products", headers=auth).json()[0]["id"],
        "origin": "Gudang", "destination": "Pasar", "started_at": start.isoformat(),
    }).json()
    shelf_url = f"/api/shipments/{shipment['id']}/shelf-life"
    assert client.get(shelf_url, headers=other).status_code == 404
    assert client.get(shelf_url, headers=auth).json()["has_simulated_readings"] is False

    simulated_at = start + timedelta(minutes=20)
    with database, database.cursor() as cur:
        cur.execute("""
            INSERT INTO readings (device_id, shipment_id, ts, seq, temp_c, simulated, time_scale)
            VALUES (%s, %s, %s, 1, 4.5, true, 20)
            """, (device["id"], shipment["id"], simulated_at))
        for offset, message in ((-2, "Sebelum demo"), (-1, "Jelang demo"), (15, "Saat demo"), (16, "Sesudah demo")):
            cur.execute("""
                INSERT INTO alerts (tenant_id, device_id, shipment_id, kind, severity, raised_at, message, email_pending_at)
                SELECT tenant_id, device_id, id, 'KEGAGALAN_PENDINGIN', 'warning', %s, %s, NULL
                FROM shipments WHERE id = %s
                """, (simulated_at + timedelta(minutes=offset), message, shipment["id"]))
    assert client.get(shelf_url, headers=auth).json()["has_simulated_readings"] is True
    expected = {"Sebelum demo": False, "Jelang demo": True, "Saat demo": True, "Sesudah demo": False}
    alerts = {a["message"]: a for a in client.get("/api/alerts?status=all", headers=auth).json()
              if a["shipment_id"] == shipment["id"] and a["message"] in expected}
    assert {message: a["simulated"] for message, a in alerts.items()} == expected
    ack = client.post(f"/api/alerts/{alerts['Saat demo']['id']}/ack", headers=auth)
    assert ack.status_code == 200 and ack.json()["simulated"] is True
