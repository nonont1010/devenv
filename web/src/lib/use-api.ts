import { useCallback, useEffect, useState } from 'react';
import type { DevenvEnvelope } from './types';

export interface ApiState<T> {
  envelope: DevenvEnvelope<T> | null;
  data: T | undefined;
  loading: boolean;
  error: string | null;
  reload: () => void;
}

/** Fetch an envelope-returning call once (and on reload). */
export function useApi<T>(load: () => Promise<DevenvEnvelope<T>>, deps: unknown[] = []): ApiState<T> {
  const [envelope, setEnvelope] = useState<DevenvEnvelope<T> | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let live = true;
    setLoading(true);
    load().then((env) => {
      if (!live) return;
      setEnvelope(env);
      setLoading(false);
    });
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tick, ...deps]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  const error = envelope && !envelope.ok ? (envelope.error?.message ?? 'command failed') : null;
  return { envelope, data: envelope?.ok ? envelope.data : undefined, loading, error, reload };
}
