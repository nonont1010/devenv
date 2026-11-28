import { useMemo } from 'react';
import { api } from '@/lib/api';
import { useApi } from '@/lib/use-api';
import { ApiError, Loading } from '@/components/common';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { LumaPanel } from '@/viz/LumaPanel';
import { hostTypeDistribution, missingByHost } from '@/viz/transform';

export function OverviewPage() {
  const doctor = useApi(api.doctor);
  const hosts = useApi(api.hosts);

  const missing = useMemo(() => missingByHost(doctor.data?.hosts ?? []), [doctor.data]);
  const types = useMemo(() => hostTypeDistribution(hosts.data?.hosts ?? []), [hosts.data]);

  const list = doctor.data?.hosts ?? [];
  const faulty = list.filter((h) => !h.ok).length;
  const totalMissing = list.reduce((n, h) => n + h.missing_tools.length, 0);

  const headline = doctor.loading
    ? 'Checking hosts'
    : doctor.error
      ? 'API not reachable'
      : faulty === 0
        ? 'Every host is ready'
        : `${faulty} of ${list.length} hosts are missing tools`;

  const sentence = doctor.error
    ? 'Start devenv-serve on port 8787 and reload.'
    : doctor.loading
      ? 'Running doctor across the inventory.'
      : faulty === 0
        ? 'Doctor found every required tool on the inventory.'
        : `Doctor found ${totalMissing} missing tool${totalMissing === 1 ? '' : 's'} across the inventory; the chart shows where.`;

  return (
    <div className="flex min-h-full flex-col px-8 pt-10 pb-10">
      <section aria-labelledby="hero" className="max-w-4xl">
        <h1 id="hero" className="hero-word text-[clamp(72px,13vw,168px)] text-foreground">
          devenv<span className="caret" aria-hidden="true" />
        </h1>
        <p className="mt-6 font-mono text-xl font-medium text-primary">{headline}</p>
        <p className="mt-2 max-w-xl text-muted-foreground">{sentence}</p>
      </section>

      <section aria-label="Doctor overview" className="mt-10 max-w-4xl">
        {doctor.loading || hosts.loading ? (
          <Loading />
        ) : doctor.error ? (
          <ApiError message={doctor.error} />
        ) : (
          <Tabs defaultValue="missing">
            <TabsList>
              <TabsTrigger value="missing">Missing tools by host</TabsTrigger>
              <TabsTrigger value="types">Host types</TabsTrigger>
            </TabsList>
            <TabsContent value="missing">
              <LumaPanel
                data={missing}
                height={Math.max(260, 64 + missing.rows.length * 44)}
                views={[
                  { id: 'bar', label: 'Bar', config: { labelField: 'host', valueField: 'missing', ariaLabel: 'Missing tools by host' } },
                  { id: 'table', label: 'Table' },
                ]}
              />
            </TabsContent>
            <TabsContent value="types">
              {hosts.error ? (
                <ApiError message={hosts.error} />
              ) : (
                <LumaPanel
                  data={types}
                  height={320}
                  views={[
                    { id: 'bar', label: 'Bar', config: { labelField: 'host_type', valueField: 'count', ariaLabel: 'Hosts by type' } },
                    { id: 'pie', label: 'Pie', config: { labelField: 'host_type', valueField: 'count', ariaLabel: 'Hosts by type' } },
                  ]}
                />
              )}
            </TabsContent>
          </Tabs>
        )}
      </section>
    </div>
  );
}
