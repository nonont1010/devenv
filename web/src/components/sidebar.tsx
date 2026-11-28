import { Boxes, Gauge, Rocket, Server, Target, type LucideIcon } from 'lucide-react';
import { TabsList, TabsTab } from '@ui-sdk/react/tabs';
import { Separator } from '@/components/ui/separator';

export type PageId = 'overview' | 'hosts' | 'targets' | 'drivers' | 'deploy';

export const NAV: { id: PageId; label: string; icon: LucideIcon }[] = [
  { id: 'overview', label: 'Overview', icon: Gauge },
  { id: 'hosts', label: 'Hosts', icon: Server },
  { id: 'targets', label: 'Targets', icon: Target },
  { id: 'drivers', label: 'Drivers', icon: Boxes },
  { id: 'deploy', label: 'Deploy', icon: Rocket },
];

/**
 * Section navigation. Must render inside a (vertical) UI SDK `Tabs` root, which
 * supplies arrow-key navigation, roving tabindex and aria-selected.
 */
export function Sidebar() {
  return (
    <aside className="flex w-56 shrink-0 flex-col border-r bg-sidebar">
      <div className="px-5 pt-6 pb-4">
        <div className="font-mono text-lg font-semibold tracking-tight">
          devenv<span className="text-primary">_</span>
        </div>
        <div className="mt-0.5 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground">
          local ops console
        </div>
      </div>
      <Separator />
      <TabsList aria-label="Sections" className="flex flex-col gap-0.5 p-2">
        {NAV.map(({ id, label, icon: Icon }) => (
          <TabsTab
            key={id}
            value={id}
            className="flex items-center gap-3 rounded-md px-3 py-2 text-left text-sm text-muted-foreground transition-colors outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/60 data-selected:bg-accent data-selected:text-foreground data-selected:shadow-[inset_2px_0_0_var(--primary)]"
          >
            <Icon className="size-4" aria-hidden="true" />
            {label}
          </TabsTab>
        ))}
      </TabsList>
      <div className="mt-auto p-4 font-mono text-[10px] leading-relaxed text-muted-foreground">
        api 127.0.0.1:8787
        <br />
        no auth - local only
      </div>
    </aside>
  );
}
