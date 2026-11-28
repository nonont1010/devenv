import { Component, type ReactNode } from 'react';
import { ThemeProvider, ViewSwitcher, WidgetContainer } from 'lumagrid';
import type { TransformedData } from 'lumagrid';
import type { ViewSpec } from 'lumagrid';
import { opsTheme } from './lumagrid-setup';

/** Plain HTML table used if a lumagrid view throws, so the page stays usable. */
export function FallbackTable({ data }: { data: TransformedData }) {
  const keys = data.fields.length ? data.fields.map((f) => f.key) : Object.keys(data.rows[0] ?? {});
  return (
    <div className="overflow-auto font-mono text-xs">
      <table className="w-full">
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            {keys.map((k) => (
              <th key={k} className="px-2 py-1.5 font-medium">
                {k}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.rows.map((r, i) => (
            <tr key={i} className="border-b last:border-0">
              {keys.map((k) => (
                <td key={k} className="px-2 py-1.5">
                  {String(r[k] ?? '')}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

class Boundary extends Component<{ data: TransformedData; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? <FallbackTable data={this.props.data} /> : this.props.children;
  }
}

interface LumaPanelProps {
  data: TransformedData;
  views: ViewSpec[];
  height?: number;
  title?: string;
}

/** lumagrid widget: ThemeProvider + WidgetContainer + ViewSwitcher with graceful fallback. */
export function LumaPanel({ data, views, height = 360, title }: LumaPanelProps) {
  return (
    <Boundary data={data}>
      <ThemeProvider theme={opsTheme}>
        <WidgetContainer data={data} title={title} width="100%" height={height}>
          {(d, w, h) => <ViewSwitcher views={views} data={d} width={w} height={h} />}
        </WidgetContainer>
      </ThemeProvider>
    </Boundary>
  );
}
