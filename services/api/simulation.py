"""Run emulator scenarios from the dashboard (issue #110).

A simulation drives the existing emulator engine for one demo device in a
background thread. Telemetry goes through ``POST /api/ingest`` like a real
device, with real wall-clock timestamps. Simulated time runs ``SPEED`` times
faster than real time; while a run is active, device status and the offline
alert rule shorten their silence threshold by the same factor, so the chart,
device status and alerts stay consistent without waiting 10 to 20 real minutes.
"""

from __future__ import annotations

import fcntl
import json
import os
import random
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from time import sleep
from typing import Callable, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services.emulator.fleet import build_fleet
from services.emulator.sinks import HttpSink, Sink

from .auth import Authenticated, Writer
from .db import transaction
from .files import private_path, staged_file

router = APIRouter(prefix="/simulation")

SPEED = 20.0          # simulated seconds per real second
TICK_S = 30.0         # simulated seconds per step
DURATION_S = 3600.0   # one simulated hour, about 3 real minutes
EVENT_START_S = 600.0
FAILURE_AMBIENT_C = 25.0
FAILURE_TIME_CONSTANT_S = 330.0 * 60
OFFLINE_S = 1500.0
# Denser than the field defaults (300 s cellular, 600 s LoRa) so the chart shows
# the shape of each scenario; the offline threshold still follows the link type.
SEND_INTERVAL_S = {"cellular": 120, "lora": 240}

Mode = Literal["normal", "excursion", "door-open", "offline"]
State = Literal["running", "finished", "stopped", "failed"]

EVENT_TEXT = {
    "excursion": "Pendingin berhenti bekerja",
    "door-open": "Pintu boks dibuka selama 5 menit",
    "offline": "Perangkat berhenti mengirim data",
}


# Marks telemetry sent by a dashboard simulation. While a device is being
# simulated, ingest drops telemetry for it that lacks this header, so the
# always-on emulator service does not mix its readings into the scenario.
SOURCE_HEADER = "X-KRIO-Source"
SOURCE_SIMULATION = "simulation"


def ingest_sink() -> Sink:
    return HttpSink(
        os.getenv("KRIO_INGEST_URL", "http://127.0.0.1:8000/api/ingest"),
        os.environ["KRIO_DEVICE_SECRET"],
        headers={SOURCE_HEADER: SOURCE_SIMULATION},
    )


# Replaced in tests so telemetry can go through the in-process test client.
make_sink: Callable[[], Sink] = ingest_sink


class Event(BaseModel):
    sim_s: float
    at: datetime
    text: str


class Simulation(BaseModel):
    id: UUID
    device_id: UUID
    device_code: str
    device_label: str
    mode: Mode
    state: State
    speed: float
    duration_s: float
    sim_elapsed_s: float
    started_at: datetime
    ended_at: datetime | None
    sent: int
    error: str | None
    events: list[Event]


@dataclass
class Run:
    id: UUID
    tenant_id: str
    device_id: str
    device_code: str
    device_label: str
    link: str
    mode: str
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    state: str = "running"
    sim_elapsed_s: float = 0.0
    ended_at: datetime | None = None
    sent: int = 0
    error: str | None = None
    events: list[dict] = field(default_factory=list)
    speed: float = field(default_factory=lambda: SPEED)

    def log(self, text: str) -> None:
        self.events.append({"sim_s": self.sim_elapsed_s, "at": datetime.now(timezone.utc), "text": text})

    def view(self) -> Simulation:
        return Simulation(
            id=self.id, device_id=UUID(self.device_id), device_code=self.device_code,
            device_label=self.device_label, mode=self.mode, state=self.state, speed=self.speed,
            duration_s=DURATION_S, sim_elapsed_s=self.sim_elapsed_s, started_at=self.started_at,
            ended_at=self.ended_at, sent=self.sent, error=self.error, events=list(self.events),
        )


REGISTRY_FILE = "simulations/runs.json"


