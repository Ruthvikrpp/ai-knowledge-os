"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type { DocumentRead, Workspace } from "@/lib/types";
import DocumentList from "@/components/DocumentList";
import DocumentUpload from "@/components/DocumentUpload";
import WorkspaceSwitcher from "@/components/WorkspaceSwitcher";

export default function DashboardPage() {
  const { user, ready, logout } = useAuth();
  const router = useRouter();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string | null>(null);
  const [documents, setDocuments] = useState<DocumentRead[]>([]);

  useEffect(() => {
    if (ready && !user) router.replace("/login");
  }, [ready, user, router]);

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    apiFetch<Workspace[]>("/workspaces")
      .then((workspaces) => {
        if (cancelled) return;
        setWorkspaces(workspaces);
        setActiveWorkspaceId((current) => (current && workspaces.some((workspace) => workspace.id === current) ? current : (workspaces[0]?.id ?? null)));
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [user]);

  const activeWorkspace = workspaces.find((workspace) => workspace.id === activeWorkspaceId) ?? workspaces[0] ?? null;

  useEffect(() => {
    if (!activeWorkspace) return;
    let cancelled = false;
    apiFetch<DocumentRead[]>(`/workspaces/${activeWorkspace.id}/documents`)
      .then((docs) => {
        if (!cancelled) setDocuments(docs);
      })
      .catch(() => {
        if (!cancelled) setDocuments([]);
      });
    return () => {
      cancelled = true;
    };
  }, [activeWorkspace]);

  function handleWorkspaceCreated(workspace: Workspace) {
    setWorkspaces((prev) => [...prev, workspace]);
    setActiveWorkspaceId(workspace.id);
  }

  async function handleDeleteDocument(id: string) {
    if (!activeWorkspace) return;
    await apiFetch(`/workspaces/${activeWorkspace.id}/documents/${id}`, { method: "DELETE" });
    setDocuments((prev) => prev.filter((document) => document.id !== id));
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
          <span className="text-sm text-zinc-600 dark:text-zinc-400">{user.email}</span>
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
        <h2 className="text-xl font-semibold">Dashboard</h2>
        <div className="flex flex-col gap-2">
          {workspaces.length === 0 ? (
            <p className="text-sm text-zinc-600 dark:text-zinc-400">A workspace is a dedicated place for your documents and knowledge. Create one to upload documents.</p>
          ) : null}
          <WorkspaceSwitcher
            workspaces={workspaces}
            activeId={activeWorkspace?.id ?? null}
            onSelect={setActiveWorkspaceId}
            onCreate={handleWorkspaceCreated}
          />
        </div>
        {activeWorkspace ? (
          <>
            <DocumentUpload key={`upload-${activeWorkspace.id}`} workspaceId={activeWorkspace.id} onUploaded={(document) => setDocuments((prev) => [document, ...prev])} />
            <DocumentList
              key={`list-${activeWorkspace.id}`}
              workspaceId={activeWorkspace.id}
              documents={activeWorkspace ? documents : []}
              onChange={setDocuments}
              onDelete={handleDeleteDocument}
            />
          </>
        ) : null}
      </section>
    </main>
  );
}
