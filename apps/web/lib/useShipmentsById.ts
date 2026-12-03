"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { api, type Shipment } from "./api";

/**
 * Mengumpulkan ID pengiriman unik, memuat detailnya secara paralel sekali
 * lewat `GET /shipments/{id}`, dan menyimpannya dalam cache Map.
 */
export function useShipmentsById(ids: ReadonlyArray<string | null | undefined>): Map<string, Shipment | null> {
  const cacheRef = useRef<Map<string, Shipment | null>>(new Map());
  const inFlightRef = useRef<Set<string>>(new Set());
  const [version, setVersion] = useState(0);

  const uniqueKey = useMemo(() => {
    const set = new Set<string>();
    for (const id of ids) {
      if (id) set.add(id);
    }
    return Array.from(set).sort().join("|");
  }, [ids]);

  useEffect(() => {
    if (!uniqueKey) return;
    const missing = uniqueKey
      .split("|")
      .filter((id) => id && !cacheRef.current.has(id) && !inFlightRef.current.has(id));
    if (missing.length === 0) return;

    let active = true;
    for (const id of missing) inFlightRef.current.add(id);

    Promise.allSettled(
      missing.map(async (id) => {
        const shipment = await api<Shipment>(`/shipments/${encodeURIComponent(id)}`);
        return [id, shipment] as const;
      }),
    ).then((results) => {
      let changed = false;
      results.forEach((result, idx) => {
        const id = missing[idx];
        inFlightRef.current.delete(id);
        if (result.status === "fulfilled") {
          cacheRef.current.set(id, result.value[1]);
          changed = true;
        } else {
          cacheRef.current.set(id, null);
          changed = true;
        }
      });
      if (active && changed) setVersion((v) => v + 1);
    });

    return () => {
      active = false;
    };
  }, [uniqueKey]);

  return useMemo(() => new Map(cacheRef.current), [version, uniqueKey]);
}
