import React, { useEffect, useState } from "react";
import { AlertCircle, ArrowLeft, ArrowRight, CheckCircle2, Cpu, KeyRound, Layers, Loader2, Lock, Phone, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api, ApiError } from "../lib/api";
import type { HealthStatus } from "../types";
import { BrandLogo } from "./BrandLogo";

export const AuthScreen: React.FC = () => {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register" | "reset">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [organization, setOrganization] = useState("");
  const [phoneNumber, setPhoneNumber] = useState("");
  const [resetStep, setResetStep] = useState<"request" | "confirm">("request");
  const [resetCode, setResetCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [devOtpHint, setDevOtpHint] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getHealth()
      .then(setHealth)
      .catch((err) => setHealthError(err instanceof Error ? err.message : "Backend unreachable"));
  }, []);

  const switchMode = (nextMode: "login" | "register" | "reset") => {
    setMode(nextMode);
    setError(null);
    setNotice(null);
    if (nextMode === "reset") {
      setResetStep("request");
      setResetCode("");
      setNewPassword("");
      setDevOtpHint(null);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else if (mode === "register") {
        await register({
          email,
          full_name: fullName,
          password,
          organization: organization.trim() || undefined,
          phone_number: phoneNumber.trim() || undefined,
        });
      } else if (resetStep === "request") {
        const res = await api.requestPhonePasswordReset({
          phone_number: phoneNumber.trim(),
          email: email.trim() || undefined,
        });
        setNotice(`${res.message} (Expires in ${res.expires_in_minutes} min)`);
        setDevOtpHint(res.dev_otp);
        setResetStep("confirm");
      } else {
        const res = await api.confirmPhonePasswordReset({
          phone_number: phoneNumber.trim(),
          code: resetCode.trim(),
          new_password: newPassword,
        });
        setMode("login");
        setPassword("");
        setResetStep("request");
        setResetCode("");
        setNewPassword("");
        setDevOtpHint(null);
        setNotice(res.message);
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Unable to reach authentication service.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="relative flex min-h-screen flex-col justify-center overflow-hidden bg-obsidian-950 bg-engineering-grid px-4 py-10">
      <div className="pointer-events-none absolute -top-40 left-1/2 h-96 w-[44rem] -translate-x-1/2 rounded-full bg-electric-500/10 blur-3xl" />
      <div className="pointer-events-none absolute bottom-0 right-0 h-72 w-96 rounded-full bg-gold-500/10 blur-3xl" />

      <div className="relative mx-auto grid w-full max-w-5xl gap-8 lg:grid-cols-12 lg:items-center">
        <div className="space-y-6 lg:col-span-6">
          <BrandLogo />
          <div className="space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-gold-500/30 bg-gold-500/10 px-3 py-1 text-xs font-medium text-gold-300">
              <Cpu className="h-3.5 w-3.5" />
              Universal Gadget Engineering Platform — Step 1 Foundation
            </div>
            <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
              From Imagination to{" "}
              <span className="bg-gradient-to-r from-gold-300 via-gold-400 to-electric-400 bg-clip-text text-transparent">
                Engineering Reality.
              </span>
            </h1>
            <p className="text-sm leading-relaxed text-slate-400">
              Design, architect, and manage hardware products of any domain—smartphones,
              wearables, robotics, IoT nodes, audio gear, or completely original inventions—inside a
              unified engineering workspace.
            </p>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="panel-surface rounded-xl p-3.5">
              <div className="flex items-center gap-2 text-xs font-semibold text-electric-300">
                <Layers className="h-4 w-4" />
                Modular Core Architecture
              </div>
              <p className="mt-1.5 text-xs text-slate-400">
                Extensible project schemas, 3D viewport stage, safe artifact storage, and 10
                future module contracts.
              </p>
            </div>
            <div className="panel-surface rounded-xl p-3.5">
              <div className="flex items-center gap-2 text-xs font-semibold text-gold-300">
                <ShieldCheck className="h-4 w-4" />
                Zero-Trust Engineering Vault
              </div>
              <p className="mt-1.5 text-xs text-slate-400">
                Argon2id credential hashing, JWT session security, and isolated per-project
                artifact storage.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs text-slate-400">
            <span className="inline-flex items-center gap-2 rounded-lg border border-slate-800 bg-obsidian-900/90 px-3 py-1.5 font-mono">
              <span
                className={`h-2 w-2 rounded-full ${
                  health?.database_connected ? "bg-emerald-400" : "bg-rose-400"
                }`}
              />
              {health
                ? `API Online · DB: ${health.database_dialect.toUpperCase()} (${
                    health.database_connected ? "Connected" : "Disconnected"
                  })`
                : healthError
                ? `API Offline (${healthError})`
                : "Checking backend telemetry..."}
            </span>
          </div>
        </div>

        <div className="lg:col-span-6">
          <div className="panel-surface gold-accent-border rounded-2xl p-6 shadow-2xl sm:p-8">
            <div className="mb-6 flex rounded-xl border border-slate-800 bg-obsidian-950 p-1">
              <button
                type="button"
                onClick={() => switchMode("login")}
                className={`flex-1 rounded-lg py-2 text-xs font-semibold tracking-wide transition ${
                  mode === "login"
                    ? "bg-obsidian-800 text-gold-300 shadow-sm border border-gold-500/30"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                Sign In to Workspace
              </button>
              <button
                type="button"
                onClick={() => switchMode("register")}
                className={`flex-1 rounded-lg py-2 text-xs font-semibold tracking-wide transition ${
                  mode === "register"
                    ? "bg-obsidian-800 text-electric-300 shadow-sm border border-electric-500/30"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                Create Engineer Account
              </button>
            </div>

            {notice && (
              <div className="mb-4 flex items-start gap-2.5 rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-200">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                <div>
                  <p>{notice}</p>
                  {devOtpHint && (
                    <p className="mt-1 font-mono text-emerald-100">
                      Local Dev Code: <span className="font-bold tracking-widest">{devOtpHint}</span>
                    </p>
                  )}
                </div>
              </div>
            )}

            {error && (
              <div className="mb-4 flex items-start gap-2.5 rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === "reset" ? (
                <>
                  <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                    <div className="flex items-center gap-2 text-xs font-semibold text-gold-300">
                      <KeyRound className="h-4 w-4" />
                      Reset Password via Phone Number
                    </div>
                    <button
                      type="button"
                      onClick={() => switchMode("login")}
                      className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-slate-200"
                    >
                      <ArrowLeft className="h-3.5 w-3.5" />
                      Back to Sign In
                    </button>
                  </div>

                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-slate-300">
                      Registered Phone Number
                    </label>
                    <div className="relative">
                      <input
                        type="tel"
                        required
                        disabled={resetStep === "confirm"}
                        value={phoneNumber}
                        onChange={(e) => setPhoneNumber(e.target.value)}
                        placeholder="+919876543210"
                        className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3.5 py-2.5 pr-10 text-sm text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none disabled:opacity-60"
                      />
                      <Phone className="pointer-events-none absolute right-3 top-3 h-4 w-4 text-slate-500" />
                    </div>
                  </div>

                  {resetStep === "request" ? (
                    <div>
                      <label className="mb-1.5 block text-xs font-medium text-slate-300">
                        Account Email <span className="text-slate-500">(optional verification)</span>
                      </label>
                      <input
                        type="email"
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        placeholder="engineer@company.com"
                        className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
                      />
                    </div>
                  ) : (
                    <>
                      <div>
                        <label className="mb-1.5 block text-xs font-medium text-slate-300">
                          6-Digit Verification Code
                        </label>
                        <input
                          type="text"
                          required
                          minLength={4}
                          maxLength={12}
                          value={resetCode}
                          onChange={(e) => setResetCode(e.target.value)}
                          placeholder="Enter 6-digit code"
                          className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3.5 py-2.5 font-mono text-sm tracking-widest text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
                        />
                      </div>

                      <div>
                        <label className="mb-1.5 block text-xs font-medium text-slate-300">
                          New Password <span className="text-slate-500">(min 8 chars)</span>
                        </label>
                        <div className="relative">
                          <input
                            type="password"
                            required
                            minLength={8}
                            value={newPassword}
                            onChange={(e) => setNewPassword(e.target.value)}
                            placeholder="••••••••••••"
                            className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3.5 py-2.5 pr-10 text-sm text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
                          />
                          <Lock className="pointer-events-none absolute right-3 top-3 h-4 w-4 text-slate-500" />
                        </div>
                      </div>

                      <button
                        type="button"
                        onClick={() => {
                          setResetStep("request");
                          setResetCode("");
                          setError(null);
                        }}
                        className="text-xs text-electric-300 hover:text-electric-200"
                      >
                        Change phone number or request a new code
                      </button>
                    </>
                  )}

                  <button
                    type="submit"
                    disabled={submitting}
                    className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-4 py-2.5 text-sm font-semibold text-obsidian-950 shadow-gold transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {submitting ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Processing...
                      </>
                    ) : (
                      <>
                        {resetStep === "request" ? "Send Verification Code" : "Update Password"}
                        <ArrowRight className="h-4 w-4" />
                      </>
                    )}
                  </button>
                </>
              ) : (
                <>
                  {mode === "register" && (
                    <>
                      <div>
                        <label className="mb-1.5 block text-xs font-medium text-slate-300">
                          Full Name
                        </label>
                        <input
                          type="text"
                          required
                          minLength={2}
                          value={fullName}
                          onChange={(e) => setFullName(e.target.value)}
                          placeholder="e.g. Vikram Rao"
                          className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
                        />
                      </div>
                      <div>
                        <label className="mb-1.5 block text-xs font-medium text-slate-300">
                          Organization / Lab <span className="text-slate-500">(optional)</span>
                        </label>
                        <input
                          type="text"
                          value={organization}
                          onChange={(e) => setOrganization(e.target.value)}
                          placeholder="e.g. Barbarik Hardware Lab"
                          className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
                        />
                      </div>
                      <div>
                        <label className="mb-1.5 block text-xs font-medium text-slate-300">
                          Recovery Phone Number <span className="text-slate-500">(optional, for password reset)</span>
                        </label>
                        <input
                          type="tel"
                          value={phoneNumber}
                          onChange={(e) => setPhoneNumber(e.target.value)}
                          placeholder="+919876543210"
                          className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
                        />
                      </div>
                    </>
                  )}

                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-slate-300">
                      Work Email
                    </label>
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="engineer@company.com"
                      className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
                    />
                  </div>

                  <div>
                    <div className="mb-1.5 flex items-center justify-between">
                      <label className="block text-xs font-medium text-slate-300">
                        Password {mode === "register" && <span className="text-slate-500">(min 8 chars)</span>}
                      </label>
                      {mode === "login" && (
                        <button
                          type="button"
                          onClick={() => switchMode("reset")}
                          className="text-xs font-medium text-electric-300 hover:text-electric-200"
                        >
                          Forgot password? Reset by phone
                        </button>
                      )}
                    </div>
                    <div className="relative">
                      <input
                        type="password"
                        required
                        minLength={mode === "register" ? 8 : 1}
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        placeholder="••••••••••••"
                        className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3.5 py-2.5 pr-10 text-sm text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
                      />
                      <Lock className="pointer-events-none absolute right-3 top-3 h-4 w-4 text-slate-500" />
                    </div>
                  </div>

                  <button
                    type="submit"
                    disabled={submitting}
                    className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-4 py-2.5 text-sm font-semibold text-obsidian-950 shadow-gold transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {submitting ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Authenticating...
                      </>
                    ) : (
                      <>
                        {mode === "login" ? "Enter Engineering Studio" : "Initialize Engineer Account"}
                        <ArrowRight className="h-4 w-4" />
                      </>
                    )}
                  </button>
                </>
              )}
            </form>
          </div>
        </div>
      </div>
    </div>
  );
};
