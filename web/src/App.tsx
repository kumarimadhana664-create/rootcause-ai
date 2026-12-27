import { useEffect, useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { MotionConfig } from 'framer-motion';
import { api, getToken, setToken } from './services/api';
import type { AuthUser } from './types/api';
import { AppShell } from './layouts/AppShell';
import { LoginPage } from './pages/LoginPage';
import { CommandCenter } from './pages/CommandCenter';
import { IncidentCenter } from './pages/IncidentCenter';
import { AgentIntelligence } from './pages/AgentIntelligence';
import { LiveTrace } from './pages/LiveTrace';
import { MetricsExplorer } from './pages/MetricsExplorer';
import { SimulationLab } from './pages/SimulationLab';
import { Copilot } from './pages/Copilot';
import { KnowledgeHistory } from './pages/KnowledgeHistory';
import { Settings } from './pages/Settings';
import { AIScanner } from './components/motion';

export default function App() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [connected, setConnected] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const checkHealth = async () => {
    try {
      await api.health();
      setConnected(true);
      setLastUpdated(new Date().toISOString());
    } catch {
      setConnected(false);
    }
  };

  useEffect(() => {
    const boot = async () => {
      await checkHealth();
      if (getToken()) {
        try {
          setUser(await api.me());
        } catch {
          setToken(null);
        }
      }
      setCheckingAuth(false);
    };
    boot();
  }, []);

  if (checkingAuth) {
    return (
      <div className="rc-ambient-bg flex min-h-screen flex-col items-center justify-center gap-4">
        <AIScanner state="running" size={92} />
        <div className="text-sm font-semibold tracking-wide text-[#F8FAFC]">ROOTCAUSE AI</div>
        <div className="text-xs text-[#94A3B8]">Checking backend connectivity…</div>
      </div>
    );
  }

  if (!user) {
    return (
      <MotionConfig reducedMotion="user">
        <LoginPage
          onAuthenticated={(u) => {
            setUser(u);
            checkHealth();
          }}
        />
      </MotionConfig>
    );
  }

  const handleRefresh = () => {
    checkHealth();
    setRefreshTick((t) => t + 1);
  };

  const handleLogout = async () => {
    await api.logout();
    setUser(null);
  };

  return (
    <MotionConfig reducedMotion="user">
      <BrowserRouter>
        <Routes>
          <Route
            element={
              <AppShell
                user={user}
                connected={connected}
                lastUpdated={lastUpdated}
                onRefresh={handleRefresh}
                onLogout={handleLogout}
              />
            }
          >
            <Route path="/" element={<CommandCenter refreshTick={refreshTick} />} />
            <Route path="/incidents" element={<IncidentCenter refreshTick={refreshTick} />} />
            <Route path="/agents" element={<AgentIntelligence refreshTick={refreshTick} />} />
            <Route path="/traces" element={<LiveTrace refreshTick={refreshTick} />} />
            <Route path="/metrics" element={<MetricsExplorer refreshTick={refreshTick} />} />
            <Route path="/simulation" element={<SimulationLab />} />
            <Route path="/copilot" element={<Copilot />} />
            <Route path="/history" element={<KnowledgeHistory />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </MotionConfig>
  );
}
