import type { TransformedData } from 'lumagrid';
import type { DoctorHost, Guest, Host, Maturity, Orchestrator } from '@/lib/types';

const MATURITY_SCORE: Record<string, number> = { scaffold: 1, beta: 2, stable: 3 };
export const maturityScore = (m: Maturity): number => MATURITY_SCORE[m] ?? 0;

export function missingByHost(hosts: DoctorHost[]): TransformedData {
  return {
    rows: hosts.map((h) => ({
      host: h.host,
      missing: h.missing_tools.length,
      checked: h.checked_tools.length,
    })),
    fields: [
      { key: 'host', type: 'string', label: 'Host' },
      { key: 'missing', type: 'number', label: 'Missing tools' },
      { key: 'checked', type: 'number', label: 'Checked tools' },
    ],
  };
}

export function hostTypeDistribution(hosts: Host[]): TransformedData {
  const counts = new Map<string, number>();
  for (const h of hosts) counts.set(h.host_type, (counts.get(h.host_type) ?? 0) + 1);
  return {
    rows: [...counts].map(([host_type, count]) => ({ host_type, count })),
    fields: [
      { key: 'host_type', type: 'string', label: 'Host type' },
      { key: 'count', type: 'number', label: 'Hosts' },
    ],
  };
}

export function hostCapacity(hosts: Host[]): TransformedData {
  const rows = hosts
    .filter((h) => typeof h.ram_gib === 'number')
    .map((h) => ({ host: h.id, ram_gib: h.ram_gib as number, cpu_threads: h.cpu_threads ?? 0 }));
  return {
    rows,
    fields: [
      { key: 'host', type: 'string', label: 'Host' },
      { key: 'ram_gib', type: 'number', label: 'RAM GiB' },
      { key: 'cpu_threads', type: 'number', label: 'CPU threads' },
    ],
  };
}

/** Orchestrator x platform matrix; cell value = maturity score (1 scaffold, 2 beta, 3 stable). */
export function orchestratorMatrix(items: Orchestrator[]): TransformedData {
  const rows = items.flatMap((o) =>
    o.platforms.map((p) => ({ orchestrator: o.name, platform: p, maturity: maturityScore(o.maturity) })),
  );
  return {
    rows,
    fields: [
      { key: 'orchestrator', type: 'string', label: 'Orchestrator' },
      { key: 'platform', type: 'string', label: 'Platform' },
      { key: 'maturity', type: 'number', label: 'Maturity (1-3)' },
    ],
  };
}

export function orchestratorTable(items: Orchestrator[]): TransformedData {
  return {
    rows: items.map((o) => ({
      name: o.name,
      maturity: o.maturity,
      platforms: o.platforms.join(', '),
      target_kinds: o.target_kinds.join(', '),
    })),
    fields: ['name', 'maturity', 'platforms', 'target_kinds'].map((key) => ({ key, type: 'string' as const })),
  };
}

/** Guest x arch matrix; cell value = maturity score. */
export function guestMatrix(items: Guest[]): TransformedData {
  const rows = items.flatMap((g) =>
    g.arches.map((a) => ({ guest: g.name, arch: a, maturity: maturityScore(g.maturity) })),
  );
  return {
    rows,
    fields: [
      { key: 'guest', type: 'string', label: 'Guest' },
      { key: 'arch', type: 'string', label: 'Arch' },
      { key: 'maturity', type: 'number', label: 'Maturity (1-3)' },
    ],
  };
}

export function guestTable(items: Guest[]): TransformedData {
  return {
    rows: items.map((g) => ({
      name: g.name,
      os: g.os,
      maturity: g.maturity,
      arches: g.arches.join(', '),
      host_backends: g.host_backends.join(', '),
    })),
    fields: ['name', 'os', 'maturity', 'arches', 'host_backends'].map((key) => ({
      key,
      type: 'string' as const,
    })),
  };
}
