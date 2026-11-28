import { useMemo } from 'react';
import {
  Combobox,
  ComboboxClear,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxInput,
  ComboboxItem,
  ComboboxLabel,
  ComboboxList,
  ComboboxTrigger,
} from '@ui-sdk/react/combobox';
import { Check, ChevronDown, X } from 'lucide-react';

export interface ComboOption {
  value: string;
  label: string;
  /** Extra words the filter matches (host type, OS, ...). */
  keywords?: string[];
  /** Muted secondary text shown in the list. */
  hint?: string;
}

interface FilterComboboxProps {
  label: string;
  placeholder?: string;
  options: ComboOption[];
  /** Selected option value, or null. */
  value: string | null;
  onValueChange: (value: string | null) => void;
  /** Input text; the parent can use it to live-filter a table. */
  query: string;
  onQueryChange: (query: string) => void;
  emptyText?: string;
  className?: string;
}

const iconBtn =
  'inline-flex size-7 items-center justify-center rounded-sm text-muted-foreground outline-none transition-colors hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/60 data-disabled:opacity-50';

/**
 * Typeahead filter: UI SDK Combobox behavior (input, list navigation, typeahead,
 * clear, dismiss) with the console's Tailwind styling.
 */
export function FilterCombobox({
  label,
  placeholder,
  options,
  value,
  onValueChange,
  query,
  onQueryChange,
  emptyText = 'No matches.',
  className,
}: FilterComboboxProps) {
  const labels = useMemo(() => new Map(options.map((o) => [o.value, o.label])), [options]);

  return (
    <Combobox
      value={value}
      onValueChange={(next) => onValueChange((next as string | null) ?? null)}
      query={query}
      onQueryChange={(next) => onQueryChange(next)}
      itemToLabel={(v: string) => labels.get(v) ?? v}
    >
      <div className={className}>
        <ComboboxLabel className="mb-1.5 block font-mono text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
          {label}
        </ComboboxLabel>
        <div className="relative">
          <ComboboxInput
            placeholder={placeholder}
            className="flex h-9 w-full rounded-md border border-input bg-background py-1 pr-16 pl-3 font-mono text-sm outline-none transition-colors placeholder:text-muted-foreground/60 focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/30"
          />
          <div className="absolute inset-y-0 right-1 flex items-center">
            <ComboboxClear aria-label={`Clear ${label.toLowerCase()}`} className={iconBtn}>
              <X className="size-3.5" aria-hidden="true" />
            </ComboboxClear>
            <ComboboxTrigger aria-label={`Show ${label.toLowerCase()} options`} className={iconBtn}>
              <ChevronDown className="size-3.5" aria-hidden="true" />
            </ComboboxTrigger>
          </div>
        </div>
      </div>
      <ComboboxContent
        sideOffset={4}
        className="z-50 max-h-[min(20rem,var(--available-height))] w-(--anchor-width) origin-(--transform-origin) overflow-auto rounded-md border bg-popover p-1 text-popover-foreground shadow-xl transition-[opacity,scale] duration-100 data-ending-style:scale-98 data-ending-style:opacity-0 data-starting-style:scale-98 data-starting-style:opacity-0 motion-reduce:transition-none"
      >
        <ComboboxEmpty className="hidden px-3 py-2 font-mono text-xs text-muted-foreground data-empty:block">{emptyText}</ComboboxEmpty>
        <ComboboxList>
          {options.map((o) => (
            <ComboboxItem
              key={o.value}
              value={o.value}
              label={o.label}
              keywords={o.keywords}
              className="flex cursor-default items-center justify-between gap-3 rounded-sm px-2 py-1.5 font-mono text-xs outline-none data-disabled:opacity-50 data-highlighted:bg-accent data-highlighted:text-accent-foreground"
            >
              <span className="min-w-0 truncate">
                {o.label}
                {o.hint && <span className="ml-2 text-muted-foreground">{o.hint}</span>}
              </span>
              <Check className="size-3.5 shrink-0 text-primary opacity-0 [[data-selected]_&]:opacity-100" aria-hidden="true" />
            </ComboboxItem>
          ))}
        </ComboboxList>
      </ComboboxContent>
    </Combobox>
  );
}
