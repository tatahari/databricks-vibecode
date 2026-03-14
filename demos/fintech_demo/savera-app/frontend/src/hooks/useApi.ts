import { useState, useEffect, useCallback, useRef } from "react";

// ---------------------------------------------------------------------------
// In-memory SWR cache (stale-while-revalidate)
// ---------------------------------------------------------------------------
const SWR_TTL_MS = 5 * 60 * 1000; // 5 minutes

interface CacheEntry {
  data: unknown;
  timestamp: number;
}

const _swrCache = new Map<string, CacheEntry>();

function swrGet<T>(key: string): T | null {
  const entry = _swrCache.get(key);
  if (!entry) return null;
  if (Date.now() - entry.timestamp > SWR_TTL_MS) {
    _swrCache.delete(key);
    return null;
  }
  return entry.data as T;
}

function swrSet(key: string, data: unknown): void {
  _swrCache.set(key, { data, timestamp: Date.now() });
}

// ---------------------------------------------------------------------------
// useApi hook with SWR
// ---------------------------------------------------------------------------
interface UseApiResult<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  refetch: () => void;
}

export function useApi<T>(endpoint: string): UseApiResult<T> {
  const cached = swrGet<T>(endpoint);
  const [data, setData] = useState<T | null>(cached);
  const [loading, setLoading] = useState(cached === null);
  const [error, setError] = useState<string | null>(null);
  const endpointRef = useRef(endpoint);
  endpointRef.current = endpoint;

  const fetchData = useCallback(async (isBackground = false) => {
    if (!isBackground) {
      setLoading(true);
    }
    setError(null);

    try {
      const url = endpointRef.current.startsWith("/")
        ? endpointRef.current
        : `/${endpointRef.current}`;
      const response = await fetch(url);

      if (!response.ok) {
        throw new Error(
          `API error: ${response.status} ${response.statusText}`
        );
      }

      const json = await response.json();
      swrSet(endpointRef.current, json);
      setData(json);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "An unexpected error occurred";
      if (!isBackground) {
        setError(message);
      }
      console.error(`Failed to fetch ${endpointRef.current}:`, err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const cachedData = swrGet<T>(endpoint);
    if (cachedData !== null) {
      // Serve stale data immediately, revalidate in background
      setData(cachedData);
      setLoading(false);
      fetchData(true);
    } else {
      fetchData(false);
    }
  }, [endpoint, fetchData]);

  return { data, loading, error, refetch: () => fetchData(false) };
}

/**
 * Hook for fetching multiple endpoints at once
 */
export function useMultiApi<T extends Record<string, unknown>>(
  endpoints: Record<keyof T, string>
): {
  data: { [K in keyof T]: T[K] | null };
  loading: boolean;
  error: string | null;
  refetch: () => void;
} {
  const [data, setData] = useState<{ [K in keyof T]: T[K] | null }>(
    () => {
      const initial: Record<string, unknown> = {};
      for (const key of Object.keys(endpoints)) {
        const cached = swrGet(endpoints[key as keyof T]);
        initial[key] = cached;
      }
      return initial as { [K in keyof T]: T[K] | null };
    }
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchAll = useCallback(async (isBackground = false) => {
    if (!isBackground) {
      setLoading(true);
    }
    setError(null);

    try {
      const keys = Object.keys(endpoints) as (keyof T)[];
      const promises = keys.map(async (key) => {
        const url = endpoints[key].startsWith("/")
          ? endpoints[key]
          : `/${endpoints[key]}`;
        const response = await fetch(url);
        if (!response.ok) {
          throw new Error(`API error on ${String(key)}: ${response.status}`);
        }
        const json = await response.json();
        swrSet(endpoints[key], json);
        return { key, data: json };
      });

      const results = await Promise.all(promises);
      const newData: Record<string, unknown> = {};
      for (const result of results) {
        newData[result.key as string] = result.data;
      }
      setData(newData as { [K in keyof T]: T[K] | null });
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "An unexpected error occurred";
      if (!isBackground) {
        setError(message);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // Check if we have any cached data
    const keys = Object.keys(endpoints) as (keyof T)[];
    const hasCached = keys.some((k) => swrGet(endpoints[k]) !== null);
    if (hasCached) {
      setLoading(false);
      fetchAll(true);
    } else {
      fetchAll(false);
    }
  }, [fetchAll]);

  return { data, loading, error, refetch: () => fetchAll(false) };
}

export default useApi;
