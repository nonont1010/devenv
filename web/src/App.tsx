import { useCallback, useEffect, useState } from 'react';
import { Tabs, TabsContent } from '@/components/ui/tabs';
import { NAV, Sidebar, type PageId } from '@/components/sidebar';
import { ScrollArea } from '@/components/ui/scroll-area';
import { DeployPage } from '@/pages/deploy';
import { DriversPage } from '@/pages/drivers';
import { HostsPage } from '@/pages/hosts';
import { OverviewPage } from '@/pages/overview';
import { TargetsPage } from '@/pages/targets';

const fromHash = (): PageId => {
  const id = window.location.hash.replace(/^#\/?/, '') as PageId;
  return NAV.some((n) => n.id === id) ? id : 'overview';
};

export default function App() {
  const [page, setPage] = useState<PageId>(fromHash);

  useEffect(() => {
    const on = () => setPage(fromHash());
    window.addEventListener('hashchange', on);
    return () => window.removeEventListener('hashchange', on);
  }, []);

  const navigate = useCallback((p: string | null) => {
    if (!p) return;
    window.location.hash = `/${p}`;
    setPage(p as PageId);
  }, []);

  // Sections are UI SDK vertical Tabs: sidebar = tab list, pages = tab panels.
  // Inactive panels unmount, so each page fetches fresh data when opened.
  return (
    <Tabs value={page} onValueChange={navigate} orientation="vertical" className="flex h-full">
      <Sidebar />
      <ScrollArea className="h-full min-w-0 flex-1">
        <main className="min-h-full">
          <TabsContent value="overview" className="mt-0 min-h-full">
            <OverviewPage />
          </TabsContent>
          <TabsContent value="hosts" className="mt-0 min-h-full">
            <HostsPage />
          </TabsContent>
          <TabsContent value="targets" className="mt-0 min-h-full">
            <TargetsPage />
          </TabsContent>
          <TabsContent value="drivers" className="mt-0 min-h-full">
            <DriversPage />
          </TabsContent>
          <TabsContent value="deploy" className="mt-0 min-h-full">
            <DeployPage />
          </TabsContent>
        </main>
      </ScrollArea>
    </Tabs>
  );
}
