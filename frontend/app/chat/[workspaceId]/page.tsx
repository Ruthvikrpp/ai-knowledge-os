import { Suspense } from "react";
import ChatWorkspace from "@/components/ChatWorkspace";

interface ChatPageProps {
  params: Promise<{ workspaceId: string }>;
}

function Loading() {
  return (
    <div className="flex min-h-full items-center justify-center">
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-zinc-300 border-t-zinc-900" />
    </div>
  );
}

export default async function ChatPage({ params }: ChatPageProps) {
  const { workspaceId } = await params;
  return (
    <Suspense fallback={<Loading />}>
      <ChatWorkspace workspaceId={workspaceId} />
    </Suspense>
  );
}
