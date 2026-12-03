"use client";

import { ArrowUpRight } from "lucide-react";
import { useSyncExternalStore } from "react";
import { session } from "@/lib/api";
import styles from "./landing.module.css";

function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange);
  window.addEventListener("pageshow", onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener("pageshow", onChange);
  };
}

function hasSession() {
  return Boolean(session()?.user);
}

function serverSession() {
  return false;
}

export function LandingEntry({ prominent = false }: { prominent?: boolean }) {
  const signedIn = useSyncExternalStore(subscribe, hasSession, serverSession);

  return (
    <a className={`${styles.button} ${styles.buttonSmall}`} href={signedIn ? "/dashboard/" : "/login/"}>
      {signedIn ? "Buka dasbor" : prominent ? "Masuk ke KRIO" : "Masuk"}
      <ArrowUpRight size={15} aria-hidden="true" />
    </a>
  );
}
