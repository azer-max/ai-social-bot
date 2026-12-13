import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import DashboardLayout from "../layouts/DashboardLayout/DashboardLayout";
import Loader from "../components/Loader/Loader";
import { useAuthStore } from "../stores/authStore";

const Login = lazy(() => import("../pages/Login/Login"));
const Dashboard = lazy(() => import("../pages/Dashboard/Dashboard"));
const Jobs = lazy(() => import("../pages/Jobs/Jobs"));
const JobDetails = lazy(() => import("../pages/JobDetails/JobDetails"));
const Publish = lazy(() => import("../pages/Publish/Publish"));
const Media = lazy(() => import("../pages/Media/Media"));
const Music = lazy(() => import("../pages/Music/Music"));
const AI = lazy(() => import("../pages/AI/AI"));
const Prompts = lazy(() => import("../pages/Prompts/Prompts"));
const Publishing = lazy(() => import("../pages/Publishing/Publishing"));
const SocialAccounts = lazy(() => import("../pages/SocialAccounts/SocialAccounts"));
const Telegram = lazy(() => import("../pages/Telegram/Telegram"));
const Logs = lazy(() => import("../pages/Logs/Logs"));
const Settings = lazy(() => import("../pages/Settings/Settings"));
const NotFound = lazy(() => import("../pages/NotFound/NotFound"));
const Terms = lazy(() => import("../pages/Terms/Terms"));
const Privacy = lazy(() => import("../pages/Privacy/Privacy"));

function RequireAuth({ children }) {
  const status = useAuthStore((s) => s.status);
  const location = useLocation();
  if (status === "idle" || status === "loading") return <Loader fullscreen label="Loading studio…" />;
  if (status !== "authenticated") return <Navigate to="/login" replace state={{ from: location }} />;
  return children;
}

export default function AppRoutes() {
  return (
    <Suspense fallback={<Loader fullscreen />}>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/terms" element={<Terms />} />
        <Route path="/privacy" element={<Privacy />} />
        <Route
          element={
            <RequireAuth>
              <DashboardLayout />
            </RequireAuth>
          }
        >
          <Route index element={<Dashboard />} />
          <Route path="jobs" element={<Jobs />} />
          <Route path="jobs/:jobId" element={<JobDetails />} />
          <Route path="jobs/:jobId/publish" element={<Publish />} />
          <Route path="media" element={<Media />} />
          <Route path="music" element={<Music />} />
          <Route path="ai" element={<AI />} />
          <Route path="prompts" element={<Prompts />} />
          <Route path="publishing" element={<Publishing />} />
          <Route path="social-accounts" element={<SocialAccounts />} />
          <Route path="telegram" element={<Telegram />} />
          <Route path="logs" element={<Logs />} />
          <Route path="settings" element={<Settings />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
