import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Cpu,
  Database,
  Download,
  RefreshCw,
  ShieldCheck,
  Trash2,
  UserCheck,
} from "lucide-react";
import { api } from "../lib/api";
import { AIProviderSetupForm } from "../components/AIProviderSetupForm";
import { useAuth } from "../context/AuthContext";
import type { AIProviderStatus, HealthStatus, SystemMonitoringReport, User } from "../types";

interface SettingsViewProps {
  user: User;
  health: HealthStatus | null;
  aiStatus: AIProviderStatus | null;
  onRefreshDiagnostics: () => Promise<void>;
}

export const SettingsView: React.FC<SettingsViewProps> = ({
  user,
  health,
  aiStatus,
  onRefreshDiagnostics,
}) => {
  const { updatePhoneNumber } = useAuth();
  const [monitoring, setMonitoring] = useState<SystemMonitoringReport | null>(null);
  const [phoneInput, setPhoneInput] = useState<string>(user.phone_number ?? "");
  const [savingPhone, setSavingPhone] = useState(false);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);

  useEffect(() => {
    setPhoneInput(user.phone_number ?? "");
  }, [user.phone_number]);

  const loadMonitoring = useCallback(async () => {
    try {
      const m = await api.getSystemMonitoring();
      setMonitoring(m);
    } catch {
      // ignore if offline
    }
  }, []);

  useEffect(() => {
    loadMonitoring();
  }, [loadMonitoring]);

  const handleRefreshAll = async () => {
    setActionErr(null);
    try {
      await onRefreshDiagnostics();
      await loadMonitoring();
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : "Failed to refresh telemetry.");
    }
  };

  const handleExportBackup = async () => {
    setActionErr(null);
    try {
      const data = await api.exportSystemBackup();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `barbarik_user_backup_${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setActionMsg("User-scoped project backup JSON downloaded.");
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : "Failed to export backup.");
    }
  };

  const handleStorageCleanup = async () => {
    setActionErr(null);
    try {
      const res = await api.cleanupSystemStorage();
      setActionMsg(`Storage cleanup finished: ${res.cleaned_files} orphaned file(s) removed (${res.reclaimed_bytes} B reclaimed).`);
      await loadMonitoring();
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : "Failed to run storage cleanup.");
    }
  };

  const handleSavePhone = async (e: React.FormEvent) => {
    e.preventDefault();
    setActionErr(null);
    setActionMsg(null);
    setSavingPhone(true);
    try {
      const updated = await updatePhoneNumber(phoneInput.trim() || null);
      setActionMsg(
        updated.phone_number
          ? `Recovery phone number saved: ${updated.phone_number}`
          : "Recovery phone number cleared."
      );
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : "Failed to update recovery phone number.");
    } finally {
      setSavingPhone(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white">Platform Settings, Monitoring &amp; Backups</h1>
          <p className="text-xs text-slate-400">
            Inspect active engineer profile, database connectivity, error monitoring, failed tasks, security posture, and backups.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={handleExportBackup}
            className="inline-flex items-center gap-1.5 rounded-xl border border-gold-500/40 bg-gold-500/10 px-3.5 py-2 text-xs font-medium text-gold-300 hover:bg-gold-500/20"
          >
            <Download className="h-3.5 w-3.5" />
            Export My Backup
          </button>
          <button
            type="button"
            onClick={handleStorageCleanup}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-obsidian-900 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-obsidian-800"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Cleanup Orphaned Storage
          </button>
          <button
            type="button"
            onClick={handleRefreshAll}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 bg-obsidian-900 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-obsidian-800"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh Telemetry
          </button>
        </div>
      </div>

      {actionMsg && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-200">
          {actionMsg}
        </div>
      )}
      {actionErr && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
          {actionErr}
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <section className="panel-surface space-y-3 rounded-2xl p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
            <UserCheck className="h-4 w-4 text-gold-400" />
            Engineer Profile
          </h2>
          <dl className="space-y-2 text-xs">
            <div className="flex justify-between border-b border-slate-800/70 pb-1.5">
              <dt className="text-slate-400">Name</dt>
              <dd className="font-medium text-slate-100">{user.full_name}</dd>
            </div>
            <div className="flex justify-between border-b border-slate-800/70 pb-1.5">
              <dt className="text-slate-400">Email</dt>
              <dd className="font-mono text-slate-200">{user.email}</dd>
            </div>
            <div className="flex justify-between border-b border-slate-800/70 pb-1.5">
              <dt className="text-slate-400">Organization</dt>
              <dd className="text-slate-200">{user.organization || "Independent"}</dd>
            </div>
            <div className="flex justify-between border-b border-slate-800/70 pb-1.5">
              <dt className="text-slate-400">Recovery Phone</dt>
              <dd className="font-mono text-slate-200">{user.phone_number || "Not set"}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Account ID</dt>
              <dd className="font-mono text-[11px] text-slate-400">{user.id}</dd>
            </div>
          </dl>
          <form onSubmit={handleSavePhone} className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-800/70 pt-3">
            <input
              type="tel"
              value={phoneInput}
              onChange={(e) => setPhoneInput(e.target.value)}
              placeholder="+919876543210"
              className="min-w-[180px] flex-1 rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={savingPhone}
              className="rounded-xl border border-gold-500/40 bg-gold-500/10 px-3 py-1.5 text-xs font-medium text-gold-300 hover:bg-gold-500/20 disabled:opacity-60"
            >
              {savingPhone ? "Saving..." : "Save Recovery Phone"}
            </button>
          </form>
        </section>

        <section className="panel-surface space-y-3 rounded-2xl p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Database className="h-4 w-4 text-electric-400" />
            Backend, Database &amp; Storage Health
          </h2>
          {health ? (
            <dl className="space-y-2 text-xs">
              <div className="flex justify-between border-b border-slate-800/70 pb-1.5">
                <dt className="text-slate-400">API Status</dt>
                <dd className="font-mono text-emerald-300">{health.status.toUpperCase()}</dd>
              </div>
              <div className="flex justify-between border-b border-slate-800/70 pb-1.5">
                <dt className="text-slate-400">Database Dialect</dt>
                <dd className="font-mono text-slate-100">{health.database_dialect.toUpperCase()}</dd>
              </div>
              <div className="flex justify-between border-b border-slate-800/70 pb-1.5">
                <dt className="text-slate-400">Connection Probe</dt>
                <dd
                  className={`font-mono ${
                    health.database_connected ? "text-emerald-300" : "text-rose-300"
                  }`}
                >
                  {health.database_connected ? "CONNECTED" : "DISCONNECTED"}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-400">User Vault Storage</dt>
                <dd className="font-mono text-slate-200">
                  {monitoring
                    ? `${monitoring.service_health.user_file_count} file(s) · ${(monitoring.service_health.user_storage_bytes / 1024).toFixed(1)} KB`
                    : health.storage_backend}
                </dd>
              </div>
            </dl>
          ) : (
            <p className="text-xs text-slate-400">Telemetry unavailable.</p>
          )}
        </section>

        <section className="panel-surface space-y-3 rounded-2xl p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Cpu className="h-4 w-4 text-gold-400" />
            AI Provider Configuration
          </h2>
          <p className="text-xs text-slate-400">
            API keys are stored exclusively on the backend in environment variables and are never
            exposed to the browser.
          </p>
          <div className="space-y-1 rounded-xl border border-slate-800 bg-obsidian-950 p-3 text-xs">
            <div className="flex justify-between">
              <span className="text-slate-400">Active Provider</span>
              <span className="font-mono text-slate-100">
                {aiStatus?.active_provider || "none"}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Configured</span>
              <span
                className={`font-mono ${
                  aiStatus?.configured ? "text-emerald-300" : "text-amber-300"
                }`}
              >
                {aiStatus?.configured ? "YES" : "NO"}
              </span>
            </div>
            <p className="pt-1 text-[11px] text-slate-400">{aiStatus?.setup_hint}</p>
          </div>
          <AIProviderSetupForm
            aiStatus={aiStatus}
            onConfigured={async () => {
              await onRefreshDiagnostics();
            }}
          />
        </section>

        <section className="panel-surface space-y-3 rounded-2xl p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
            <ShieldCheck className="h-4 w-4 text-electric-400" />
            Security Architecture
          </h2>
          <ul className="space-y-1.5 text-xs text-slate-300">
            <li>• Argon2id password hashing with per-user cryptographic salts</li>
            <li>• Signed HS256 JWT authentication + security response headers</li>
            <li>• Strict per-owner project, file, and agent data isolation</li>
            <li>• Secret redaction on AI agent audit logs &amp; portable backups</li>
          </ul>
        </section>
      </div>

      {/* Error Monitoring & Failed Task Tracking */}
      {monitoring && (
        <section className="panel-surface space-y-3 rounded-2xl p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Activity className="h-4 w-4 text-electric-300" />
            Centralized Error Monitoring &amp; Failed Job Tracking
          </h2>
          <div className="grid gap-3 md:grid-cols-3">
            <div className="rounded-xl border border-slate-800 bg-obsidian-950 p-3">
              <div className="mb-1.5 font-semibold text-slate-200">
                Recent API Errors ({monitoring.recent_api_errors.length})
              </div>
              <div className="max-h-36 space-y-1 overflow-y-auto font-mono text-[10px]">
                {monitoring.recent_api_errors.length === 0 ? (
                  <div className="text-emerald-400">No 5xx API errors recorded.</div>
                ) : (
                  monitoring.recent_api_errors.map((e, i) => (
                    <div key={i} className="text-rose-300">
                      [{e.code}] {e.path} — {e.message}
                    </div>
                  ))
                )}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-obsidian-950 p-3">
              <div className="mb-1.5 font-semibold text-slate-200">
                Failed Simulations ({monitoring.failed_simulations.length})
              </div>
              <div className="max-h-36 space-y-1 overflow-y-auto font-mono text-[10px]">
                {monitoring.failed_simulations.length === 0 ? (
                  <div className="text-emerald-400">No failed simulation runs.</div>
                ) : (
                  monitoring.failed_simulations.map((s) => (
                    <div key={s.id} className="text-amber-300">
                      {s.name} ({s.domain}): {s.error}
                    </div>
                  ))
                )}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-obsidian-950 p-3">
              <div className="mb-1.5 font-semibold text-slate-200">
                Failed Agent Tasks ({monitoring.failed_agent_tasks.length})
              </div>
              <div className="max-h-36 space-y-1 overflow-y-auto font-mono text-[10px]">
                {monitoring.failed_agent_tasks.length === 0 ? (
                  <div className="text-emerald-400">No failed agent tasks.</div>
                ) : (
                  monitoring.failed_agent_tasks.map((t) => (
                    <div key={t.id} className="text-rose-300">
                      {t.agent_id}: {t.error}
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </section>
      )}
    </div>
  );
};
