// API response types

export interface StatusResponse {
  state: string;
  endpoint_name: string;
  latency_ms: number;
  raw: Record<string, unknown>;
}

export interface ReplicaStatusResponse {
  state: string;
  endpoint_name: string;
  endpoint_type: string;
  host: string;
  min_cu: number;
  max_cu: number;
  suspend_timeout: string;
  latency_ms: number;
}

export interface WakeTestResponse {
  initial_status: string;
  final_status: string;
  latency_ms: number;
  data_api_latency_ms: number;
  row_count: number;
  rows: Record<string, unknown>[];
  query: string;
  endpoint: string;
  endpoint_host: string;
  success: boolean;
}

export interface InsertResponse {
  success: boolean;
  data: Record<string, unknown> | Record<string, unknown>[];
  latency_ms: number;
  query: string;
}

export interface Customer {
  id: number;
  name: string;
  email: string;
  tier: string;
  loyalty_points: number;
}

export interface Order {
  id: number;
  customer_id: number;
  total: number;
  status: string;
  created_at: string;
}

export interface ListResponse<T> {
  data: T[];
  latency_ms: number;
  query: string;
}

export interface EndpointInfo {
  name: string;
  label: string;
  state: string;
  endpoint_type: string;
  host: string;
  min_cu: number;
  max_cu: number;
  suspend_timeout: string;
}

export interface AllEndpointsResponse {
  endpoints: EndpointInfo[];
}

export type EndpointState =
  | "ACTIVE"
  | "IDLE"
  | "STARTING"
  | "STOPPING"
  | "UNKNOWN";

export interface LoadTestHistoryPoint {
  timestamp: number;
  phase: string;
  queries_per_sec: number;
  total_queries: number;
  total_errors: number;
  avg_latency_ms: number;
  p50_latency_ms: number;
  p99_latency_ms: number;
  endpoint_state: string;
  min_cu: number;
  max_cu: number;
  active_cu: number;
}

export interface LoadTestStatus {
  running: boolean;
  alive: boolean;
  phase: string;
  total_queries: number;
  total_errors: number;
  queries_per_sec: number;
  avg_latency_ms: number;
  p50_latency_ms: number;
  p99_latency_ms: number;
  endpoint_state: string;
  min_cu: number;
  max_cu: number;
  active_cu: number;
  elapsed_s: number;
  history: LoadTestHistoryPoint[];
}
