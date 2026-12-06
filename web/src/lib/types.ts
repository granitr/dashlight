// Shapes returned by the Dashlight Python API (dashlight/web/server.py).

export type Lang = "en" | "de";
export type Units = "metric" | "imperial";
export type ConnectionState = "disconnected" | "connecting" | "connected" | "error";
export type CodeKind = "stored" | "pending" | "permanent";

export interface Settings {
  port: string;
  lang: Lang;
  units: Units;
  mask_vin: boolean;
  auto_connect: boolean;
  timeout: number;
  auto_record: boolean;
}

export interface VinInfo {
  vin: string;
  wmi: string;
  manufacturer: string | null;
  check_digit_valid: boolean | null;
}

export interface AdapterInfo {
  port: string;
  adapter: string | null;
  protocol: string;
  protocol_id: string;
  battery_voltage: number | null;
}

export interface Recording {
  id: number;
  name: string;
  sensors: string[];
  started: number;
  auto?: boolean;
}

export interface HubState {
  connection: ConnectionState;
  message: string | null;
  info: AdapterInfo | null;
  vin: VinInfo | null;
  connected_at: number | null;
  busy: string | null;
  settings: Settings;
  recording: Recording | null;
  rate_hz: number;
  events_rev: number;
  driving: boolean;
  version?: string;
  dtc_source?: string;
}

export interface EcuCodes {
  ecu: string;
  response_id: string | null;
  codes: string[];
}

export interface EcuStatus {
  ecu: string;
  response_id: string | null;
  mil_on: boolean;
  dtc_count: number;
}

export interface Status {
  mil_on: boolean;
  dtc_count: number;
  engine_type: string | null;
  per_ecu: EcuStatus[];
}

export interface Monitor {
  monitor: string;
  complete: boolean;
}

export interface Readiness {
  monitors: Monitor[];
  all_complete: boolean | null;
}

export interface Reading {
  name: string;
  description: string;
  value: number | string | null;
  unit: string | null;
  text: string | null;
}

export interface FreezeFrame {
  trigger_code: string | null;
  values: Reading[];
}

export interface Cause {
  likelihood: "high" | "medium" | "low" | null;
  cause: string;
}

export interface CodeInfo {
  code: string;
  system: string;
  scope: "generic" | "manufacturer";
  title: string | null;
  description: string | null;
  causes: Cause[];
  symptoms: string[];
  repair: {
    difficulty: "easy" | "medium" | "hard" | string | null;
    diy: boolean | null;
    eur: [number, number] | null;
    hours: [number, number] | null;
  } | null;
  flags: {
    mil?: boolean;
    emissions_relevant?: boolean;
    drive_cycle_required?: boolean;
    limp_mode_possible?: boolean;
  };
  related: string[];
  source: string | null;
}

export interface Scan {
  id: number;
  ts: number;
  info: AdapterInfo;
  vin: VinInfo | null;
  status: Status;
  codes: Record<CodeKind, EcuCodes[]>;
  readiness: Readiness;
  freeze_frame: FreezeFrame | null;
  explanations: Record<string, CodeInfo>;
  type?: "scan" | "used_car";
  since_clear?: { km: number | null; warmups: number | null };
  used_car?: UsedCar;
}

export interface ScanSummary {
  id: number;
  ts: number;
  vin: string | null;
  mil_on: boolean;
  dtc_count: number;
  codes: { code: string; kind: CodeKind; ecu: string }[];
  type: "scan" | "used_car";
}

export interface SensorMeta {
  name: string;
  description: string;
  label: string;
  min: number | null;
  max: number | null;
  warn: number | null;
  warn_low: number | null;
  decimals: number;
  group: string;
}

export interface RecordingSummary {
  id: number;
  name: string;
  started: number;
  ended: number | null;
  vin: string | null;
  sensors: string[];
  sample_count: number;
  auto: boolean;
}

export interface RecordingDetail extends RecordingSummary {
  series: Record<string, [number, number | null][]>;
}

export interface LibraryItem {
  code: string;
  title: string;
  limp_mode: boolean;
  difficulty: string | null;
}

export interface Sample {
  t: number;
  value: number | null;
  unit: string | null;
  text: string | null;
}

// --- repair check (dashlight/web/repair.py) ---------------------------------------------
export type RepairVerdict = "watching" | "returned" | "passed" | "superseded";

export interface RepairData {
  codes_before: string[];
  source: "dashlight" | "detected";
  checks: { t: number; codes: Record<string, CodeKind[]>; km: number | null }[];
  drives: number;
  engine_s: number;
  verdict: RepairVerdict;
  verdict_ts: number | null;
  returned: { code: string; kinds: CodeKind[]; t: number; km: number | null }[];
}

export interface RepairEvent {
  id: number;
  ts: number;
  vin: string | null;
  type: "clear" | "clear_detected";
  data: RepairData;
}

// --- used-car check (dashlight/web/usedcar.py) --------------------------------------------
export type Severity = "ok" | "info" | "ask" | "red";
export type UsedCarVerdict = "ok" | "ask" | "red";

export interface UsedCarFinding {
  id: string;
  severity: Severity;
  value: unknown;
}

export interface UsedCar {
  extras: Record<string, number | null>;
  papers_vin: string | null;
  assessment: { verdict: UsedCarVerdict; findings: UsedCarFinding[]; not_reported: string[] };
}

export interface UsedCarResult {
  scan_id: number;
  used_car: UsedCar;
  scan: Scan;
}
