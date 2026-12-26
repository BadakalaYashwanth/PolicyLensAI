"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, AlertCircle, LogIn, UserPlus } from "lucide-react";
import { api, usingMockApi } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("register");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "register") {
        await api.register(email.trim(), password);
      } else {
        await api.login(email.trim(), password);
      }
      router.push("/");
      router.refresh();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Authentication failed. Please check your details and try again.",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <h2 className="page-heading">Welcome to PolicyLens AI</h2>
      <p className="page-sub">
        Sign in with your account so your uploaded policies stay private to you.
      </p>

      {usingMockApi && (
        <div className="notice" role="note">
          <span aria-hidden="true">🧪</span>
          <span>
            <strong>Development mode:</strong> no backend is connected, so sign-in is
            mocked. Set <code>NEXT_PUBLIC_API_BASE_URL</code> to use real accounts
            (Step 3 backend).
          </span>
        </div>
      )}

      <section className="card" style={{ maxWidth: 480 }} aria-labelledby="auth-heading">
        <div style={{ display: "flex", gap: 8, marginBottom: 20 }} role="tablist" aria-label="Sign in or create account">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "register"}
            className={`btn btn-sm ${mode === "register" ? "btn-primary" : "btn-secondary"}`}
            style={{ width: "auto", flex: 1 }}
            onClick={() => setMode("register")}
          >
            <UserPlus size={16} aria-hidden="true" /> Create account
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "login"}
            className={`btn btn-sm ${mode === "login" ? "btn-primary" : "btn-secondary"}`}
            style={{ width: "auto", flex: 1 }}
            onClick={() => setMode("login")}
          >
            <LogIn size={16} aria-hidden="true" /> Sign in
          </button>
        </div>

        <h3 id="auth-heading" className="sr-only">
          {mode === "register" ? "Create account" : "Sign in"}
        </h3>

        <form onSubmit={submit}>
          <div className="field">
            <label htmlFor="auth-email" className="field-label">Email address</label>
            <input
              id="auth-email"
              type="email"
              className="input"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              autoComplete="email"
              required
            />
          </div>
          <div className="field">
            <label htmlFor="auth-password" className="field-label">Password</label>
            <input
              id="auth-password"
              type="password"
              className="input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === "register" ? "At least 8 characters" : "Your password"}
              autoComplete={mode === "register" ? "new-password" : "current-password"}
              required
              minLength={mode === "register" ? 8 : undefined}
            />
          </div>

          {error && (
            <p className="field-error" role="alert" style={{ marginBottom: 14 }}>
              <AlertCircle size={16} aria-hidden="true" /> {error}
            </p>
          )}

          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? (
              <>
                <Loader2 size={17} aria-hidden="true" /> Please wait…
              </>
            ) : mode === "register" ? (
              "Create account and continue"
            ) : (
              "Sign in and continue"
            )}
          </button>
        </form>

        <p style={{ color: "var(--text-secondary)", fontSize: "0.88rem" }}>
          Your documents are linked to your account and are never shown to other users.
        </p>
      </section>
    </>
  );
}
