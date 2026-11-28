import { useState, type FormEvent } from 'react';
import { Play } from 'lucide-react';
import { api, runCommand } from '@/lib/api';
import { useApi } from '@/lib/use-api';
import type { DeployArgs, DevenvEnvelope } from '@/lib/types';
import { JsonBlock, PageHeader } from '@/components/common';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Input, Label, Select } from '@/components/ui/input';

const basename = (p: string) => p.split(/[\\/]/).filter(Boolean).pop() ?? '';

export function DeployPage() {
  const targets = useApi(api.targets);
  const [targetId, setTargetId] = useState('');
  const [uri, setUri] = useState('');
  const [kind, setKind] = useState('file');
  const [name, setName] = useState('');
  const [version, setVersion] = useState('0.0.0');
  const [digest, setDigest] = useState('');
  const [hostId, setHostId] = useState('');
  const [dryRun, setDryRun] = useState(true);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<DevenvEnvelope | null>(null);

  const list = targets.data?.targets ?? [];
  const effectiveTarget = targetId || list[0]?.id || '';

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    const args: DeployArgs = {
      target_id: effectiveTarget,
      artifact: {
        kind,
        name: name || basename(uri),
        version,
        digest,
        ...(uri ? { uri } : {}),
      },
      dry_run: dryRun,
      ...(hostId ? { host_id: hostId } : {}),
    };
    setResult(await runCommand('deploy', args as unknown as Record<string, unknown>));
    setBusy(false);
  }

  return (
    <>
      <PageHeader
        title="Deploy"
        blurb="Send a deploy command to the API. Dry run is on by default; the digest must match the artifact."
      />
      <div className="grid gap-8 px-8 py-6 xl:grid-cols-[28rem_minmax(0,1fr)]">
        <Card>
          <CardContent>
            <form onSubmit={submit} className="space-y-4">
              <Field label="Target" htmlFor="target">
                <Select id="target" value={effectiveTarget} onChange={(e) => setTargetId(e.target.value)} required>
                  {list.length === 0 && <option value="">{targets.loading ? 'Loading...' : 'No targets'}</option>}
                  {list.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.id}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Artifact path or URI" htmlFor="uri">
                <Input id="uri" value={uri} onChange={(e) => setUri(e.target.value)} placeholder="/path/to/artifact" />
              </Field>
              <div className="grid grid-cols-2 gap-4">
                <Field label="Name" htmlFor="name">
                  <Input id="name" value={name} onChange={(e) => setName(e.target.value)} placeholder={basename(uri) || 'artifact'} />
                </Field>
                <Field label="Version" htmlFor="version">
                  <Input id="version" value={version} onChange={(e) => setVersion(e.target.value)} required />
                </Field>
                <Field label="Kind" htmlFor="kind">
                  <Input id="kind" value={kind} onChange={(e) => setKind(e.target.value)} required />
                </Field>
                <Field label="Host id (optional)" htmlFor="host">
                  <Input id="host" value={hostId} onChange={(e) => setHostId(e.target.value)} placeholder="local" />
                </Field>
              </div>
              <Field label="Digest" htmlFor="digest">
                <Input id="digest" value={digest} onChange={(e) => setDigest(e.target.value)} placeholder="sha256:..." required />
              </Field>
              <label className="flex cursor-pointer items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={dryRun}
                  onChange={(e) => setDryRun(e.target.checked)}
                  className="size-4 accent-[var(--primary)]"
                />
                Dry run
              </label>
              <Button type="submit" disabled={busy || !effectiveTarget} className="w-full">
                <Play />
                {busy ? 'Sending' : dryRun ? 'Run dry deploy' : 'Deploy'}
              </Button>
            </form>
          </CardContent>
        </Card>

        <section aria-label="Response envelope" className="min-w-0">
          <div className="mb-2 flex items-center gap-3">
            <h2 className="font-mono text-[11px] uppercase tracking-wider text-muted-foreground">Envelope</h2>
            {result && <Badge variant={result.ok ? 'ok' : 'destructive'}>{result.ok ? 'ok' : (result.error?.code ?? 'error')}</Badge>}
            {result && <span className="font-mono text-[11px] text-muted-foreground">exit {result.exit_code}</span>}
          </div>
          {result ? (
            <JsonBlock value={result} className="max-h-[70vh]" />
          ) : (
            <div className="rounded-md border border-dashed p-6 text-sm text-muted-foreground">
              The command envelope appears here after you submit.
            </div>
          )}
        </section>
      </div>
    </>
  );
}

function Field({ label, htmlFor, children }: { label: string; htmlFor: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={htmlFor}>{label}</Label>
      {children}
    </div>
  );
}
