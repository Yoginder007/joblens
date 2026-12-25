"use client";

import { useState, type FormEvent, type ReactNode } from "react";
import { login, signup } from "@/lib/api";
import { getSession, saveLogin } from "@/lib/session";
import Icon from "./Icon";
import Modal from "./Modal";
import { Button } from "./ui/button";

export type AuthMode = "login" | "signup";

interface AuthModalProps {
  open: boolean;
  initialMode: AuthMode;
  onClose: () => void;
}

/** Log-in and sign-up box. */
export default function AuthModal({ open, initialMode, onClose }: AuthModalProps) {
  return (
    <Modal open={open} title="Your JobLens account" onClose={onClose}>
      <AuthForm initialMode={initialMode} onDone={onClose} />
    </Modal>
  );
}

function AuthForm({ initialMode, onDone }: { initialMode: AuthMode; onDone: () => void }) {
  const [mode, setMode] = useState(initialMode);
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isSignup = mode === "signup";

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const field = (name: string) => String(form.get(name) ?? "");
    const [email, password, name] = [field("email"), field("password"), field("name")];
    setBusy(true);
    setError(null);
    try {
      const result = isSignup
        ? await signup(email, name, password, getSession()?.token)
        : await login(email, password);
      saveLogin(result, true);
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
      setBusy(false);
    }
  };

  return (
    <>
      <div className="mb-6 flex gap-1 rounded-xl bg-muted p-1">
        {([["login", "Log in"], ["signup", "Sign up"]] as const).map(([value, label]) => (
          <button key={value} type="button" aria-pressed={mode === value}
            onClick={() => { setMode(value); setError(null); }}
            className={`flex-1 rounded-lg py-2 text-xs font-bold transition-colors ${
              mode === value ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"
            }`}>
            {label}
          </button>
        ))}
      </div>

      <form onSubmit={submit} className="space-y-4">
        {isSignup && (
          <Field label="Full name">
            <input type="text" name="name" required maxLength={255} autoComplete="name" className="field h-10" />
          </Field>
        )}
        <Field label="Email">
          <input type="email" name="email" required maxLength={255} placeholder="you@example.com"
            autoComplete={isSignup ? "email" : "username"} className="field h-10" />
        </Field>
        <Field label={isSignup ? "Password (at least 8 characters)" : "Password"}>
          <span className="relative block">
            <input type={showPassword ? "text" : "password"} name="password" required maxLength={128}
              minLength={isSignup ? 8 : undefined}
              autoComplete={isSignup ? "new-password" : "current-password"} className="field h-10 pr-11" />
            <button type="button" onClick={() => setShowPassword(!showPassword)} aria-label="Show password" aria-pressed={showPassword}
              className="absolute right-1 top-1/2 flex size-8 -translate-y-1/2 items-center justify-center rounded-md text-muted-foreground hover:text-foreground">
              <Icon name={showPassword ? "hide" : "show"} />
            </button>
          </span>
        </Field>
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        <Button type="submit" size="lg" disabled={busy} className="h-11 w-full font-bold">
          {busy ? (isSignup ? "Creating your account…" : "Logging in…") : isSignup ? "Create account" : "Log in"}
        </Button>
      </form>
    </>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-xs font-medium text-muted-foreground">{label}</span>
      {children}
    </label>
  );
}
