"use client";

import { useCallback, useEffect, useState } from "react";

export const ACTIVE_SLUG_STORAGE_KEY = "gitlee:active_slug";

export function useActiveSlug() {
  const [activeSlug, setActiveSlug] = useState<string>("");
  const [hydrated, setHydrated] = useState<boolean>(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const urlSlug = params.get("slug")?.trim().toLowerCase();
    const storedSlug = window.localStorage.getItem(ACTIVE_SLUG_STORAGE_KEY)?.trim().toLowerCase();
    const initial = urlSlug || storedSlug || "";
    setActiveSlug(initial);
    if (urlSlug && urlSlug !== storedSlug) {
      window.localStorage.setItem(ACTIVE_SLUG_STORAGE_KEY, urlSlug);
    }
    setHydrated(true);

    const onReset = () => {
      const latest = window.localStorage.getItem(ACTIVE_SLUG_STORAGE_KEY)?.trim().toLowerCase() || "";
      setActiveSlug(latest);
      if (!latest) {
        const url = new URL(window.location.href);
        if (url.searchParams.has("slug")) {
          url.searchParams.delete("slug");
          window.history.replaceState({}, "", url.toString());
        }
      }
    };
    window.addEventListener("gitlee:active-slug-changed", onReset);
    return () => window.removeEventListener("gitlee:active-slug-changed", onReset);
  }, []);

  const selectSlug = useCallback((slug: string) => {
    const normalized = slug.trim().toLowerCase();
    setActiveSlug(normalized);
    if (typeof window !== "undefined") {
      if (normalized) {
        window.localStorage.setItem(ACTIVE_SLUG_STORAGE_KEY, normalized);
      } else {
        window.localStorage.removeItem(ACTIVE_SLUG_STORAGE_KEY);
      }
      const url = new URL(window.location.href);
      if (normalized) {
        url.searchParams.set("slug", normalized);
      } else {
        url.searchParams.delete("slug");
      }
      window.history.replaceState({}, "", url.toString());
    }
  }, []);

  return { activeSlug, selectSlug, hydrated };
}
