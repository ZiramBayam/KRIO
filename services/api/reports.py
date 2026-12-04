"""Build and serve shipment compliance PDFs backed by versioned private files."""

from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from itertools import pairwise
from json import dumps
from statistics import mean
from uuid import UUID
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from PIL import Image as PILImage, ImageOps
from reportlab.graphics.shapes import Drawing, Line, PolyLine, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import CondPageBreak, Image, KeepTogether, LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from services.alerting.rules import RESIDUAL_FAILURE_MARKER, ThresholdRange, severity_for
from services.shelflife.kinetics import KineticParams
from services.shelflife.state import ShelfLifeState, compute_state

from .auth import Authenticated
from .dashboard import SHIPMENTS_QUERY
from .db import transaction
from .discrepancy import discrepancy_note
from .files import private_path, staged_file
from .forecasts import FRESH
from .packet_loss import missing_packets

router = APIRouter()

WIB = ZoneInfo("Asia/Jakarta")
ACTIVE_MIN_REFRESH = timedelta(seconds=30)
STYLES = getSampleStyleSheet()
INK = colors.HexColor("#16313a")
BUFFERED_COLOR = colors.HexColor("#5276a6")
SEVERITY = {"critical": "Kritis", "warning": "Waspada", "info": "Info"}
ALERT_TITLES = {
    "PREDICTED_EXCURSION": "Suhu diperkirakan melewati batas",
    "PINTU_DIBUKA": "Pintu boks terbuka sebentar",
    "DEVICE_OFFLINE": "Boks berhenti mengirim data",
}
VISUAL_NOTE = (
    "Perkiraan visual berbasis hari penyimpanan, belum divalidasi uji organoleptik. "
    "Ini indikasi, bukan kepastian."
)
READING_SCOPE = "device_id = %s AND shipment_id = %s AND ts BETWEEN %s AND %s"
PRINT_WIDTH = A4[0] - 100
METRIC_KEYS = (
    "readings_count", "last_reading", "alerts_count", "resolved_count",
    "latest_resolution", "photos_count", "latest_photo", "simulated",
)


def utc(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def duration(delta: timedelta) -> str:
    seconds = max(0, int(delta.total_seconds()))
    hours, remainder = divmod(seconds, 3600)
    minutes, remainder = divmod(remainder, 60)
    return f"{hours} jam {minutes:02d} menit {remainder:02d} detik"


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


def text(value, style="BodyText"):
    return Paragraph(escape(str(value)), STYLES[style])


def table(headers, rows, widths):
    cells = [[text(value) for value in row] for row in (headers, *rows)]
    return LongTable(cells, colWidths=widths, repeatRows=1, style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5eff0")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f8f9")]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.35, colors.HexColor("#dbe5e7")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))


