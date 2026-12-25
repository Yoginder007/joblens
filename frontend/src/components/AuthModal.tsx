"use client";

import { useRef, useState, type FormEvent } from "react";
import { Dialog } from "@base-ui/react/dialog";
import { motion } from "framer-motion";
import { login, signup } from "@/lib/api";
import { getSession, saveLogin } from "@/lib/session";

export type AuthMode = "login" | "signup";

interface AuthModalProps {
  open: boolean;
  initialMode: AuthMode;
  onClose: () => void;
}

/** Log-in and sign-up box. The dialog keeps the focus inside and closes with Escape. */
export default function AuthModal({ open, initialMode, onClose }: AuthModalProps) {
  const box = useRef<HTMLDivElement>(null);
  return (
    <Dialog.Root open={open} onOpenChange={(next) => !next && onClose()}>
      <Dialog.Portal>
        <Dialog.Backdrop className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm transition-opacity duration-200 data-ending-style:opacity-0 data-starting-style:opacity-0" />
        <Dialog.Popup ref={box}
          // Not on a phone: the keyboard would cover half of the box.
          initialFocus={(input) => input === "touch" || box.current?.querySelector("input")}
          className="fixed top-1/2 left-1/2 z-50 max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto glass-popover rounded-3xl p-7 outline-none transition duration-200 data-ending-style:scale-95 data-ending-style:opacity-0 data-starting-style:scale-95 data-starting-style:opacity-0">
          <div className="flex items-center justify-between mb-6">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-xl bg-primary flex items-center justify-center">
                <svg className="w-5 h-5 text-primary-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden>
                  <circle cx="11" cy="11" r="7" strokeWidth={2} strokeDasharray="3 3" />
                  <circle cx="11" cy="11" r="3" strokeWidth={2} />
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16.5 16.5L21 21" />
                </svg>
              </div>
              <Dialog.Title className="font-extrabold tracking-tight text-fg">Your JobLens account</Dialog.Title>
            </div>
            <Dialog.Close aria-label="Close"
              className="w-8 h-8 rounded-lg glass glass-hover flex items-center justify-center">
              <svg className="w-4 h-4 text-fg/70" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} aria-hidden>
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </Dialog.Close>
          </div>
          {/* Only there while the box is open, so nothing typed stays behind. */}
          <AuthForm initialMode={initialMode} onDone={onClose} />
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function AuthForm({ initialMode, onDone }: { initialMode: AuthMode; onDone: () => void }) {
  const [mode, setMode] = useState(initialMode);
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isSignup = mode === "signup";

  const switchTo = (next: AuthMode) => {
    setMode(next);
    setError(null);
  };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const field = (name: string) => String(new FormData(event.currentTarget).get(name) ?? "");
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
      <div className="relative flex bg-fg/[0.05] rounded-xl p-1 mb-6">
        {(["login", "signup"] as const).map((m) => (
          <button key={m} type="button" onClick={() => switchTo(m)} aria-pressed={mode === m}
            className={`relative flex-1 py-2 rounded-lg text-xs font-bold z-10 transition-colors ${
              mode === m ? "on-accent" : "text-muted-foreground hover:text-foreground"
            }`}>
            {mode === m && (
              <motion.div layoutId="authPill" className="absolute inset-0 bg-accent rounded-lg -z-10"
                transition={{ type: "spring", stiffness: 380, damping: 30 }} />
            )}
            {m === "login" ? "Log In" : "Sign Up"}
          </button>
        ))}
      </div>

      <form onSubmit={submit} className="space-y-3">
        {isSignup && (
          <Field label="Full name">
            <input type="text" name="name" required maxLength={255} autoComplete="name" className="input-glass" />
          </Field>
        )}
        <Field label="Email">
          <input type="email" name="email" required maxLength={255} placeholder="you@example.com"
            autoComplete={isSignup ? "email" : "username"} className="input-glass" />
        </Field>
        <Field label={isSignup ? "Password (at least 8 characters)" : "Password"}>
          <span className="relative block">
            <input type={showPassword ? "text" : "password"} name="password" required maxLength={128}
              minLength={isSignup ? 8 : undefined}
              autoComplete={isSignup ? "new-password" : "current-password"} className="input-glass pr-10" />
            <button type="button" onClick={() => setShowPassword((s) => !s)}
              className="absolute right-1 top-1/2 -translate-y-1/2 p-2 text-muted-foreground hover:text-foreground"
              aria-label="Show password" aria-pressed={showPassword}>
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} aria-hidden>
                {showPassword
                  ? <path strokeLinecap="round" strokeLinejoin="round" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88L3 3m6.88 6.88L21 21" />
                  : <><path strokeLinecap="round" strokeLinejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" /><path strokeLinecap="round" strokeLinejoin="round" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" /></>}
              </svg>
            </button>
          </span>
        </Field>

        {error && <p role="alert" className="text-xs text-destructive">{error}</p>}

        <button type="submit" disabled={busy}
          className="w-full py-3 rounded-2xl text-sm font-bold bg-primary text-primary-foreground mt-1 transition-colors
                     disabled:opacity-50 disabled:cursor-not-allowed hover:bg-primary/90">
          {busy ? (isSignup ? "Creating account…" : "Logging in…") : isSignup ? "Create account" : "Log in"}
        </button>
      </form>

      <p className="text-xs text-muted-foreground text-center mt-4">
        {isSignup ? "Already have an account? " : "New here? "}
        <button type="button" onClick={() => switchTo(isSignup ? "login" : "signup")}
          className="text-foreground font-semibold hover:underline">
          {isSignup ? "Log in" : "Create an account"}
        </button>
      </p>
    </>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="block text-xs font-medium text-muted-foreground mb-1.5">{label}</span>
      {children}
    </label>
  );
}
