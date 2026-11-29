/** Type surface for the Pages Markdown viewer (implemented in md-viewer.js). */
export function normalizeDocPath(path: string): string | null;
export function openDoc(path: string): Promise<void>;
export function closeDoc(): void;