def temperature_chart(shipment, readings):
    width = PRINT_WIDTH - 10
    left, right, bottom, top = 48, width - 12, 45, 166
    chart = Drawing(width, 192)
    minimum, maximum = shipment["temp_min_c"], shipment["temp_max_c"]
    coldest = min(minimum, min(row["temp_c"] for row in readings)) - 1
    hottest = max(maximum, max(row["temp_c"] for row in readings)) + 1
    first, last = readings[0]["ts"], readings[-1]["ts"]
    seconds = (last - first).total_seconds() or 1

    def x(ts):
        return left + (ts - first).total_seconds() * (right - left) / seconds

    def y(value):
        return bottom + (value - coldest) * (top - bottom) / (hottest - coldest)

    max_gap = timedelta(minutes=20 if shipment["link_type"] == "lora" else 10)
    has_gaps = False
    segments = [[readings[0]]]
    for previous, current in pairwise(readings):
        start, end = x(previous["ts"]), x(current["ts"])
        if current["ts"] - previous["ts"] > max_gap:
            has_gaps = True
            chart.add(Rect(start, bottom, end - start, top - bottom,
                           fillColor=colors.HexColor("#edf0f1"), strokeColor=None))
            if end - start >= 4:
                # Diagonal hatch clipped to this individual data gap.
                height = top - bottom
                mark = start - height
                while mark < end:
                    x1, x2 = max(mark, start), min(mark + height, end)
                    chart.add(Line(x1, bottom + x1 - mark, x2, bottom + x2 - mark,
                                   strokeColor=colors.lightgrey, strokeWidth=0.45))
                    mark += 7
            segments.append([])
        segments[-1].append(current)

    has_buffered = False
    for i, row in enumerate(readings):
        if row["buffered"]:
            has_buffered = True
            end = x(readings[i + 1]["ts"]) if i + 1 < len(readings) else right
            if i + 1 < len(readings) and readings[i + 1]["ts"] - row["ts"] > max_gap:
                end = x(row["ts"]) + 2
            chart.add(Rect(min(x(row["ts"]), right - 2), bottom - 6,
                           max(2, end - x(row["ts"])), 4, fillColor=BUFFERED_COLOR, strokeColor=None))

    chart.add(Line(left, bottom, right, bottom, strokeColor=INK))
    chart.add(Line(left, bottom, left, top, strokeColor=INK))
    for value in (minimum, maximum):
        level = y(value)
        chart.add(Line(left, level, right, level, strokeColor=colors.HexColor("#9d5a2e"), strokeDashArray=[3, 3]))
        chart.add(String(left - 5, level - 2, f"{value:g} °C", textAnchor="end", fontSize=8))
    stride = max(1, (len(readings) + 599) // 600)
    for segment in segments:
        points = [(x(row["ts"]), y(row["temp_c"])) for row in segment[::stride]]
        tail = (x(segment[-1]["ts"]), y(segment[-1]["temp_c"]))
        if tail != points[-1]:
            points.append(tail)
        if len(points) == 1:
            points.append((min(right + 1, points[0][0] + 2), points[0][1]))
        chart.add(PolyLine(points, strokeColor=INK, strokeWidth=1.6))
    first_label = first.astimezone(timezone.utc).strftime("%d/%m %H:%M")
    last_label = last.astimezone(timezone.utc).strftime("%d/%m %H:%M")
    chart.add(String(left, 26, first_label, fontSize=8))
    if last != first:
        chart.add(String(right, 26, last_label, fontSize=8, textAnchor="end"))
    chart.add(String((left + right) / 2, 26, "Waktu (UTC)", fontSize=9, textAnchor="middle"))
    if has_buffered:
        chart.add(Rect(left, 6, 12, 5, fillColor=BUFFERED_COLOR, strokeColor=None))
        chart.add(String(left + 17, 5, "Data hasil sinkronisasi", fontSize=8))
    if has_gaps:
        chart.add(Rect(left + 161, 6, 12, 5, fillColor=colors.lightgrey, strokeColor=None))
        chart.add(String(left + 178, 5, "Tidak ada data", fontSize=8))
    return chart


def alert_row(alert):
    title = ALERT_TITLES.get(alert["kind"])
    if alert["kind"] == "KEGAGALAN_PENDINGIN":
        title = ("Pendingin diduga bermasalah" if RESIDUAL_FAILURE_MARKER in alert["message"].lower()
                 else "Suhu sudah melewati batas")
    status = "Aktif"
    if alert["resolved_at"]:
        resolution = utc(alert["resolved_at"])
        status = (f"Ditangani oleh {alert['acked_email']} pada {resolution}" if alert["acked_email"]
                  else f"Pulih otomatis pada {resolution}")
    return [utc(alert["raised_at"]), title or "Peringatan suhu", SEVERITY[alert["severity"]], status]


def photo_image(path):
    try:
        with PILImage.open(private_path(path)) as original:
            photo = ImageOps.exif_transpose(original).convert("RGB")
            photo.thumbnail((600, 600), PILImage.Resampling.LANCZOS)
            data = BytesIO()
            photo.save(data, "JPEG", quality=80)
    except (OSError, HTTPException, PILImage.DecompressionBombError):
        return text("Foto tidak ditemukan di penyimpanan")
    data.seek(0)
    factor = min(PRINT_WIDTH / photo.width, 290 / photo.height)
    image = Image(data, width=factor * photo.width, height=factor * photo.height)
    image.hAlign = "LEFT"
    return image


def photo_classification(photo):
    if photo["freshness_class"] is None:
        return "Penilaian visual tidak aktif; foto disimpan sebagai bukti pengiriman."
    label = "Tidak segar" if photo["freshness_class"] == "tidak_segar" else "Segar"
    confidence = "" if photo["confidence"] is None else f", keyakinan {photo['confidence']:.0%}"
    low = " (keyakinan rendah)" if photo["low_confidence"] else ""
    return f"{label}{confidence}{low}"


def photo_sections(photos):
    story = []
    for stage, label in (("before", "Sebelum pengiriman"), ("after", "Sesudah pengiriman")):
        stage_photos = [photo for photo in photos if photo["stage"] == stage]
        if not stage_photos:
            story.extend([text(label, "Heading3"), text("Belum ada foto.")])
            continue
        newest, *older = stage_photos
        channel = "Tautan sopir" if newest["upload_channel"] == "one_time_link" else "Dashboard"
        story.append(KeepTogether([
            text(label, "Heading3"),
            text(f"{utc(newest['created_at'])} · {channel}"),
            text(photo_classification(newest)),
            Spacer(1, 6),
            photo_image(newest["photo_url"]),
        ]))
        if older:
            story.append(text("Foto sebelumnya", "Heading3"))
            story.extend(text(f"{utc(row['created_at'])} · {photo_classification(row)}") for row in older)
    if any(photo["freshness_class"] for photo in photos):
        story.append(text(VISUAL_NOTE))
    return story


def build_pdf(shipment, readings, alerts, photos, state: ShelfLifeState | None, generated_at: datetime):
    buffer = BytesIO()
    active = shipment["status"] == "active"
    simulated = any(row["simulated"] for row in readings)
    series = [(row["ts"], row["temp_c"]) for row in readings]
    mkt = f"{state.mkt_c:.2f} °C" if state else "Belum tersedia"
    story = [text("Laporan Compliance KRIO", "Title")]
    if active:
        story.append(text("(Sementara, pengiriman masih berjalan)", "Heading3"))
    if simulated:
        story.append(table(
            ["Laporan ini memuat pembacaan simulasi dan bukan bukti kondisi nyata."], [], [PRINT_WIDTH],
        ))
        story.append(Spacer(1, 8))

    low, high = shipment["temp_min_c"], shipment["temp_max_c"]
    distance = shipment["route_distance_km"]
    destination = shipment["destination"] if distance is None else f"{shipment['destination']} ({distance:g} km)"
    link = "Seluler" if shipment["link_type"] == "cellular" else "LoRa"
    facts = {
        "Pengiriman": shipment["id"],
        "Perangkat": f"{shipment['device_label']} ({shipment['device_code']}, {link})",
        "Produk": f"{shipment['product_name']} ({low:g} hingga {high:g} °C)",
        "Penanggung jawab": shipment["handler_name"] or "Belum diisi",
        "Asal": shipment["origin"], "Tujuan": destination,
        "Mulai": utc(shipment["started_at"]),
        "Selesai": utc(shipment["ended_at"]) if shipment["ended_at"] else "Masih berjalan",
        "Dibuat pada": f"{utc(generated_at)} / {generated_at.astimezone(WIB):%Y-%m-%d %H:%M:%S} WIB",
    }
    story.extend(Paragraph(f"<b>{label}:</b> {escape(str(value))}", STYLES["BodyText"]) for label, value in facts.items())
    story.append(text("Ringkasan Suhu", "Heading2"))
    values = [value for _, value in series]
    violations = excursions(series, low, high)
    temperature = (min(values), max(values), mean(values)) if values else (None, None, None)
    missing = sum(missing_packets(a["seq"], b["seq"], b["sample_count"], shipment["link_type"])
                  for a, b in pairwise(readings))
    synchronized = sum(row["buffered"] for row in readings) / len(readings) if readings else 0.0
    totals = list(zip(("Min", "Maks", "Rata-rata"), (
        f"{value:.2f} °C" if value is not None else "Belum tersedia" for value in temperature
    )))
    totals.extend([
        ("MKT", mkt),
        ("Durasi total", duration((shipment["ended_at"] or generated_at) - shipment["started_at"])),
        ("Jumlah pembacaan", len(readings)),
        ("Durasi di luar rentang", duration(sum((end - start for start, end, _ in violations), timedelta()))),
        ("Paket hilang", missing),
        ("Data hasil sinkronisasi", f"{synchronized:.1%}"),
    ])
    story.append(table(["Ukuran", "Hasil"], totals, [PRINT_WIDTH / 2] * 2))

    story.append(text("Grafik Suhu", "Heading2"))
    story.append(temperature_chart(shipment, readings) if readings else
                 text("Belum ada pembacaan suhu untuk pengiriman ini."))
    story.extend([CondPageBreak(72), text("Pelanggaran Ambang Suhu", "Heading2")])
    if violations:
        violation_rows = [[utc(start), duration(end - start), f"{deviation:.2f} °C", SEVERITY[severity_for(deviation)]]
                          for start, end, deviation in violations]
        story.append(table(["Mulai (UTC)", "Durasi teramati", "Deviasi maks.", "Tingkat"],
                           violation_rows, [PRINT_WIDTH * share for share in (.29, .32, .21, .18)]))
    else:
        story.append(text("Tidak ada pelanggaran teramati."))

    story.append(text("Daftar Kejadian", "Heading2"))
    if alerts:
        story.append(table(["Waktu", "Kejadian", "Tingkat", "Status"], [alert_row(alert) for alert in alerts],
                           [PRINT_WIDTH * share for share in (.23, .29, .13, .35)]))
    else:
        story.append(text("Belum ada kejadian tercatat."))

    story.append(text("Umur Simpan", "Heading2"))
    if state:
        story.append(text(f"Sisa umur simpan pada pembacaan terakhir: {state.remaining_pct:.1f}%"))
        if state.projected_pct_60m is not None:
            story.append(text(f"Proyeksi 60 menit: {state.projected_pct_60m:.1f}%"))
        story.append(text(f"MKT: {mkt}"))
    else:
        story.append(text("Estimasi umur simpan belum tersedia."))
    story.append(text("Estimasi berbasis parameter literatur yang belum dikalibrasi lokal, bukan hasil pengukuran mutu."))

    story.append(text("Pemeriksaan Visual", "Heading2"))
    story.extend(photo_sections(photos))
    after = next((row for row in photos if row["stage"] == "after"), None)
    if after:
        discrepancy = discrepancy_note(
            after["freshness_class"], after["low_confidence"], state.remaining_pct if state else None,
        )
        if discrepancy:
            story.extend([text("Perbandingan Visual dan Suhu", "Heading2"), text(discrepancy)])

    def page_number(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(INK)
        canvas.drawRightString(A4[0] - 44, 26, f"KRIO · Halaman {doc.page}")

    SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=44, rightMargin=44, topMargin=36, bottomMargin=42,
        title="Laporan Compliance KRIO", author="KRIO",
    ).build(story, onFirstPage=page_number, onLaterPages=page_number)
    return buffer.getvalue()


def fingerprint(shipment, metrics):
    fields = [shipment[key] for key in ("status", "ended_at", "handler_name", "origin", "destination")]
    values = fields + [metrics[key] for key in METRIC_KEYS]
    return sha256(dumps(values, default=str, ensure_ascii=False).encode()).hexdigest()


@router.get("/shipments/{shipment_id}/report", response_class=FileResponse,
            responses={200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}}})
