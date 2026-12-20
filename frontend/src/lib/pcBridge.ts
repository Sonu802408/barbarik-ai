const PC_AGENT_BASE = "http://127.0.0.1:8765";

export interface PcAgentResult {
  action?: string;
  ok?: boolean;
  online?: boolean;
  error?: string;
  hostname?: string;
  username?: string;
  os?: string;
  cpu_name?: string;
  cpu_load_percent?: number;
  ram_used_gb?: number;
  ram_total_gb?: number;
  battery_percent?: number | null;
  battery_charging?: boolean | null;
  wifi_ssid?: string | null;
  disks?: Array<{ drive: string; free_gb: number; total_gb: number }>;
  processes?: Array<{ name: string; pid: number; memory_mb: number }>;
  path?: string;
  entries?: Array<{ name: string; type: string; size_bytes: number }>;
  launched?: string;
  volume_percent?: number;
  muted?: boolean;
  brightness_percent?: number;
  image_base64?: string;
  mime_type?: string;
  width?: number;
  height?: number;
  message?: string;
}

export async function checkLocalPcAgent(): Promise<PcAgentResult | null> {
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 1400);
    const resp = await fetch(`${PC_AGENT_BASE}/status`, {
      signal: controller.signal,
    });
    clearTimeout(timer);
    if (!resp.ok) return null;
    return (await resp.json()) as PcAgentResult;
  } catch {
    return null;
  }
}

export async function executeOnLocalPcAgent(
  action: string,
  params: Record<string, unknown> = {}
): Promise<PcAgentResult> {
  const resp = await fetch(`${PC_AGENT_BASE}/execute`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, params }),
  });
  const data = (await resp.json()) as PcAgentResult;
  if (!resp.ok) {
    throw new Error(data.error || `PC Agent failed (${resp.status})`);
  }
  return data;
}
