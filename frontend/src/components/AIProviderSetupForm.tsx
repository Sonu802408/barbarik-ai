import React, { useEffect, useState } from "react";
import { CheckCircle2, KeyRound, Loader2 } from "lucide-react";
import { api, ApiError } from "../lib/api";
import type { AIProviderStatus } from "../types";

const DEFAULT_MODELS: Record<string, string> = {
  jarvis: "barbarik-jarvis-v1",
  gemini: "gemini-2.5-flash",
  openai: "gpt-4o-mini",
  anthropic: "claude-3-5-sonnet-latest",
  ollama: "llama3.1",
  none: "",
};

interface AIProviderSetupFormProps {
  aiStatus: AIProviderStatus | null;
  onConfigured?: (status: AIProviderStatus) => Promise<void> | void;
  compact?: boolean;
}

export const AIProviderSetupForm: React.FC<AIProviderSetupFormProps> = ({
  aiStatus,
  onConfigured,
  compact = false,
}) => {
  const initialProvider =
    aiStatus?.active_provider && aiStatus.active_provider !== "none"
      ? aiStatus.active_provider
      : "gemini";
  const [provider, setProvider] = useState<string>(initialProvider);
  const [model, setModel] = useState<string>(
    aiStatus?.model || DEFAULT_MODELS[initialProvider] || "gemini-2.5-flash"
  );
  const [apiKey, setApiKey] = useState<string>("");
  const [ollamaUrl, setOllamaUrl] = useState<string>("http://localhost:11434");
  const [saving, setSaving] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (aiStatus?.active_provider && aiStatus.active_provider !== "none") {
      setProvider(aiStatus.active_provider);
      setModel(aiStatus.model || DEFAULT_MODELS[aiStatus.active_provider] || "");
    }
  }, [aiStatus?.active_provider, aiStatus?.model]);

  const handleProviderChange = (nextProvider: string) => {
    setProvider(nextProvider);
    setModel(DEFAULT_MODELS[nextProvider] || "");
    setError(null);
    setSuccess(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setSaving(true);
    try {
      const updated = await api.updateAIConfig({
        provider,
        model: model.trim() || undefined,
        api_key: apiKey.trim() || undefined,
        ollama_base_url: provider === "ollama" ? ollamaUrl.trim() || undefined : undefined,
      });
      setApiKey("");
      setSuccess(
        updated.configured
          ? `Activated ${updated.active_provider} (${updated.model || "default"}). Live AI chat is ready.`
          : "AI provider set to disabled."
      );
      if (onConfigured) {
        await onConfigured(updated);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save AI provider configuration.");
    } finally {
      setSaving(false);
    }
  };

  const needsApiKey = provider === "gemini" || provider === "openai" || provider === "anthropic";

  return (
    <form onSubmit={handleSubmit} className={compact ? "space-y-2.5 pt-2" : "space-y-3 pt-2"}>
      <div className="grid gap-2.5 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-[11px] font-medium text-slate-300">Provider</label>
          <select
            value={provider}
            onChange={(e) => handleProviderChange(e.target.value)}
            className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-100 focus:border-electric-500 focus:outline-none"
          >
            <option value="jarvis">BARBARIK J.A.R.V.I.S. (Built-in Local AI — No Key Needed)</option>
            <option value="gemini">Google Gemini</option>
            <option value="openai">OpenAI</option>
            <option value="anthropic">Anthropic Claude</option>
            <option value="ollama">Ollama (Local LLM)</option>
            <option value="none">Disabled</option>
          </select>
        </div>

        <div>
          <label className="mb-1 block text-[11px] font-medium text-slate-300">Model</label>
          <input
            type="text"
            value={model}
            disabled={provider === "none"}
            onChange={(e) => setModel(e.target.value)}
            placeholder={DEFAULT_MODELS[provider] || "model name"}
            className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 font-mono text-xs text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none disabled:opacity-50"
          />
        </div>
      </div>

      {needsApiKey && (
        <div>
          <div className="mb-1 flex items-center justify-between gap-2">
            <label className="block text-[11px] font-medium text-slate-300">
              {provider.toUpperCase()} API Key
            </label>
            {provider === "gemini" && (
              <a
                href="https://aistudio.google.com/apikey"
                target="_blank"
                rel="noreferrer"
                className="text-[11px] text-electric-300 hover:underline"
              >
                Get free Gemini API key
              </a>
            )}
          </div>
          <div className="relative">
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={`Paste your ${provider} API key (saved only in backend/.env)`}
              className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 pr-9 text-xs text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
            />
            <KeyRound className="pointer-events-none absolute right-3 top-2.5 h-3.5 w-3.5 text-slate-500" />
          </div>
        </div>
      )}

      {provider === "ollama" && (
        <div>
          <label className="mb-1 block text-[11px] font-medium text-slate-300">
            Ollama Base URL
          </label>
          <input
            type="url"
            value={ollamaUrl}
            onChange={(e) => setOllamaUrl(e.target.value)}
            placeholder="http://localhost:11434"
            className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 font-mono text-xs text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
          />
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-[11px] text-rose-200">
          {error}
        </div>
      )}

      {success && (
        <div className="flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-[11px] text-emerald-200">
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
          <span>{success}</span>
        </div>
      )}

      <button
        type="submit"
        disabled={saving}
        className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-3.5 py-2 text-xs font-semibold text-obsidian-950 shadow-gold transition hover:brightness-110 disabled:opacity-60"
      >
        {saving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
        {saving ? "Saving..." : "Save & Activate Provider"}
      </button>
    </form>
  );
};
