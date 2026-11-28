/** Mirrors spec/01-software-dev-environment/contracts/envelope.schema.json */
export type EnvelopeErrorCode =
  | 'invalid_input'
  | 'unknown_host'
  | 'unknown_target'
  | 'unknown_orchestrator'
  | 'unsupported_platform'
  | 'missing_tool'
  | 'dependency_fault'
  | 'timeout'
  | 'authz'
  | 'partial_state'
  | 'internal';

export interface DevenvEnvelopeError {
  code: EnvelopeErrorCode;
  message: string;
  path?: string;
  retryable?: boolean;
}

export interface DevenvEnvelope<T = unknown> {
  ok: boolean;
  command: string;
  host: string;
  started_at: string;
  finished_at: string;
  /** 0..255 */
  exit_code: number;
  data?: T;
  warnings?: string[];
  error?: DevenvEnvelopeError;
}

export interface Host {
  id: string;
  host_type: string;
  os_family: string;
  arch: string;
  roles: string[];
  reach?: Record<string, string>;
  capabilities?: {
    hypervisors?: string[];
    container_engines?: string[];
    orchestrators?: string[];
  };
  display_name?: string;
  os_name?: string;
  ram_gib?: number;
  cpu_threads?: number;
  capacity_pool?: string;
  labels?: Record<string, string>;
}

export interface Target {
  id: string;
  kind: string;
  os: string;
  arch: string;
  distro?: string;
  orchestrator: string;
  guest_driver?: string;
  preferred_host_types?: string[];
  default_task_profile?: string;
}

export interface DoctorHost {
  host: string;
  ok: boolean;
  checked_tools: string[];
  missing_tools: string[];
  warnings: string[];
}

export type Maturity = 'scaffold' | 'beta' | 'stable' | (string & {});

export interface Orchestrator {
  name: string;
  maturity: Maturity;
  platforms: string[];
  target_kinds: string[];
}

export interface Guest {
  name: string;
  os: string;
  arches: string[];
  host_backends: string[];
  maturity: Maturity;
}

export interface Artifact {
  kind: string;
  name: string;
  version: string;
  digest: string;
  uri?: string;
  platform?: string;
}

export interface DeployArgs {
  target_id: string;
  artifact: Artifact;
  orchestrator?: string;
  host_id?: string;
  dry_run?: boolean;
}
