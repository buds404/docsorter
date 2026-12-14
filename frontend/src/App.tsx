import { useQuery } from "@tanstack/react-query";
import { Route, Routes } from "react-router";

import { Layout } from "./components/Layout";
import { TokenPrompt } from "./components/TokenPrompt";
import { ApiError, loadSession } from "./lib/api";
import { SessionContext } from "./lib/session";
import { CategoriesPage } from "./pages/Categories";
import { DashboardPage } from "./pages/Dashboard";
import { DocumentPage } from "./pages/Document";
import { DocumentsPage } from "./pages/Documents";
import { HistoryPage } from "./pages/History";
import { NotFoundPage } from "./pages/NotFound";
import { ReviewPage } from "./pages/Review";
import { SettingsPage } from "./pages/Settings";
import { UploadPage } from "./pages/Upload";

export function App() {
  const session = useQuery({ queryKey: ["session"], queryFn: loadSession, retry: false, staleTime: Infinity });

  if (session.error instanceof ApiError && session.error.status === 401) {
    return <TokenPrompt onSaved={() => void session.refetch()} />;
  }
  if (session.isError) {
    return (
      <div className="grid min-h-screen place-items-center p-6 text-center">
        <div>
          <h1 className="text-[16px] font-semibold">DocuFlow is not reachable</h1>
          <p className="mt-1 text-ink-3">Check that the server is running, then reload this page.</p>
        </div>
      </div>
    );
  }
  if (!session.data) return <div className="min-h-screen bg-canvas" />;

  return (
    <SessionContext.Provider value={session.data}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<DashboardPage />} />
          <Route path="upload" element={<UploadPage />} />
          <Route path="review" element={<ReviewPage />} />
          <Route path="review/:id" element={<ReviewPage />} />
          <Route path="documents" element={<DocumentsPage />} />
          <Route path="documents/:id" element={<DocumentPage />} />
          <Route path="categories" element={<CategoriesPage />} />
          <Route path="history" element={<HistoryPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </SessionContext.Provider>
  );
}
