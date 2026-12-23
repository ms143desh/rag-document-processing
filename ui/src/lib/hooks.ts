import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api } from "./api";

// Server data is the source of truth: refetch on focus so the UI never shows rows the database no longer has.
export const useDocuments = () =>
  useQuery({ queryKey: ["documents"], queryFn: api.listDocuments, refetchOnWindowFocus: true });

export const useHistory = () => useQuery({ queryKey: ["history"], queryFn: api.history, refetchOnWindowFocus: true });

export const useHealth = () =>
  useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 30_000, retry: 1 });

/** useState persisted to localStorage (JSON). */
export function usePersistentState<T>(key: string, initial: T) {
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = localStorage.getItem(key);
      return raw ? (JSON.parse(raw) as T) : initial;
    } catch {
      return initial;
    }
  });
  useEffect(() => {
    localStorage.setItem(key, JSON.stringify(value));
  }, [key, value]);
  return [value, setValue] as const;
}

export function useTheme() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("theme", dark ? "dark" : "light");
  }, [dark]);
  return { dark, toggle: () => setDark((d) => !d) };
}

const LEGACY_KEYS = ["rag.chat"]; // chat history used to live in localStorage; it is now stored on the server
const DATA_ID_KEY = "rag.dataId";

/** When the server's data store is replaced (e.g. `./stop.sh --purge`), drop every cached query so the UI resets. */
export function useDataStoreSync(dataId: string | undefined, onReset: () => void) {
  const qc = useQueryClient();
  useEffect(() => {
    LEGACY_KEYS.forEach((k) => localStorage.removeItem(k));
  }, []);
  useEffect(() => {
    if (!dataId) return;
    const previous = localStorage.getItem(DATA_ID_KEY);
    localStorage.setItem(DATA_ID_KEY, dataId);
    if (previous && previous !== dataId) {
      qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "health" });
      qc.invalidateQueries();
      onReset();
    }
  }, [dataId, qc, onReset]);
}
