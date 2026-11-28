import { useMemo } from 'react';
import { api } from '@/lib/api';
import { useApi } from '@/lib/use-api';
import { ApiError, Loading, PageHeader } from '@/components/common';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { LumaPanel } from '@/viz/LumaPanel';
import { guestMatrix, guestTable, orchestratorMatrix, orchestratorTable } from '@/viz/transform';

const LEGEND = 'Cell shade = maturity: 1 scaffold, 2 beta, 3 stable.';

export function DriversPage() {
  const orch = useApi(api.orchestrators);
  const guests = useApi(api.guests);

  const oMatrix = useMemo(() => orchestratorMatrix(orch.data?.orchestrators ?? []), [orch.data]);
  const oTable = useMemo(() => orchestratorTable(orch.data?.orchestrators ?? []), [orch.data]);
  const gMatrix = useMemo(() => guestMatrix(guests.data?.guests ?? []), [guests.data]);
  const gTable = useMemo(() => guestTable(guests.data?.guests ?? []), [guests.data]);

  const rowsHeight = (rows: number) => Math.max(240, 110 + rows * 40);
  const oRows = new Set(oMatrix.rows.map((r) => r.orchestrator)).size;
  const gRows = new Set(gMatrix.rows.map((r) => r.guest)).size;

  return (
    <>
      <PageHeader title="Drivers" blurb={`Orchestrators and guest drivers by platform. ${LEGEND}`} />
      <div className="max-w-5xl px-8 py-6">
        <Tabs defaultValue="orchestrators">
          <TabsList>
            <TabsTrigger value="orchestrators">Orchestrators</TabsTrigger>
            <TabsTrigger value="guests">Guests</TabsTrigger>
          </TabsList>
          <TabsContent value="orchestrators">
            {orch.loading ? (
              <Loading />
            ) : orch.error ? (
              <ApiError message={orch.error} />
            ) : (
              <LumaPanel
                data={oMatrix}
                height={rowsHeight(oRows)}
                views={[
                  { id: 'heatmap', label: 'Heatmap', config: { rowField: 'orchestrator', columnField: 'platform', valueField: 'maturity', ariaLabel: 'Orchestrator maturity by platform' } },
                ]}
              />
            )}
            {!orch.loading && !orch.error && (
              <div className="mt-6">
                <LumaPanel data={oTable} height={340} views={[{ id: 'table', label: 'Table' }]} />
              </div>
            )}
          </TabsContent>
          <TabsContent value="guests">
            {guests.loading ? (
              <Loading />
            ) : guests.error ? (
              <ApiError message={guests.error} />
            ) : (
              <>
                <LumaPanel
                  data={gMatrix}
                  height={rowsHeight(gRows)}
                  views={[
                    { id: 'heatmap', label: 'Heatmap', config: { rowField: 'guest', columnField: 'arch', valueField: 'maturity', ariaLabel: 'Guest maturity by architecture' } },
                  ]}
                />
                <div className="mt-6">
                  <LumaPanel data={gTable} height={340} views={[{ id: 'table', label: 'Table' }]} />
                </div>
              </>
            )}
          </TabsContent>
        </Tabs>
      </div>
    </>
  );
}
