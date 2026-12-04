"use client";

import { useSearchParams } from "next/navigation";
import { useEffect } from "react";

export function OnboardingFormLink({ canEdit, onOpen }: { canEdit: boolean; onOpen: () => void }) {
  const add = useSearchParams().get("tambah");

  useEffect(() => {
    if (add !== "1") return;
    const url = new URL(window.location.href);
    if (url.searchParams.get("tambah") !== "1") return;
    url.searchParams.delete("tambah");
    window.history.replaceState(null, "", url);
    if (canEdit) onOpen();
  }, [add, canEdit, onOpen]);

  return null;
}
