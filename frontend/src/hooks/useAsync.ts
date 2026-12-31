import { useCallback, useEffect, useRef, useState } from "react";

interface AsyncState<T> {
  data: T | undefined;
  error: string | null;
  loading: boolean;
}

/** Loads data when `key` changes. Results that arrive late are ignored. */
export function useAsync<T>(key: string | null, load: () => Promise<T>) {
  const [state, setState] = useState<AsyncState<T>>({ data: undefined, error: null, loading: key !== null });
  const loader = useRef(load);
  loader.current = load;
  const latest = useRef(0);

  const reload = useCallback(async () => {
    const request = ++latest.current;
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const data = await loader.current();
      if (request === latest.current) setState({ data, error: null, loading: false });
    } catch (error) {
      if (request !== latest.current) return;
      const message = error instanceof Error ? error.message : "Something went wrong.";
      setState({ data: undefined, error: message, loading: false });
    }
  }, []);

  useEffect(() => {
    if (key === null) {
      latest.current++;
      setState({ data: undefined, error: null, loading: false });
      return;
    }
    void reload();
    return () => {
      latest.current++;
    };
  }, [key, reload]);

  return { ...state, reload };
}
