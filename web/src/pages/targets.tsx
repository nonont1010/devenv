import { useMemo, useState } from 'react';
import { api } from '@/lib/api';
import { useApi } from '@/lib/use-api';
import { ApiError, JsonBlock, KV, Loading, PageHeader, TagList } from '@/components/common';
import { Badge } from '@/components/ui/badge';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { FilterCombobox, type ComboOption } from '@/components/ui/combobox';
import { cn } from '@/lib/utils';

export function TargetsPage() {
  const targets = useApi(api.targets);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [pick, setPick] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const list = targets.data?.targets ?? [];
  const options = useMemo<ComboOption[]>(
    () =>
      list.map((t) => ({
        value: t.id,
        label: t.id,
        hint: t.kind,
        keywords: [t.kind, t.os, t.arch, t.orchestrator, t.distro ?? ''].filter(Boolean),
      })),
    [list],
  );
  const q = query.trim().toLowerCase();
  const shown = q
    ? list.filter((t) =>
        [t.id, t.kind, t.os, t.arch, t.orchestrator, t.distro, t.guest_driver]
          .filter(Boolean)
          .some((f) => String(f).toLowerCase().includes(q)),
      )
    : list;

  return (
    <>
      <PageHeader title="Targets" blurb="Deployment targets and the orchestrator that serves each. Select a row to run targets.show." />
      <div className="grid gap-8 px-8 py-6 xl:grid-cols-[minmax(0,1fr)_26rem]">
        <section aria-label="Target list">
          {targets.loading ? (
            <Loading />
          ) : targets.error ? (
            <ApiError message={targets.error} />
          ) : (
            <div className="space-y-4">
            <FilterCombobox
              className="max-w-sm"
              label="Find target"
              placeholder="id, kind, os, orchestrator..."
              options={options}
              value={pick}
              onValueChange={(v) => {
                setPick(v);
                if (v) setSelectedId(v);
              }}
              query={query}
              onQueryChange={setQuery}
              emptyText="No targets match."
            />
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>Id</TableHead>
                  <TableHead>Kind</TableHead>
                  <TableHead>OS / arch</TableHead>
                  <TableHead>Orchestrator</TableHead>
                  <TableHead>Profile</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {shown.map((t) => (
                  <TableRow
                    key={t.id}
                    tabIndex={0}
                    role="button"
                    aria-pressed={selectedId === t.id}
                    data-state={selectedId === t.id ? 'selected' : undefined}
                    className={cn('cursor-pointer outline-none focus-visible:bg-accent')}
                    onClick={() => setSelectedId(t.id)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        setSelectedId(t.id);
                      }
                    }}
                  >
                    <TableCell className="font-mono text-xs font-medium">{t.id}</TableCell>
                    <TableCell>
                      <Badge>{t.kind}</Badge>
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      {t.os} / {t.arch}
                    </TableCell>
                    <TableCell className="font-mono text-xs">{t.orchestrator}</TableCell>
                    <TableCell className="font-mono text-xs text-muted-foreground">{t.default_task_profile ?? '-'}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {shown.length === 0 && (
              <p className="font-mono text-xs text-muted-foreground">No targets match "{query}".</p>
            )}
            </div>
          )}
        </section>

        <aside aria-label="Target detail" className="min-w-0 border-l pl-8">
          <h2 className="mb-3 font-mono text-[11px] uppercase tracking-wider text-muted-foreground">
            {selectedId ? selectedId : 'Detail'}
          </h2>
          {!selectedId ? (
            <p className="text-sm text-muted-foreground">Select a target to see its definition.</p>
          ) : (
            <TargetDetail key={selectedId} id={selectedId} />
          )}
        </aside>
      </div>
    </>
  );
}

function TargetDetail({ id }: { id: string }) {
  const detail = useApi(() => api.targetShow(id), [id]);
  if (detail.loading) return <Loading />;
  if (detail.error) return <ApiError message={detail.error} />;
  const t = detail.data?.target;
  if (!t) return null;
  return (
    <div className="space-y-5">
      <dl>
        <KV k="Kind">{t.kind}</KV>
        <KV k="OS">{t.os}</KV>
        <KV k="Arch">{t.arch}</KV>
        <KV k="Distro">{t.distro ?? '-'}</KV>
        <KV k="Orchestrator">{t.orchestrator}</KV>
        <KV k="Guest driver">{t.guest_driver ?? '-'}</KV>
        <KV k="Host types">
          <TagList items={t.preferred_host_types} />
        </KV>
      </dl>
      <JsonBlock value={detail.envelope} className="max-h-96" />
    </div>
  );
}
