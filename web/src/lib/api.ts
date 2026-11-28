import type {
  DevenvEnvelope,
  DoctorHost,
  Guest,
  Host,
  Orchestrator,
  Target,
} from './types';

/** Same-origin `/api`: Vite proxies to 127.0.0.1:8787 in dev; http_api serves web/dist in prod. */
const BASE = '/api';

function transportError(command: string, message: string): DevenvEnvelope<never> {
  const now = new Date().toISOString();
  return {
    ok: false,
    command,
    host: 'browser',
    started_at: now,
    finished_at: now,
    exit_code: 1,
    error: { code: 'dependency_fault', message, retryable: true },
  };
}

async function parse<T>(res: Response, command: string): Promise<DevenvEnvelope<T>> {
  try {
    return (await res.json()) as DevenvEnvelope<T>;
  } catch {
    return transportError(command, `API returned non-JSON (HTTP ${res.status})`);
  }
}

export async function apiGet<T>(path: string): Promise<DevenvEnvelope<T>> {
  try {
    return await parse<T>(await fetch(`${BASE}${path}`), path);
  } catch (e) {
    return transportError(path, `Cannot reach devenv API at ${BASE}${path}: ${String(e)}`);
  }
}

export async function runCommand<T>(
  name: string,
  args: Record<string, unknown> = {},
): Promise<DevenvEnvelope<T>> {
  try {
    const res = await fetch(`${BASE}/command`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ name, args }),
    });
    return await parse<T>(res, name);
  } catch (e) {
    return transportError(name, `Cannot reach devenv API: ${String(e)}`);
  }
}

export const api = {
  hosts: () => apiGet<{ hosts: Host[] }>('/hosts'),
  targets: () => apiGet<{ targets: Target[] }>('/targets'),
  doctor: () => apiGet<{ ok: boolean; hosts: DoctorHost[] }>('/doctor'),
  orchestrators: () => apiGet<{ orchestrators: Orchestrator[] }>('/orchestrators'),
  guests: () => apiGet<{ guests: Guest[] }>('/guests'),
  targetShow: (target_id: string) => runCommand<{ target: Target }>('targets.show', { target_id }),
  hostDoctor: (host_id: string) => runCommand<DoctorHost>('hosts.doctor', { host_id }),
};
