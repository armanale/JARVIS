import { Activity, Cpu, Database, MessageCircle, RefreshCw, Sparkles } from "lucide-react";
import type { SystemHealth } from "../types";

interface Props {
  health: SystemHealth | null;
  loading: boolean;
  onRefresh: () => void;
}

function StatusPill({
  label,
  status,
  displayText,
  detail,
  optional = false,
  icon: Icon,
}: {
  label: string;
  status: string;
  displayText?: string;
  detail?: string | null;
  optional?: boolean;
  icon: any;
}) {
  const safeStatus = typeof status === "string" ? status : "offline";
  const isOk = safeStatus === "connected" || safeStatus === "online" || safeStatus === "configured";
  const isPending = safeStatus === "qr_ready" || safeStatus === "connecting";

  const badgeStyle = isOk
    ? "bg-sky-50 text-sky-700 border-sky-200"
    : isPending
    ? "bg-violet-50 text-violet-700 border-violet-200"
    : optional
    ? "bg-slate-50 text-slate-600 border-slate-200"
    : "bg-rose-50 text-rose-700 border-rose-200";

  const dotStyle = isOk
    ? "bg-sky-500"
    : isPending
    ? "bg-violet-500 animate-pulse"
    : optional
    ? "bg-slate-400"
    : "bg-rose-500";

  return (
    <div
      title={detail || safeStatus}
      className={`flex items-center gap-2 px-3 py-1.5 rounded-full border text-xs font-medium transition ${badgeStyle}`}
    >
      <Icon className="w-3.5 h-3.5" />
      <span>{label}:</span>
      <span className="inline-flex items-center gap-1.5 capitalize">
        <span className={`w-2 h-2 rounded-full ${dotStyle}`} />
        {displayText || safeStatus.replace("_", " ")}
      </span>
    </div>
  );
}

const readStatus = (service: { status?: string } | null | undefined) => service?.status || "offline";

export function Header({ health, loading, onRefresh }: Props) {
  return (
    <header className="glass-card rounded-2xl px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 shadow-soft">
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-sky-400 to-violet-500 flex items-center justify-center text-white shadow-md">
          <Sparkles className="w-5 h-5" />
        </div>
        <div>
          <h1 className="text-lg font-bold tracking-tight text-slate-900">JARVIS</h1>
          <p className="text-xs text-slate-500">Autonomous AI Personal Assistant • LangGraph + Gemini</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <StatusPill
          label="API"
          status={readStatus(health?.backend)}
          detail={health?.backend?.service}
          icon={Activity}
        />
        <StatusPill
          label="Gemini"
          status={readStatus(health?.gemini) !== "offline" ? readStatus(health?.gemini) : readStatus(health?.ai)}
          detail={health?.gemini?.detail ?? health?.ai?.detail}
          icon={Cpu}
        />
        <StatusPill
          label="Database"
          status={readStatus(health?.sqlite)}
          displayText={
            health?.sqlite?.status === "connected"
              ? "Connected — Local SQLite"
              : health?.sqlite?.status === "disconnected"
              ? `Error: ${health?.sqlite?.detail || "SQLite disconnected"}`
              : health?.sqlite?.status ?? "offline"
          }
          detail={health?.sqlite?.detail}
          icon={Database}
        />
        <StatusPill
          label="WhatsApp"
          status={readStatus(health?.whatsapp)}
          detail={health?.whatsapp?.detail}
          icon={MessageCircle}
        />
        <button
          onClick={onRefresh}
          disabled={loading}
          className="p-2 rounded-xl bg-white border border-sky-200 text-slate-600 hover:bg-sky-50 hover:text-sky-700 transition"
          title="Refresh live connection statuses"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
        </button>
      </div>
    </header>
  );
}
