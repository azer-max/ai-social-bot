import { useEffect, useState } from "react";
import { Outlet } from "react-router-dom";
import Sidebar from "../../components/Sidebar/Sidebar";
import Topbar from "../../components/Topbar/Topbar";
import { useLiveEvents } from "../../hooks/useLiveEvents";
import { useLiveStore } from "../../stores/liveStore";
import { useStatusStore } from "../../stores/statusStore";
import "./DashboardLayout.css";

export default function DashboardLayout() {
  const [menuOpen, setMenuOpen] = useState(false);
  const startLive = useLiveStore((s) => s.start);
  const stopLive = useLiveStore((s) => s.stop);
  const refreshStatus = useStatusStore((s) => s.refresh);

  useEffect(() => {
    startLive();
    refreshStatus();
    const timer = setInterval(refreshStatus, 30000);
    return () => {
      clearInterval(timer);
      stopLive();
    };
  }, [startLive, stopLive, refreshStatus]);

  useLiveEvents(["publication.updated"], refreshStatus, { throttleMs: 2000 });

  return (
    <div className="layout">
      <Sidebar open={menuOpen} onClose={() => setMenuOpen(false)} />
      <div className="layout-main">
        <Topbar onMenu={() => setMenuOpen(true)} />
        <main className="layout-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