@contextmanager
def registry(*, update: bool = False):
    """All API workers on the VPS share the private data directory."""
    path = private_path(REGISTRY_FILE)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with private_path("simulations/runs.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX if update else fcntl.LOCK_SH)
        try:
            saved = json.loads(path.read_bytes()) if path.exists() else {}
            runs = dict(saved)
            yield runs
            if update and runs != saved:
                with staged_file(REGISTRY_FILE, json.dumps(runs).encode()):
                    pass
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def running(entry: dict | None) -> bool:
    if entry is None or entry["view"]["state"] != "running":
        return False
    try:
        os.kill(entry["pid"], 0)
    except ProcessLookupError:
        return False
    view = entry["view"]
    deadline = datetime.fromisoformat(view["started_at"]) + timedelta(seconds=view["duration_s"] / view["speed"] + 60)
    return datetime.now(timezone.utc) < deadline


def publish(run: Run) -> bool:
    """Publish the tick or final state and read stop requests from any worker."""
    with registry(update=True) as runs:
        entry = runs.get(run.tenant_id)
        if not entry or entry["view"]["id"] != str(run.id):
            return True
        runs[run.tenant_id] = {**entry, "view": run.view().model_dump(mode="json")}
        return entry["stop_requested"]


def time_scale(device_id: str) -> float:
    """Speed-up factor, queried by device UUID or telemetry device code."""
    with registry() as runs:
        for entry in runs.values():
            view = entry["view"]
            if device_id in (view["device_id"], view["device_code"]) and running(entry):
                return view["speed"]
    return 1.0


def is_simulated(device_code: str) -> bool:
    return time_scale(device_code) > 1.0


def any_running() -> bool:
    with registry() as runs:
        return any(running(entry) for entry in runs.values())


def phase(mode: str, t: float) -> str | None:
    """Name of the event active at simulated second ``t``, for the timeline."""
    if t < EVENT_START_S or mode == "normal":
        return None
    if mode == "excursion":
        return "event"
    if mode == "offline":
        return "event" if t < EVENT_START_S + OFFLINE_S else None
    since = t - EVENT_START_S
    return "event" if since % 1800 < 300 else None


def execute(run: Run, sink: Sink) -> None:
    device = build_fleet(
        specs=[(run.device_code, run.link)], mode=run.mode, seed=random.randrange(1 << 30),
        event_start_s=EVENT_START_S, interval_s=SEND_INTERVAL_S[run.link],
    )[0]
    if run.mode == "excursion":
        device.model.failure_ambient_c = FAILURE_AMBIENT_C
        device.model.failure_tau_s = FAILURE_TIME_CONSTANT_S
    t = 0.0
    previous = None
    stopped = False
    try:
        while t <= DURATION_S:
            stopped = publish(run)
            if stopped:
                break
            run.sim_elapsed_s = t
            current = phase(run.mode, t)
            if current != previous:
                if current:
                    run.log(EVENT_TEXT[run.mode])
                elif previous:
                    run.log("Perangkat kembali mengirim data" if run.mode == "offline"
                            else "Pintu ditutup dan suhu kembali turun")
                previous = current
            device.model.step(t, TICK_S)
            # Anchor the timeline so each payload carries the real current time.
            measured_at = datetime.now(timezone.utc)
            payload = device.sample(t, measured_at - timedelta(seconds=t), OFFLINE_S)
            if payload is not None:
                # An accelerated run can emit multiple samples within one wall-clock second.
                payload["ts"] = measured_at.isoformat(timespec="microseconds").replace("+00:00", "Z")
                sink.send(payload)
                run.sent += 1
            t += TICK_S
            if t <= DURATION_S:
                sleep(TICK_S / run.speed)
        run.state = "stopped" if stopped else "finished"
        run.log("Simulasi dihentikan operator" if stopped else "Simulasi selesai")
    except Exception as exc:  # noqa: BLE001 - surface any failure to the operator
        run.state = "failed"
        run.error = str(exc) or exc.__class__.__name__
        run.log("Simulasi gagal")
    finally:
        run.ended_at = datetime.now(timezone.utc)
        publish(run)
        sink.close()


class StartSimulation(BaseModel):
    device_id: UUID
    mode: Mode


@router.get("")
def current(user: Authenticated) -> Simulation | None:
    with registry() as runs:
        entry = runs.get(str(user.tenant_id))
    if not entry:
        return None
    view = Simulation.model_validate(entry["view"])
    if view.state == "running" and not running(entry):
        return view.model_copy(update={"state": "failed", "error": "Proses simulasi berhenti."})
    return view


@router.post("", status_code=201, responses={409: {"description": "A simulation is already running"}})
def start(form: StartSimulation, user: Writer) -> Simulation:
    with transaction() as cur:
        cur.execute(
            "SELECT id, device_id, label, link_type FROM devices WHERE id = %s AND tenant_id = %s",
            (str(form.device_id), str(user.tenant_id)),
        )
        device = cur.fetchone()
    if not device:
        raise HTTPException(404, "Device not found")
    tenant = str(user.tenant_id)
    with registry(update=True) as runs:
        if running(runs.get(tenant)):
            raise HTTPException(409, "A simulation is already running")
        run = Run(
            id=UUID(int=random.getrandbits(128), version=4), tenant_id=tenant,
            device_id=str(device["id"]), device_code=device["device_id"],
            device_label=device["label"], link=device["link_type"], mode=form.mode,
        )
        run.log("Simulasi dimulai")
        runs[tenant] = {"view": run.view().model_dump(mode="json"), "pid": os.getpid(), "stop_requested": False}
    try:
        sink = make_sink()
    except (KeyError, ValueError) as exc:
        run.state, run.error, run.ended_at = "failed", str(exc), datetime.now(timezone.utc)
        publish(run)
        raise HTTPException(503, "Simulation sink is not configured") from None
    threading.Thread(target=execute, args=(run, sink), daemon=True, name=f"simulation-{run.id}").start()
    return run.view()


@router.post("/stop")
def stop(user: Writer) -> Simulation:
    tenant = str(user.tenant_id)
    with registry(update=True) as runs:
        entry = runs.get(tenant)
        if not running(entry):
            raise HTTPException(409, "No simulation is running")
        runs[tenant] = {**entry, "stop_requested": True}
    return Simulation.model_validate(entry["view"])
