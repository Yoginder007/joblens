"use client";

import { useState, type FormEvent } from "react";
import { forgotPassword, login, signup } from "@/lib/api";
import { useServer } from "@/lib/server";
import { getSession, saveLogin } from "@/lib/session";
import Modal from "./Modal";
import PasswordField from "./PasswordField";
import { Button } from "./ui/button";

const LABEL = "mb-1.5 block text-xs font-medium text-muted-foreground";
const BUTTONS = {
  login: ["Log in", "Logging in…"],
  signup: ["Create account", "Creating your account…"],
  forgot: ["Email me a link", "One moment…"],
} as const;

interface AuthModalProps {
  open: boolean;
  initialMode: "login" | "signup";
  onClose: () => void;
}

/** Log in, sign up, or ask for a new password. */
export default function AuthModal({ open, initialMode, onClose }: AuthModalProps) {
  return (
    <Modal open={open} title="Your JobLens account" onClose={onClose}>
      <AuthForm initialMode={initialMode} onDone={onClose} />
    </Modal>
  );
}

function AuthForm({ initialMode, onDone }: { initialMode: "login" | "signup"; onDone: () => void }) {
  const { health } = useServer();
  const [mode, setMode] = useState<keyof typeof BUTTONS>(initialMode);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [askedFor, setAskedFor] = useState<string | null>(null); // the address of a forgotten password

  const show = (next: typeof mode) => {
    setMode(next);
    setError(null);
    setAskedFor(null);
  };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const field = (name: string) => String(form.get(name) ?? "");
    const [email, password, name] = [field("email"), field("password"), field("name")];
    setBusy(true);
    setError(null);
    setAskedFor(null);
    try {
      if (mode === "forgot") {
        await forgotPassword(email);
        setAskedFor(email);
      } else {
        saveLogin(mode === "signup" ? await signup(email, name, password, getSession()?.token) : await login(email, password), true);
        onDone();
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    }
    setBusy(false);
  };

  return (
    <>
      <div className="mb-6 flex gap-1 rounded-xl bg-muted p-1">
        {([["login", "Log in"], ["signup", "Sign up"]] as const).map(([value, label]) => (
          <button key={value} type="button" aria-pressed={mode === value} onClick={() => show(value)}
            className={`flex-1 rounded-lg py-2 text-xs font-bold transition-colors ${
              mode === value ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"
            }`}>
            {label}
          </button>
        ))}
      </div>

      <form onSubmit={submit} className="space-y-4">
        {mode === "signup" && (
          <label className="block">
            <span className={LABEL}>Full name</span>
            <input type="text" name="name" required maxLength={255} autoComplete="name" className="field h-10" />
          </label>
        )}
        {mode === "forgot" && (
          <p className="text-sm text-muted-foreground">We send a link to your email address. With it you can choose a new password.</p>
        )}
        <label key="email" className="block">
          <span className={LABEL}>Email</span>
          <input type="email" name="email" required maxLength={255} placeholder="you@example.com"
            autoComplete={mode === "signup" ? "email" : "username"} className="field h-10" />
        </label>
        {mode !== "forgot" && <PasswordField isNew={mode === "signup"} />}
        {mode === "login" && health?.email_alerts && (
          <button type="button" className="-mt-1 block py-1 text-xs text-muted-foreground underline underline-offset-2 hover:text-foreground"
            onClick={(event) => {
              event.currentTarget.form?.querySelector<HTMLInputElement>("[name=email]")?.focus();
              show("forgot");
            }}>
            Forgot password?
          </button>
        )}
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        <p role="status" className="text-sm text-foreground empty:hidden">
          {askedFor && `If ${askedFor} has an account here, a link is on its way. It works for one hour. Please look in the spam folder too.`}
        </p>
        <Button type="submit" size="lg" disabled={busy} className="h-11 w-full font-bold">{BUTTONS[mode][busy ? 1 : 0]}</Button>
      </form>
    </>
  );
}
