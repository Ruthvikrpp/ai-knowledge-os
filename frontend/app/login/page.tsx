"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

export default function LoginPage() {
  const { login, user, ready } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (ready && user) router.replace("/dashboard");
  }, [ready, user, router]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "login failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-full flex-col items-center justify-center bg-zinc-50 px-4 dark:bg-black">
      <form
        className="flex w-full max-w-md flex-col gap-4 rounded-2xl bg-white p-8 shadow-sm dark:bg-zinc-950"
        onSubmit={onSubmit}
      >
        <h1 className="text-2xl font-semibold tracking-tight">Sign in</h1>
        <label className="flex flex-col gap-1 text-sm font-medium">
          Email
          <input
            className="rounded-lg border border-zinc-300 px-3 py-2 dark:border-zinc-700"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          Password
          <input
            className="rounded-lg border border-zinc-300 px-3 py-2 dark:border-zinc-700"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </label>
        {error ? <p className="text-sm text-red-600">{error}</p> : null}
        <button
          className="rounded-full bg-zinc-900 px-5 py-2 font-medium text-white disabled:opacity-50"
          type="submit"
          disabled={busy}
        >
          {busy ? "Signing in..." : "Sign in"}
        </button>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          No account?{" "}
          <Link className="font-medium underline" href="/register">
            Create one
          </Link>
        </p>
      </form>
    </main>
  );
}
