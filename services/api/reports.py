"""Build and serve cached shipment compliance PDFs on the VPS."""

from contextlib import ExitStack
from datetime import datetime, timezone
from io import BytesIO
from statistics import mean
from uuid import UUID
from xml.sax.saxutils import escape

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from services.alerting.rules import ThresholdRange, severity_for
from services.shelflife.kinetics import mkt_c

from .auth import Authenticated
from .dashboard import SHIPMENTS_QUERY
from .db import transaction
from .files import private_path, staged_file

router = APIRouter()


def excursions(readings, low, high):
    thresholds = ThresholdRange(low, high)
    start = extreme = last = None
    rows = []
    for ts, value in readings:
        deviation = thresholds.deviation_c(value)
        if not deviation:
            if start is not None:
                rows.append((start, ts, extreme))
            start = None
        else:
            if start is None:
                start, extreme = ts, deviation
            else:
                extreme = max(extreme, deviation)
        last = ts
    if start is not None:
        rows.append((start, last, extreme))
    return rows


def build_pdf(shipment, readings, mkt, generated_at):
    from reportlab.graphics.shapes import Drawing, Line, PolyLine, String
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    buffer = BytesIO()
    styles = getSampleStyleSheet()
    story = [Paragraph("Laporan Compliance KRIO", styles["Title"])]
    facts = {
        "Pengiriman": shipment["id"], "Produk": shipment["product_name"],
        "Perangkat": shipment["device_label"], "Penanggung jawab": shipment["handler_name"],
        "Asal": shipment["origin"], "Tujuan": shipment["destination"],
        "Mulai": shipment["started_at"].isoformat(),
        "Selesai": shipment["ended_at"].isoformat() if shipment["ended_at"] else "Masih aktif",
        "Dibuat": generated_at.isoformat(),
    }
    for label, value in facts.items():
        story.append(Paragraph(f"<b>{label}:</b> {escape(str(value or 'Belum diisi'))}", styles["BodyText"]))
    story.append(Spacer(1, 14))
    story.append(Paragraph("Ringkasan Suhu", styles["Heading2"]))
    if readings:
        values = [value for _, value in readings]
        low, high = shipment["temp_min_c"], shipment["temp_max_c"]
        story.append(LongTable(
            [["Min (°C)", "Maks (°C)", "Rata-rata (°C)", "MKT (°C)"],
             [f"{value:.2f}" for value in (min(values), max(values), mean(values), mkt)]],
            style=TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)]),
        ))
        chart = Drawing(400, 160)
        bottom = min(min(values), low) - 1
        top = max(max(values), high) + 1
        seconds = (readings[-1][0] - readings[0][0]).total_seconds() or 1

        def y(value):
            return 20 + (value - bottom) * 120 / (top - bottom)

        chart.add(Line(44, 20, 390, 20))
        chart.add(Line(44, 20, 44, 140))
        for value in sorted({low, high}):
            chart.add(Line(44, y(value), 390, y(value), strokeDashArray=[3, 3]))
            chart.add(String(0, y(value) - 2, f"{value:g} °C", fontSize=8))
        stride = max(1, len(readings) // 500)
        points = [
            (44 + (ts - readings[0][0]).total_seconds() * 346 / seconds, y(value))
            for ts, value in readings[::stride]
        ]
        if (len(readings) - 1) % stride:
            points.append((390, y(values[-1])))
        if len(points) == 1:
            points.append((points[0][0] + 1, points[0][1]))
        chart.add(PolyLine(points, strokeColor=colors.black))
        chart.add(String(44, 5, readings[0][0].isoformat(), fontSize=8))
        chart.add(String(260, 5, readings[-1][0].isoformat(), fontSize=8))
        story.append(chart)
        story.append(Paragraph("Pelanggaran Ambang Suhu", styles["Heading2"]))
        violations = excursions(readings, low, high)
        if violations:
            rows = [["Mulai (UTC)", "Durasi teramati", "Deviasi maks.", "Severity"]]
            for start, end, deviation in violations:
                rows.append([start.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                             str(end - start).split(".")[0], f"{deviation:.2f} °C",
                             "Kritis" if severity_for(deviation) == "critical" else "Waspada"])
            story.append(LongTable(rows, repeatRows=1, style=TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ])))
        else:
            story.append(Paragraph("Tidak ada pelanggaran teramati.", styles["BodyText"]))
    else:
        story.append(Paragraph("Belum ada pembacaan suhu untuk pengiriman ini.", styles["BodyText"]))
    SimpleDocTemplate(buffer, title="Laporan Compliance KRIO").build(story)
    return buffer.getvalue()


@router.get("/shipments/{shipment_id}/report", response_class=FileResponse,
            responses={200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}}})
def report(shipment_id: UUID, user: Authenticated, force: bool = False):
    key = str(shipment_id)
    with ExitStack() as cleanup, transaction() as cur:
        cur.execute(SHIPMENTS_QUERY + " AND s.id = %s FOR UPDATE OF s", (str(user.tenant_id), key))
        shipment = cur.fetchone()
        if shipment is None:
            raise HTTPException(404, "Shipment not found")
        if not force:
            cur.execute("SELECT blob_path FROM reports WHERE shipment_id = %s ORDER BY generated_at DESC LIMIT 1", (key,))
            cached = cur.fetchone()
            if cached and private_path(cached["blob_path"]).is_file():
                return download(key, cached["blob_path"])
        cur.execute("SELECT handler_name FROM shipments WHERE id = %s", (key,))
        shipment["handler_name"] = cur.fetchone()["handler_name"]
        cur.execute("SELECT ea_j_per_mol FROM products WHERE id = %s", (shipment["product_id"],))
        energy = cur.fetchone()["ea_j_per_mol"]
        cur.execute("SELECT ts, temp_c FROM readings WHERE shipment_id = %s ORDER BY ts", (key,))
        readings = [(row["ts"], row["temp_c"]) for row in cur.fetchall()]
        mkt = mkt_c(readings, energy) if readings else None
        now = datetime.now(timezone.utc)
        path = f"reports/{key}/{now.strftime('%Y%m%dT%H%M%S%fZ')}.pdf"
        cleanup.enter_context(staged_file(path, build_pdf(shipment, readings, mkt, now)))
        cur.execute("INSERT INTO reports (shipment_id, blob_path, mkt_c, generated_at) VALUES (%s, %s, %s, %s)",
                    (key, path, mkt, now))
    return download(key, path)


def download(shipment_id, relative):
    return FileResponse(private_path(relative), media_type="application/pdf",
                        filename=f"krio-{shipment_id}.pdf", headers={"Cache-Control": "private, no-store"})
