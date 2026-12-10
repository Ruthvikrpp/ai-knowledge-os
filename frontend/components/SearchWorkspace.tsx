"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type { SearchResult } from "@/lib/types";

export default function SearchWorkspace({ workspaceId }: { workspaceId: string }) {
  const router = useRouter();
  const { user, ready, logout } = useAuth();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [searched, setSearched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (ready && !user) router.replace("/login");
  }, [ready, user, router]);

  async function handleSearch(event: FormEvent) {
    event.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) return;
    setBusy(true);
    setError(null);
    setSearched(true);
    try {
      const found = await apiFetch<SearchResult[]>(`/workspaces/${workspaceId}/search`, { method: "POST", params: { query: trimmed, top_k: 5 } });
      setResults(found);
    } catch (err) {
      setError(err instanceof Error ? err.message : "search failed");
    } finally {
      setBusy(false);
    }
  }

  if (!ready) {
    return (
      <div className="flex min-h-full items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-zinc-300 border-t-zinc-900" />
      </div>
    );
  }

  if (!user) return null;

  return (
    <main className="flex min-h-full flex-col bg-zinc-50 dark:bg-black">
      <header className="flex items-center justify-between border-b border-zinc-200 px-6 py-4 dark:border-zinc-800">
        <h1 className="text-lg font-semibold">KnowledgeOS</h1>
        <div className="flex items-center gap-4">
          <button className="rounded-full border border-zinc-300 px-3 py-1.5 text-sm dark:border-zinc-700" type="button" onClick={() => router.push("/dashboard")}>
            Back to dashboard
          </button>
          <button
            className="rounded-full border border-zinc-300 px-3 py-1.5 text-sm dark:border-zinc-700"
            type="button"
            onClick={() => {
              logout();
              router.push("/login");
            }}
          >
            Sign out
          </button>
        </div>
      </header>
      <section className="flex flex-1 flex-col gap-4 p-6">
        <h2 className="text-xl font-semibold">Search</h2>
        <form className="flex gap-2" onSubmit={handleSearch}>
          <input
            className="flex-1 rounded-full border border-zinc-300 px-4 py-2 dark:border-zinc-700"
            placeholder="Search your documents..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button className="rounded-full bg-zinc-900 px-5 py-2 text-sm font-medium text-white disabled:opacity-50" type="submit" disabled={busy || !query.trim()}>
            {busy ? "Searching..." : "Search"}
          </button>
        </form>
        {error ? <p className="text-sm text-red-600 dark:text-red-400">{error}</p> : null}
        {searched && !error && results === null && busy ? <div className="h-8 w-8 animate-spin rounded-full border-2 border-zinc-300 border-t-zinc-900" /> : null}
        {searched && !error && results !== null && results.length === 0 ? <p className="text-sm text-zinc-600 dark:text-zinc-400">No results found.</p> : null}
        {results && results.length > 0 ? (
          <ul className="flex flex-col gap-2">
            {results.map((result) => (
              <li key={result.chunk_id} className="rounded-xl border border-zinc-200 p-4 text-sm dark:border-zinc-800">
                <p className="font-medium">{result.document_filename}</p>
                <p className="text-xs text-zinc-500">
                  {result.page_number !== null ? `Page ${result.page_number}` : "No page"} · chunk {result.chunk_index} · score {result.similarity_score.toFixed(3)}
                </p>
                <p className="mt-2 text-zinc-700 dark:text-zinc-300">{result.content}</p>
                <button
                  className="mt-2 rounded-full border border-zinc-300 px-3 py-1.5 text-sm dark:border-zinc-700"
                  type="button"
                  onClick={() => router.push(`/chat/${workspaceId}`)}
                >
                  Ask in chat
                </button>
              </li>
            ))}
          </ul>
        ) : null}
      </section>
    </main>
  );
}
