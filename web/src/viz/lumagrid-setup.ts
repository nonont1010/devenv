import { registerPlugin } from 'lumagrid';
import type { ThemeDefinition } from 'lumagrid';
import {
  nativeBarPlugin,
  nativeColumnPlugin,
  nativeHeatmapPlugin,
  nativePiePlugin,
  nativeTablePlugin,
} from 'lumagrid/viz';

let done = false;

/** Register chart plugins once at startup. */
export function setupLumagrid(): void {
  if (done) return;
  done = true;
  registerPlugin(nativeBarPlugin);
  registerPlugin(nativeColumnPlugin);
  registerPlugin(nativePiePlugin);
  registerPlugin(nativeTablePlugin);
  registerPlugin(nativeHeatmapPlugin);
}

/** Console theme: graphite surface, lime signal, amber/coral for faults. */
export const opsTheme: ThemeDefinition = {
  name: 'devenv-ops',
  colors: {
    categorical: ['#c5f23a', '#4dc4be', '#f2b53a', '#ff6b5a', '#6aa8ff', '#e8e2c8', '#5ee0a0', '#ff9d6e'],
    sequential: ['#14222a', '#1f4a46', '#2f8f6a', '#8fd13a', '#c5f23a'],
    diverging: ['#4dc4be', '#2f6f78', '#f2b53a', '#ff8a5a', '#ff6b5a'],
  },
  typography: {
    fontFamily: "'IBM Plex Mono', ui-monospace, monospace",
    fontSizeBase: '13px',
    fontSizeSm: '11px',
    fontSizeLg: '15px',
    fontWeightNormal: 400,
    fontWeightBold: 600,
    lineHeight: 1.45,
  },
  spacing: { base: 8, xs: '4px', sm: '8px', md: '16px', lg: '24px', xl: '32px' },
  surface: {
    background: '#0a0d10',
    surface: '#0f1418',
    border: '#1d262d',
    borderRadius: '4px',
    shadowSm: 'none',
    shadowMd: 'none',
  },
  text: { primary: '#d8e1e6', secondary: '#7d8c96', disabled: '#44525c', inverse: '#0a0d10' },
};
