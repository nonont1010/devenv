import { useMemo, useState } from 'react';
import { api } from '@/lib/api';
import { useApi } from '@/lib/use-api';
import type { Host } from '@/lib/types';
import { ApiError, JsonBlock, KV, Loading, PageHeader, TagList } from '@/components/common';
import { Badge } from '@/components/ui/badge';
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Separator } from '@/components/ui/separator';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { FilterCombobox, type ComboOption } from '@/components/ui/combobox';
import { LumaPanel } from '@/viz/LumaPanel';
import { hostCapacity } from '@/viz/transform';

export function HostsPage() {
  const hosts = useApi(api.hosts);
  const doctor = useApi(api.doctor);
  const [selected, setSelected] = useState<Host | null>(null);
  const [pick, setPick] = useState<string | null>(null);
  const [query, setQuery] = useState('');

  const list = hosts.data?.hosts ?? [];
  const capacity = useMemo(() => hostCapacity(list), [list]);
  const options = useMemo<ComboOption[]>(
    () =>
      list.map((h) => ({
        value: h.id,
        label: h.id,
        hint: h.display_name,
        keywords: [h.display_name ?? '', h.host_type, h.os_name ?? h.os_family, h.arch].filter(Boolean),
      })),
    [list],
  );
  const q = query.trim().toLowerCase();
  const shown = q
    ? list.filter((h) =>
        [h.id, h.display_name, h.host_type, h.os_name, h.os_family, h.arch, h.capacity_pool]
          .filter(Boolean)
          .some((f) => String(f).toLowerCase().includes(q)),
      )
    : list;
  const doctorFor = (id: string) => doctor.data?.hosts.find((d) => d.host === id);

  return (
    <>
      <PageHeader title="Hosts" blurb="Machines in the inventory. Select a row for reach, capabilities and doctor results." />
      <div className="space-y-8 px-8 py-6">
        {hosts.loading ? (
          <Loading />
        ) : hosts.error ? (
          <ApiError message={hosts.error} />
        ) : (
          <>
            {capacity.rows.length > 0 && (
              <section aria-label="Host capacity" className="max-w-3xl">
                <h2 className="mb-2 font-mono text-[11px] uppercase tracking-wider text-muted-foreground">
                  Capacity (RAM GiB)
                </h2>
                <LumaPanel
                  data={capacity}
                  height={Math.max(160, 48 + capacity.rows.length * 40)}
                  views={[
                    { id: 'bar', label: 'RAM GiB', config: { labelField: 'host', valueField: 'ram_gib', ariaLabel: 'RAM by host' } },
                  ]}
                />
              </section>
            )}
            <section aria-label="Host list" className="space-y-4">
              <FilterCombobox
                className="max-w-sm"
                label="Find host"
                placeholder="id, name, type, os..."
                options={options}
                value={pick}
                onValueChange={(v) => {
                  setPick(v);
                  const h = list.find((x) => x.id === v);
                  if (h) setSelected(h);
                }}
                query={query}
                onQueryChange={setQuery}
                emptyText="No hosts match."
              />
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead>Id</TableHead>
                    <TableHead>Name</TableHead>
                    <TableHead>Type</TableHead>
                    <TableHead>OS</TableHead>
                    <TableHead>Arch</TableHead>
                    <TableHead>Pool</TableHead>
                    <TableHead>Doctor</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {shown.map((h) => {
                    const d = doctorFor(h.id);
                    return (
                      <TableRow
                        key={h.id}
                        tabIndex={0}
                        role="button"
                        aria-label={`Open host ${h.id}`}
                        className="cursor-pointer outline-none focus-visible:bg-accent"
                        onClick={() => setSelected(h)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            setSelected(h);
                          }
                        }}
                      >
                        <TableCell className="font-mono text-xs font-medium">{h.id}</TableCell>
                        <TableCell>{h.display_name ?? '-'}</TableCell>
                        <TableCell className="font-mono text-xs text-muted-foreground">{h.host_type}</TableCell>
                        <TableCell>{h.os_name ?? h.os_family}</TableCell>
                        <TableCell className="font-mono text-xs">{h.arch}</TableCell>
                        <TableCell className="font-mono text-xs">{h.capacity_pool ?? '-'}</TableCell>
                        <TableCell>
                          {d ? (
                            d.ok ? (
                              <Badge variant="ok">ok</Badge>
                            ) : (
                              <Badge variant="warn">{d.missing_tools.length} missing</Badge>
                            )
                          ) : (
                            <Badge>-</Badge>
                          )}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
              {shown.length === 0 && (
                <p className="font-mono text-xs text-muted-foreground">No hosts match "{query}".</p>
              )}
            </section>
          </>
        )}
      </div>

      <Sheet open={selected !== null} onOpenChange={(o) => !o && setSelected(null)}>
        <SheetContent>{selected && <HostDetail host={selected} />}</SheetContent>
      </Sheet>
    </>
  );
}

function HostDetail({ host }: { host: Host }) {
  const doc = useApi(() => api.hostDoctor(host.id), [host.id]);
  return (
    <>
      <SheetHeader>
        <SheetTitle>{host.id}</SheetTitle>
        <SheetDescription>
          {host.display_name ? `${host.display_name} - ` : ''}
          {host.host_type}
        </SheetDescription>
      </SheetHeader>
      <ScrollArea className="min-h-0 flex-1">
        <div className="space-y-6 px-6 pb-8">
          <dl>
            <KV k="OS">{host.os_name ?? host.os_family}</KV>
            <KV k="Arch">{host.arch}</KV>
            <KV k="RAM">{host.ram_gib !== undefined ? `${host.ram_gib} GiB` : '-'}</KV>
            <KV k="CPU threads">{host.cpu_threads ?? '-'}</KV>
            <KV k="Pool">{host.capacity_pool ?? '-'}</KV>
            <KV k="Roles">
              <TagList items={host.roles} />
            </KV>
            <KV k="Reach">
              {host.reach
                ? Object.entries(host.reach).map(([k, v]) => (
                    <div key={k}>
                      <span className="text-muted-foreground">{k}:</span> {v}
                    </div>
                  ))
                : '-'}
            </KV>
            <KV k="Hypervisors">
              <TagList items={host.capabilities?.hypervisors} />
            </KV>
            <KV k="Containers">
              <TagList items={host.capabilities?.container_engines} />
            </KV>
            <KV k="Orchestrators">
              <TagList items={host.capabilities?.orchestrators} />
            </KV>
          </dl>
          <Separator />
          <section>
            <h3 className="mb-2 font-mono text-[11px] uppercase tracking-wider text-muted-foreground">
              Doctor (hosts.doctor)
            </h3>
            {doc.loading ? (
              <Loading />
            ) : doc.error ? (
              <ApiError message={doc.error} />
            ) : doc.data ? (
              <dl>
                <KV k="Status">
                  <Badge variant={doc.data.ok ? 'ok' : 'warn'}>{doc.data.ok ? 'ok' : 'missing tools'}</Badge>
                </KV>
                <KV k="Missing">
                  <TagList items={doc.data.missing_tools} />
                </KV>
                <KV k="Checked">
                  <TagList items={doc.data.checked_tools} />
                </KV>
                {doc.data.warnings.map((w) => (
                  <KV k="Warning" key={w}>
                    {w}
                  </KV>
                ))}
              </dl>
            ) : null}
          </section>
          <section>
            <h3 className="mb-2 font-mono text-[11px] uppercase tracking-wider text-muted-foreground">Raw</h3>
            <JsonBlock value={host} className="max-h-72" />
          </section>
        </div>
      </ScrollArea>
    </>
  );
}
