"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "./api";

/** Fetch now and every `ms` milliseconds while the tab is visible. */
export function usePoll<T>(load: () => Promise<T>, ms: number, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [loading, setLoading] = useState(false);
  const loader = useRef(load);
  loader.current = load;
  const reqId = useRef(0);

  const refresh = useCallback(async () => {
    const token = ++reqId.current;
    setLoading(true);
    try {
      const value = await loader.current();
      if (reqId.current !== token) return;
      setData(value);
      setError(null);
      setErrorStatus(null);
      setUpdatedAt(new Date());
    } catch (err) {
      if (reqId.current !== token) return;
      setError(err instanceof Error ? err.message : "Gagal memuat data.");
      setErrorStatus(err instanceof ApiError ? err.status : null);
    } finally {
      if (reqId.current === token) setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") refresh();
    }, ms);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ms, refresh, ...deps]);

  return { data, error, errorStatus, updatedAt, loading, refresh, setData };
}
