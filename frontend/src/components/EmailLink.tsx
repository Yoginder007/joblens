"use client";

import { useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { confirmEmail, stopAlertFromEmail } from "@/lib/api";
import { useHydrated } from "@/lib/useHydrated";
import Hero from "./Hero";
import Problem from "./Problem";
import { Button, buttonVariants } from "./ui/button";
import WhenAwake from "./WhenAwake";

/* The links in our emails: /email#confirm=<token> and /email#stop=<secret>.
 * The part after # is never sent to a server, so it can't end up in a log. Nothing
 * happens before the button is pressed: mail scanners open every link. */
const LINKS = {
  confirm: {
    title: "Confirm your email",
    text: "Press the button to confirm that this email address is yours. After that, your job alerts can reach you.",
    button: "Confirm my email",
    act: confirmEmail,
    done: "Thank you, your email is confirmed. New matches will come to you.",
  },
  stop: {
    title: "Stop this alert",
    text: "Press the button to stop this job alert. You won't get emails for it any more.",
    button: "Stop this alert",
    act: stopAlertFromEmail,
    done: "This alert is stopped. You can create a new one with your matches at any time.",
  },
} as const;

function watchHash(listener: () => void): () => void {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
}

export default function EmailLink() {
  const ready = useHydrated();
  const hash = useSyncExternalStore(watchHash, () => window.location.hash, () => "");
  const [, kind, token] = /^#(confirm|stop)=([\w.~-]+)$/.exec(hash) ?? [];

  return (
    <WhenAwake>
      <div className="mx-auto max-w-lg py-10 text-center">
        {kind ? <Action key={token} link={LINKS[kind as keyof typeof LINKS]} token={token} /> : ready && (
          <Answer title="This link isn't complete" text="Please open the link in our email once more, or copy the whole address." />
        )}
      </div>
    </WhenAwake>
  );
}

function Action({ link, token }: { link: (typeof LINKS)[keyof typeof LINKS]; token: string }) {
  const [state, setState] = useState<{ busy?: boolean; done?: boolean; error?: string }>({});

  const act = async () => {
    setState({ busy: true });
    try {
      await link.act(token);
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
      <Button size="lg" className="h-11 px-6 font-semibold" disabled={state.busy} onClick={act}>
        {state.busy ? "One moment…" : link.button}
      </Button>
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
