import { StrictMode, lazy, Suspense, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "./index.css";
import { AuthProvider, useAuth } from "./lib/auth";
import Layout from "./components/Layout";
import Login from "./pages/Login";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const Beneficiaries = lazy(() => import("./pages/Beneficiaries"));
const Profile = lazy(() => import("./pages/Profile"));
const Ingest = lazy(() => import("./pages/Ingest"));
const OcrList = lazy(() => import("./pages/OcrList"));
const OcrVerify = lazy(() => import("./pages/OcrVerify"));
const ReviewQueue = lazy(() => import("./pages/ReviewQueue"));
const Suggestions = lazy(() => import("./pages/Suggestions"));
const Campaigns = lazy(() => import("./pages/Campaigns"));
const Settings = lazy(() => import("./pages/Settings"));
const AuditLog = lazy(() => import("./pages/AuditLog"));

const qc = new QueryClient({ defaultOptions: { queries: { refetchOnWindowFocus: false, retry: 1, staleTime: 5_000 } } });

function RequireAuth({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  return user ? <>{children}</> : <Navigate to="/login" replace />;
}

const Loading = () => <div className="p-6 text-slate-400">Loading...</div>;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <BrowserRouter>
          <Suspense fallback={<Loading />}>
            <Routes>
              <Route path="/login" element={<Login />} />
              <Route element={<RequireAuth><Layout /></RequireAuth>}>
                <Route index element={<Dashboard />} />
                <Route path="beneficiaries" element={<Beneficiaries />} />
                <Route path="beneficiaries/:id" element={<Profile />} />
                <Route path="ingest" element={<Ingest />} />
                <Route path="ocr" element={<OcrList />} />
                <Route path="ocr/:id" element={<OcrVerify />} />
                <Route path="review" element={<ReviewQueue />} />
                <Route path="suggestions" element={<Suggestions />} />
                <Route path="campaigns" element={<Campaigns />} />
                <Route path="settings" element={<Settings />} />
                <Route path="audit" element={<AuditLog />} />
              </Route>
            </Routes>
          </Suspense>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  </StrictMode>,
);
