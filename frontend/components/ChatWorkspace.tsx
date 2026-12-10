"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type { ChatResponse, Conversation, Source } from "@/lib/types";
import ChatSidebar from "@/components/ChatSidebar";
import ChatThread from "@/components/ChatThread";

export default function ChatWorkspace({ workspaceId }: { workspaceId: string }) {
  const router = useRouter();
  const { user, ready, logout } = useAuth();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [activeConversation, setActiveConversation] = useState<Conversation | null>(null);
  const [sources, setSources] = useState<Source[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (ready && !user) router.replace("/login");
  }, [ready, user, router]);

  useEffect(() => {
    if (!user) return;
    apiFetch<Conversation[]>(`/workspaces/${workspaceId}/conversations`)
      .then(setConversations)
      .catch((err) => {
        setConversations([]);
        setError(err instanceof Error ? err.message : "failed to load conversations");
      });
  }, [user, workspaceId]);

  const conversation = activeConversationId ? activeConversation : null;

  useEffect(() => {
    if (!activeConversationId) return;
    apiFetch<Conversation>(`/workspaces/${workspaceId}/conversations/${activeConversationId}`)
      .then(setActiveConversation)
      .catch(() => setActiveConversation(null));
  }, [activeConversationId, workspaceId]);

  async function handleSend(query: string) {
    setBusy(true);
    setError(null);
    try {
      const response = await apiFetch<ChatResponse>(`/workspaces/${workspaceId}/chat`, {
        method: "POST",
        body: { query, conversation_id: activeConversationId ?? undefined },
      });
      setSources(response.sources);
      if (!activeConversationId) {
        const conversation = await apiFetch<Conversation>(`/workspaces/${workspaceId}/conversations/${response.conversation_id}`);
        setConversations((prev) => [conversation, ...prev.filter((c) => c.id !== conversation.id)]);
        setActiveConversationId(conversation.id);
        setActiveConversation(conversation);
      } else {
        const conversation = await apiFetch<Conversation>(`/workspaces/${workspaceId}/conversations/${response.conversation_id}`);
        setActiveConversation(conversation);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "chat failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteConversation(id: string) {
    try {
      await apiFetch(`/workspaces/${workspaceId}/conversations/${id}`, { method: "DELETE" });
      if (id === activeConversationId) {
        setActiveConversationId(null);
      }
      setConversations((prev) => prev.filter((c) => c.id !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "failed to delete conversation");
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
      <div className="flex flex-1">
        <ChatSidebar conversations={conversations} activeId={activeConversationId} onSelect={setActiveConversationId} onDelete={handleDeleteConversation} />
        <section className="flex flex-1 flex-col gap-4 p-6">
          <h2 className="text-xl font-semibold">{conversation?.title ?? "New chat"}</h2>
          <ChatThread conversation={conversation} sources={sources} busy={busy} error={error} onSend={handleSend} />
        </section>
      </div>
    </main>
  );
}
