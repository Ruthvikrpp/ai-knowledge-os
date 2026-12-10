import { Suspense } from "react";
import SearchWorkspace from "@/components/SearchWorkspace";

interface SearchPageProps {
  params: Promise<{ workspaceId: string }>;
}

function Loading() {
  return (
    <div className="flex min-h-full items-center justify-center">
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-zinc-300 border-t-zinc-900" />
    </div>
  );
}

export default async function SearchPage({ params }: SearchPageProps) {
  const { workspaceId } = await params;
  return (
    <Suspense fallback={<Loading />}>
      <SearchWorkspace workspaceId={workspaceId} />
    </Suspense>
  );
}
