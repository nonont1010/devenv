import type { ReactNode } from 'react';
import { AlertTriangle, Loader2 } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import type { Maturity } from '@/lib/types';

export function PageHeader({ title, blurb, actions }: { title: string; blurb?: string; actions?: ReactNode }) {
  return (
    <header className="flex items-end justify-between gap-6 border-b px-8 pt-8 pb-5">
      <div>
        <h1 className="font-mono text-2xl font-semibold tracking-tight">{title}</h1>
        {blurb && <p className="mt-1 max-w-2xl text-sm text-muted-foreground">{blurb}</p>}
      </div>
      {actions}
    </header>
  );
}

export function Loading({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-10 font-mono text-xs text-muted-foreground" role="status">
      <Loader2 className="size-3.5 animate-spin" />
      {label}
    </div>
  );
}

export function ApiError({ message }: { message: string }) {
  return (
    <div
      role="alert"
      className="flex items-start gap-3 rounded-md border border-destructive/40 bg-destructive/10 p-4 text-sm"
    >
      <AlertTriangle className="mt-0.5 size-4 shrink-0 text-destructive" />
      <div>
        <p className="font-medium text-destructive">API unavailable or returned an error</p>
        <p className="mt-1 font-mono text-xs text-muted-foreground">{message}</p>
        <p className="mt-2 text-xs text-muted-foreground">
          Start the API with <code className="font-mono text-foreground">uv run devenv-serve</code> (port 8787).
        </p>
      </div>
    </div>
  );
}

export function JsonBlock({ value, className = '' }: { value: unknown; className?: string }) {
  return (
    <pre
      className={`overflow-auto rounded-md border bg-background p-4 font-mono text-xs leading-relaxed text-foreground/90 ${className}`}
    >
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

export function MaturityBadge({ maturity }: { maturity: Maturity }) {
  const variant = maturity === 'stable' ? 'ok' : maturity === 'beta' ? 'warn' : 'outline';
  return <Badge variant={variant}>{maturity}</Badge>;
}

export function KV({ k, children }: { k: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[9rem_1fr] gap-3 border-b py-2 last:border-0">
      <dt className="font-mono text-[11px] uppercase tracking-wider text-muted-foreground">{k}</dt>
      <dd className="min-w-0 font-mono text-xs break-words">{children}</dd>
    </div>
  );
}

export function TagList({ items }: { items?: string[] }) {
  if (!items?.length) return <span className="text-muted-foreground">none</span>;
  return (
    <span className="flex flex-wrap gap-1">
      {items.map((i) => (
        <Badge key={i}>{i}</Badge>
      ))}
    </span>
  );
}
