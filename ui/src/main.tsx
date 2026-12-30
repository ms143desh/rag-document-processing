import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Toaster } from "sonner";
import { AppShell } from "./components/layout/AppShell";
import "./index.css";
import AgentPage from "./pages/Agent";
import AskPage from "./pages/Ask";
import DashboardPage from "./pages/Dashboard";
import DocumentsPage from "./pages/Documents";
import ExtractPage from "./pages/Extract";
import SearchPage from "./pages/Search";
import SettingsPage from "./pages/Settings";

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 15_000, refetchOnWindowFocus: false } },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter basename="/ui">
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="documents" element={<DocumentsPage />} />
            <Route path="ask" element={<AskPage />} />
            <Route path="search" element={<SearchPage />} />
            <Route path="extract" element={<ExtractPage />} />
            <Route path="agent" element={<AgentPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
      <Toaster richColors closeButton position="top-right" toastOptions={{ className: "!rounded-xl" }} />
    </QueryClientProvider>
  </StrictMode>,
);
