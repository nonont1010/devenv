import type { ComponentProps } from 'react';
import { Tabs as SdkTabs, TabsList as SdkTabsList, TabsPanel, TabsTab } from '@ui-sdk/react/tabs';
import { cn } from '@/lib/utils';

/**
 * shadcn-style chrome over UI SDK behavior (roving focus, arrow keys, Home/End,
 * aria-selected / tabpanel wiring). State is exposed as `data-selected`.
 */
const Tabs = SdkTabs;

function TabsList({ className, ...props }: ComponentProps<typeof SdkTabsList>) {
  return (
    <SdkTabsList
      className={cn('inline-flex h-9 items-center gap-1 border-b border-border', className as string)}
      {...props}
    />
  );
}

function TabsTrigger({ className, ...props }: ComponentProps<typeof TabsTab>) {
  return (
    <TabsTab
      className={cn(
        '-mb-px inline-flex h-9 items-center justify-center border-b-2 border-transparent px-3 font-mono text-xs uppercase tracking-wider text-muted-foreground transition-colors outline-none hover:text-foreground focus-visible:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 data-selected:border-primary data-selected:text-foreground',
        className as string,
      )}
      {...props}
    />
  );
}

function TabsContent({ className, ...props }: ComponentProps<typeof TabsPanel>) {
  return <TabsPanel className={cn('mt-4 outline-none', className as string)} {...props} />;
}

export { Tabs, TabsList, TabsTrigger, TabsContent };
