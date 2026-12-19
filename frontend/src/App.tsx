import { useCallback, useEffect, useState } from "react";
import {
  Bell,
  Bot,
  Briefcase,
  CheckSquare,
  FileText,
  Lock,
  LogOut,
  Mail,
  MessageCircle,
  Workflow,
} from "lucide-react";
import { ChatWorkspace } from "./components/ChatWorkspace";
import { DocumentStudyPanel } from "./components/DocumentStudyPanel";
import { EmailPanel } from "./components/EmailPanel";
import { Header } from "./components/Header";
import { NotificationsPanel } from "./components/NotificationsPanel";
import { PersonalAssistantPanel } from "./components/PersonalAssistantPanel";
import { ResearchBusinessPanel } from "./components/ResearchBusinessPanel";
import { WhatsAppPanel } from "./components/WhatsAppPanel";
import { WorkflowsPanel } from "./components/WorkflowsPanel";
import {
  fetchSystemHealth,
  listNotificationsApi,
  loginUserApi,
  registerUserApi,
} from "./services/api";
import type { SystemHealth } from "./types";

type TabId =
  | "assistant"
  | "workflows"
  | "personal"
  | "research_biz"
  | "docs_study"
  | "email"
  | "whatsapp"
  | "notifications";

export default function App() {
  const [tab, setTab] = useState<TabId>("assistant");
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [unreadNotifs, setUnreadNotifs] = useState(0);
  const [loadingHealth, setLoadingHealth] = useState(false);

  // Optional Auth state
  const [authOpen, setAuthOpen] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [authEmail, setAuthEmail] = useState("");
  const [authName, setAuthName] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);
  const [userEmail, setUserEmail] = useState<string | null>(() =>
    localStorage.getItem("jarvis_user_email")
  );

  const refreshHealth = useCallback(async () => {
    setLoadingHealth(true);
    try {
      const [data, notifs] = await Promise.all([
        fetchSystemHealth(),
        listNotificationsApi(5).catch(() => ({ unread_count: 0 })),
      ]);
      setHealth(data);
      setUnreadNotifs(notifs.unread_count || 0);
    } catch {
      setHealth(null);
    } finally {
      setLoadingHealth(false);
    }
  }, []);

  useEffect(() => {
    refreshHealth();
    const id = setInterval(refreshHealth, 15000);
    return () => clearInterval(id);
  }, [refreshHealth]);

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    try {
      const res =
        authMode === "login"
          ? await loginUserApi(authEmail, authPassword)
          : await registerUserApi(authEmail, authName, authPassword);
      localStorage.setItem("jarvis_token", res.access_token);
      localStorage.setItem("jarvis_user_email", res.user.email);
      setUserEmail(res.user.email);
      setAuthOpen(false);
    } catch (err: any) {
      setAuthError(err?.response?.data?.detail || err.message);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem("jarvis_token");
    localStorage.removeItem("jarvis_user_email");
    setUserEmail(null);
  };

  const navItems: { id: TabId; label: string; icon: any }[] = [
    { id: "assistant", label: "Assistant & Voice", icon: Bot },
    { id: "workflows", label: "Autonomous Workflows", icon: Workflow },
    { id: "personal", label: "Personal Assistant", icon: CheckSquare },
    { id: "research_biz", label: "Research & Business", icon: Briefcase },
    { id: "docs_study", label: "Documents & Study", icon: FileText },
    { id: "email", label: "Gmail & Email", icon: Mail },
    { id: "whatsapp", label: "Personal WhatsApp", icon: MessageCircle },
    {
      id: "notifications",
      label: unreadNotifs > 0 ? `Notifications (${unreadNotifs})` : "Notifications",
      icon: Bell,
    },
  ];

  return (
    <div className="min-h-screen p-3 md:p-6 max-w-7xl mx-auto space-y-4">
      <Header health={health} loading={loadingHealth} onRefresh={refreshHealth} />

      <div className="flex flex-wrap items-center justify-between gap-2">
        <nav className="flex flex-wrap gap-2">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setTab(item.id)}
                className={`flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs md:text-sm font-medium transition ${
                  active
                    ? "bg-white text-violet-700 border border-violet-200 shadow-soft"
                    : "bg-white/60 text-slate-600 border border-sky-100 hover:bg-white"
                }`}
              >
                <Icon className="w-4 h-4 text-sky-600" />
                {item.label}
              </button>
            );
          })}
        </nav>

        {userEmail ? (
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-white/80 border border-sky-200 text-xs">
            <span className="text-slate-700 font-medium">{userEmail}</span>
            <button onClick={handleLogout} className="text-rose-600 hover:underline flex items-center gap-1">
              <LogOut className="w-3.5 h-3.5" />
              Sign out
            </button>
          </div>
        ) : (
          <button
            onClick={() => setAuthOpen(true)}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white/80 border border-sky-200 text-xs font-medium text-slate-700 hover:bg-white"
          >
            <Lock className="w-3.5 h-3.5 text-violet-600" />
            Sign In / Register
          </button>
        )}
      </div>

      {authOpen && (
        <div className="fixed inset-0 bg-slate-900/30 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="glass-card rounded-2xl p-6 w-full max-w-sm shadow-soft space-y-4 bg-white">
            <div className="flex justify-between items-center">
              <h3 className="text-base font-semibold text-slate-900">
                {authMode === "login" ? "Sign In to JARVIS" : "Create JARVIS Account"}
              </h3>
              <button onClick={() => setAuthOpen(false)} className="text-xs text-slate-500">
                Close
              </button>
            </div>
            <form onSubmit={handleAuthSubmit} className="space-y-3">
              {authMode === "register" && (
                <input
                  type="text"
                  value={authName}
                  onChange={(e) => setAuthName(e.target.value)}
                  placeholder="Full Name"
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-sm"
                  required
                />
              )}
              <input
                type="email"
                value={authEmail}
                onChange={(e) => setAuthEmail(e.target.value)}
                placeholder="Email"
                className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-sm"
                required
              />
              <input
                type="password"
                value={authPassword}
                onChange={(e) => setAuthPassword(e.target.value)}
                placeholder="Password"
                className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-sm"
                required
              />
              {authError && <div className="text-xs text-rose-600">{authError}</div>}
              <button
                type="submit"
                className="w-full py-2 rounded-xl bg-gradient-to-r from-sky-500 to-violet-500 text-white text-sm font-medium"
              >
                {authMode === "login" ? "Sign In" : "Register"}
              </button>
            </form>
            <button
              onClick={() => setAuthMode(authMode === "login" ? "register" : "login")}
              className="text-xs text-violet-700 hover:underline w-full text-center"
            >
              {authMode === "login" ? "Need an account? Register" : "Already have an account? Sign In"}
            </button>
          </div>
        </div>
      )}

      <main>
        {tab === "assistant" && <ChatWorkspace />}
        {tab === "workflows" && <WorkflowsPanel />}
        {tab === "personal" && <PersonalAssistantPanel />}
        {tab === "research_biz" && <ResearchBusinessPanel />}
        {tab === "docs_study" && <DocumentStudyPanel />}
        {tab === "email" && <EmailPanel />}
        {tab === "whatsapp" && <WhatsAppPanel />}
        {tab === "notifications" && <NotificationsPanel />}
      </main>
    </div>
  );
}
