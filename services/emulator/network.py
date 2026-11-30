"""Network effects for the fleet emulator, measured in simulated time."""

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from itertools import groupby
import logging
from statistics import mean

from .sinks import ConnectionUnavailable

logger = logging.getLogger(__name__)
LORA_SEQ_MODULUS = 65536


def summarize_lora(messages):
    """Summarize consecutive samples in fixed UTC half-hour windows."""
    def bucket(message):
        return int(datetime.fromisoformat(message["ts"]).timestamp()) // 1800

    for _, group in groupby(messages, key=bucket):
        rows = list(group)
        last = rows[-1]
        yield dict(last, temp_c=round(mean(row["temp_c"] for row in rows), 2),
                   sample_count=len(rows), buffered=True)


@dataclass
class Network:
    loss: dict[str, float] = field(default_factory=dict)
    dead_zones: tuple[tuple[float, float], ...] = ()
    lora_airtime_budget: float = 144.0
    lora_uplink_airtime: float = 1.0
    links: dict[str, "Link"] = field(default_factory=dict)

    def for_device(self, config):
        if config.device_id not in self.links:
            self.links[config.device_id] = Link(config.link, self.loss.get(config.link, 0))
        return self.links[config.device_id]

    def transmit(self, device, t, sink, payload):
        link = self.for_device(device.config)
        if any(start <= t < end for start, end in self.dead_zones):
            if payload:
                link.buffer(payload)
            return

        if payload:
            if link.loss > 0 and device.model.rng.random() < link.loss:
                link.dropped += 1
            elif self.can_send(link, t):
                try:
                    sink.send(payload)
                except ConnectionUnavailable:
                    link.buffer(payload)
                    return
                link.sent += 1
            else:
                link.airtime_rejected += 1
                logger.warning("LoRa airtime budget exceeded for %s", device.config.device_id)

        if not link.backlog:
            return
        if link.kind == "lora":
            link.ready.extend(summarize_lora(link.backlog))
        else:
            link.ready.extend(link.backlog)
        link.backlog.clear()

    def drain(self, device, t, sink):
        if any(start <= t < end for start, end in self.dead_zones):
            return
        link = self.for_device(device.config)
        while link.backlog_times and link.backlog_times[0] <= t - 60:
            link.backlog_times.popleft()
        while link.ready and (link.kind != "cellular" or len(link.backlog_times) < 10):
            if not self.can_send(link, t):
                link.airtime_rejected += 1
                logger.warning("LoRa airtime budget exceeded for backlog from %s", device.config.device_id)
                break
            payload = link.ready[0]
            if link.loss > 0 and device.model.rng.random() < link.loss:
                link.dropped += 1
            else:
                try:
                    sink.send(payload)
                except ConnectionUnavailable:
                    return
                link.sent += 1
            link.ready.popleft()
            link.backlog_times.append(t)

    def can_send(self, link, t):
        if link.kind != "lora":
            return True
        while link.uplink_times and link.uplink_times[0] <= t - 86400:
            link.uplink_times.popleft()
        if (len(link.uplink_times) + 1) * self.lora_uplink_airtime > self.lora_airtime_budget:
            return False
        link.uplink_times.append(t)
        return True

    def summary(self):
        return {
            "pesan_terkirim": sum(link.sent for link in self.links.values()),
            "paket_hilang": sum(link.dropped for link in self.links.values()),
            "paket_tertahan_airtime": sum(link.airtime_rejected for link in self.links.values()),
            "pesan_menunggu_sinkronisasi": sum(len(link.ready) + len(link.backlog) for link in self.links.values()),
        }


@dataclass
class Link:
    kind: str
    loss: float
    sent: int = 0
    dropped: int = 0
    airtime_rejected: int = 0
    backlog: list[dict] = field(default_factory=list)
    ready: deque = field(default_factory=deque)
    backlog_times: deque = field(default_factory=deque)
    uplink_times: deque = field(default_factory=deque)

    def buffer(self, payload):
        self.backlog.append(dict(payload, buffered=True))
