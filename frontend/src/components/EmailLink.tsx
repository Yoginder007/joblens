"use client";

import { useState, useSyncExternalStore, type FormEvent } from "react";
import Link from "next/link";
import { confirmEmail, resetPassword, stopAlertFromEmail } from "@/lib/api";
import { saveLogin } from "@/lib/session";
import { useHydrated } from "@/lib/useHydrated";
import Hero from "./Hero";
import PasswordField from "./PasswordField";
import Problem from "./Problem";
import { Button, buttonVariants } from "./ui/button";
import WhenAwake from "./WhenAwake";

interface EmailedLink {
  title: string;
  text: string;
  button: string;
  asksForPassword?: boolean;
  act: (token: string, password: string) => Promise<void>;
  done: string;
}

/* The links in our emails: /email#confirm=<token>, #reset=<token> and #stop=<secret>.
 * The part after # is never sent to a server, so it can't end up in a log. Nothing
 * happens before the button is pressed: mail scanners open every link. */
const LINKS: Record<string, EmailedLink> = {
  confirm: {
    title: "Confirm your email",
    text: "Press the button to confirm that this email address is yours. After that, your job alerts can reach you.",
    button: "Confirm my email",
    act: confirmEmail,
    done: "Thank you, your email is confirmed. New matches will come to you.",
  },
  reset: {
    title: "Choose a new password",
    text: "With it you can log in again.",
    button: "Save my new password",
    asksForPassword: true,
    act: async (token, password) => { saveLogin(await resetPassword(token, password), true); },
    done: "Your new password is saved, and you're logged in. All other devices have to log in again.",
  },
  stop: {
    title: "Stop this alert",
    text: "Press the button to stop this job alert. You won't get emails for it any more.",
    button: "Stop this alert",
    act: stopAlertFromEmail,
    done: "This alert is stopped. You can create a new one with your matches at any time.",
  },
};

function watchHash(listener: () => void): () => void {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
}

export default function EmailLink() {
  const ready = useHydrated();
  const hash = useSyncExternalStore(watchHash, () => window.location.hash, () => "");
  const [, kind, token] = /^#(confirm|reset|stop)=([\w.~-]+)$/.exec(hash) ?? [];

  return (
    <WhenAwake>
      <div className="mx-auto max-w-lg py-10 text-center">
        {kind ? <Action key={token} link={LINKS[kind]} token={token} /> : ready && (
          <Answer title="This link isn't complete" text="Please open the link in our email once more, or copy the whole address." />
        )}
      </div>
    </WhenAwake>
  );
}

function Action({ link, token }: { link: EmailedLink; token: string }) {
  const [state, setState] = useState<{ busy?: boolean; done?: boolean; error?: string }>({});

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const password = String(new FormData(event.currentTarget).get("password") ?? "");
    setState({ busy: true });
    try {
      await link.act(token, password);
      setState({ done: true });
    } catch (e) {
      setState({ error: e instanceof Error ? e.message : "Something went wrong" });
    }
  };

  if (state.done) return <div role="status"><Answer title="Done" text={link.done} /></div>;
  return (
    <>
      <Hero title={link.title} subtitle={link.text} />
      {state.error && <Problem message={state.error} />}
      <form onSubmit={submit} className="mx-auto max-w-xs space-y-6">
        {link.asksForPassword && <PasswordField isNew />}
        <Button type="submit" size="lg" className="h-11 px-6 font-semibold" disabled={state.busy}>
          {state.busy ? "One moment…" : link.button}
        </Button>
      </form>
    </>
  );
}

function Answer({ title, text }: { title: string; text: string }) {
  return (
    <>
      <Hero title={title} subtitle={text} />
      <Link href="/" className={buttonVariants({ variant: "outline", size: "lg" })}>See all open jobs</Link>
    </>
  );
}