def report(shipment_id: UUID, user: Authenticated, force: bool = False):
    key, tenant = str(shipment_id), str(user.tenant_id)
    with ExitStack() as cleanup, transaction() as cur:
        cur.execute(SHIPMENTS_QUERY + " AND s.id = %s FOR UPDATE OF s", (tenant, key))
        shipment = cur.fetchone()
        if shipment is None:
            raise HTTPException(404, "Shipment not found")
        now = datetime.now(timezone.utc)
        active = shipment["status"] == "active"
        reading_params = (shipment["device_id"], key, shipment["started_at"], shipment["ended_at"] or now)
        if not force:
            cur.execute(
                "SELECT blob_path, generated_at, fingerprint FROM reports "
                "WHERE shipment_id = %s ORDER BY generated_at DESC LIMIT 1", (key,),
            )
            cached = cur.fetchone()
            if cached and cached["fingerprint"] and private_path(cached["blob_path"]).is_file():
                cur.execute(f"""
                    SELECT r.*, a.*, q.* FROM (
                        SELECT count(*) AS readings_count, max(ts) AS last_reading,
                               coalesce(bool_or(simulated), false) AS simulated
                        FROM readings WHERE {READING_SCOPE}
                    ) r CROSS JOIN (
                        SELECT count(*) AS alerts_count, count(resolved_at) AS resolved_count,
                               max(resolved_at) AS latest_resolution
                        FROM alerts WHERE shipment_id = %s AND tenant_id = %s
                    ) a CROSS JOIN (
                        SELECT count(*) AS photos_count, max(created_at) AS latest_photo
                        FROM fish_quality_checks WHERE shipment_id = %s AND tenant_id = %s
                    ) q
                    """, (*reading_params, key, tenant, key, tenant))
                same = cached["fingerprint"] == fingerprint(shipment, cur.fetchone())
                recent = now - cached["generated_at"] < ACTIVE_MIN_REFRESH
                if same or (active and recent):
                    return download(key, cached["blob_path"], active)

        cur.execute("""
            SELECT d.device_id AS device_code, d.link_type, p.ea_j_per_mol, p.t_ref_k, p.shelf_life_ref_h
            FROM devices d CROSS JOIN products p
            WHERE d.id = %s AND p.id = %s AND d.tenant_id = %s AND p.tenant_id = %s
            """, (shipment["device_id"], shipment["product_id"], tenant, tenant))
        shipment.update(cur.fetchone())
        cur.execute(f"""
            SELECT ts, temp_c, seq, sample_count, buffered, simulated, time_scale
            FROM readings WHERE {READING_SCOPE} ORDER BY ts
            """, reading_params)
        readings = cur.fetchall()
        cur.execute("""
            SELECT a.kind, a.severity, a.raised_at, a.message, a.resolved_at, u.email AS acked_email
            FROM alerts a LEFT JOIN users u ON u.id = a.acked_by AND u.tenant_id = a.tenant_id
            WHERE a.shipment_id = %s AND a.tenant_id = %s ORDER BY a.raised_at, a.id
            """, (key, tenant))
        alerts = cur.fetchall()
        cur.execute("""
            SELECT stage, created_at, upload_channel, freshness_class, confidence, low_confidence, photo_url
            FROM fish_quality_checks WHERE shipment_id = %s AND tenant_id = %s ORDER BY created_at DESC, id DESC
            """, (key, tenant))
        photos = cur.fetchall()
        params = KineticParams(shipment["ea_j_per_mol"], shipment["t_ref_k"], shipment["shelf_life_ref_h"])
        forecast_rows = []
        if readings and (not active or (now - readings[-1]["ts"]) * readings[-1]["time_scale"] <= FRESH):
            cur.execute("""
                SELECT horizon_min, predicted_c, model_version FROM forecasts
                WHERE device_id = %s AND issued_at = %s ORDER BY horizon_min
                """, (shipment["device_id"], readings[-1]["ts"]))
            forecast_rows = cur.fetchall()
        state = compute_state(
            [(row["ts"], row["temp_c"]) for row in readings], params, forecast_rows,
            time_scales={row["ts"]: row["time_scale"] for row in readings if row["time_scale"] != 1},
        )
        # Hash what was included in this report, including any rows arriving during cache evaluation.
        resolved = [alert["resolved_at"] for alert in alerts if alert["resolved_at"]]
        metrics = {
            "readings_count": len(readings), "last_reading": readings[-1]["ts"] if readings else None,
            "alerts_count": len(alerts), "resolved_count": len(resolved), "latest_resolution": max(resolved, default=None),
            "photos_count": len(photos), "latest_photo": photos[0]["created_at"] if photos else None,
            "simulated": any(row["simulated"] for row in readings),
        }
        fresh_fingerprint = fingerprint(shipment, metrics)
        path = f"reports/{key}/{now.strftime('%Y%m%dT%H%M%S%fZ')}.pdf"
        cleanup.enter_context(staged_file(path, build_pdf(shipment, readings, alerts, photos, state, now)))
        cur.execute("""
            INSERT INTO reports (shipment_id, blob_path, mkt_c, generated_at, fingerprint)
            VALUES (%s, %s, %s, %s, %s)
            """, (key, path, state.mkt_c if state else None, now, fresh_fingerprint))
    return download(key, path, active)


def download(shipment_id, relative, active):
    suffix = "-sementara" if active else ""
    return FileResponse(private_path(relative), media_type="application/pdf",
                        filename=f"krio-{shipment_id}{suffix}.pdf", headers={"Cache-Control": "private, no-store"})
