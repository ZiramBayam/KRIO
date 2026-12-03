"use client";

import { Box, Phone, Truck } from "lucide-react";
import Link from "next/link";
import type { Alert, Shipment } from "@/lib/api";
import { alertAdvice } from "@/lib/alertCopy";

export function AlertActionMeta({
  alert,
  shipment,
  shipmentLoaded,
  showDeviceLink = true,
}: {
  alert: Alert;
  shipment: Shipment | null | undefined;
  shipmentLoaded: boolean;
  showDeviceLink?: boolean;
}) {
  const advice = alertAdvice(alert);
  const shipHref = alert.shipment_id
    ? `/shipments/detail/?id=${encodeURIComponent(alert.shipment_id)}`
    : null;
  const deviceHref = `/devices/?id=${encodeURIComponent(alert.device_id)}`;
  const handler = shipment?.handler_name?.trim() || null;

  return (
    <div className="alert-meta-stack">
      {advice && <p className="alert-advice">{advice}</p>}

      {alert.shipment_id && (
        <div className="alert-contact-row">
          <Phone size={13} aria-hidden="true" />
          {handler ? (
            <span>
              Hubungi: <strong>{handler}</strong>
            </span>
          ) : shipmentLoaded ? (
            <span>
              Penanggung jawab belum diisi{" "}
              {shipHref && (
                <Link href={shipHref} className="alert-inline-link">
                  Lihat detail pengiriman
                </Link>
              )}
            </span>
          ) : (
            <span className="muted">Memuat kontak penanggung jawab...</span>
          )}
        </div>
      )}

      <div className="alert-links-row">
        {showDeviceLink && (
          <Link href={deviceHref} className="alert-link-btn">
            <Box size={13} aria-hidden="true" />
            <span>Lihat boks</span>
          </Link>
        )}
        {shipHref && (
          <Link href={shipHref} className="alert-link-btn">
            <Truck size={13} aria-hidden="true" />
            <span>Lihat pengiriman</span>
          </Link>
        )}
      </div>
    </div>
  );
}
