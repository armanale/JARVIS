import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  Clock,
  Pause,
  Play,
  ShieldCheck,
  Trash2,
  XCircle,
} from "lucide-react";
import {
  approveWorkflowApi,
  cancelWorkflowApi,
  createScheduleApi,
  deleteScheduleApi,
  listSchedulesApi,
  listWorkflowsApi,
  planWorkflowApi,
  runScheduleNowApi,
  toggleScheduleApi,
} from "../services/api";

export function WorkflowsPanel() {
  const [workflows, setWorkflows] = useState<any[]>([]);
  const [stats, setStats] = useState<any>({
    running: 0,
    scheduled_active: 0,
    completed: 0,
    failed: 0,
    awaiting_approval: 0,
  });
  const [schedules, setSchedules] = useState<any[]>([]);

  const [mode, setMode] = useState<"schedule" | "onetime" | "once">("schedule");
  const [instruction, setInstruction] = useState("");
  const [runAt, setRunAt] = useState("");
  const [notifyWa, setNotifyWa] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const load = async () => {
    try {
      const [wfData, schedData] = await Promise.all([listWorkflowsApi(), listSchedulesApi()]);
      setWorkflows(Array.isArray(wfData?.workflows) ? wfData.workflows.filter((wf: any) => wf && typeof wf === "object") : []);
      if (wfData.stats) setStats(wfData.stats);
      setSchedules(Array.isArray(schedData) ? schedData.filter((item: any) => item && typeof item === "object") : []);
    } catch {
      // handled gracefully
    }
  };

  useEffect(() => {
    load();
    const id = setInterval(load, 3000);
    return () => clearInterval(id);
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!instruction.trim()) return;
    setSubmitting(true);
    try {
      if (mode === "schedule") {
        await createScheduleApi({
          natural_instruction: instruction.trim(),
          notify_whatsapp: notifyWa,
        });
      } else if (mode === "onetime") {
        await createScheduleApi({
          name: instruction.slice(0, 45),
          goal: instruction.trim(),
          run_at: new Date(runAt).toISOString(),
          notify_whatsapp: notifyWa,
        });
      } else {
        await planWorkflowApi(instruction.slice(0, 45), instruction.trim(), notifyWa, "me");
      }
      setInstruction("");
      setRunAt("");
      await load();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Live Workforce Counters */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        {[
          { label: "Running", val: stats.running, color: "text-violet-700 bg-violet-50 border-violet-200" },
          { label: "Scheduled", val: stats.scheduled_active, color: "text-sky-700 bg-sky-50 border-sky-200" },
          { label: "Completed", val: stats.completed, color: "text-emerald-700 bg-emerald-50 border-emerald-200" },
          { label: "Awaiting Approval", val: stats.awaiting_approval, color: "text-amber-700 bg-amber-50 border-amber-200" },
          { label: "Failed", val: stats.failed, color: "text-rose-700 bg-rose-50 border-rose-200" },
        ].map((c) => (
          <div key={c.label} className={`rounded-2xl p-3.5 border ${c.color}`}>
            <div className="text-2xl font-bold">{c.val}</div>
            <div className="text-xs font-medium opacity-80">{c.label}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Left: Create Autonomous Task or Recurring Schedule */}
        <div className="space-y-4 lg:col-span-1">
          <div className="glass-card rounded-2xl p-5 shadow-soft space-y-3">
            <h2 className="text-base font-semibold text-slate-900">Autonomous Workforce</h2>
            <div className="grid grid-cols-3 gap-1.5">
              <button
                type="button"
                onClick={() => setMode("schedule")}
                className={`py-1.5 rounded-xl text-[11px] font-medium border ${
                  mode === "schedule"
                    ? "bg-sky-600 text-white border-transparent"
                    : "bg-white text-slate-600 border-sky-200"
                }`}
              >
                Recurring
              </button>
              <button
                type="button"
                onClick={() => setMode("onetime")}
                className={`py-1.5 rounded-xl text-[11px] font-medium border ${
                  mode === "onetime"
                    ? "bg-sky-600 text-white border-transparent"
                    : "bg-white text-slate-600 border-sky-200"
                }`}
              >
                One-Time
              </button>
              <button
                type="button"
                onClick={() => setMode("once")}
                className={`py-1.5 rounded-xl text-[11px] font-medium border ${
                  mode === "once"
                    ? "bg-violet-600 text-white border-transparent"
                    : "bg-white text-slate-600 border-sky-200"
                }`}
              >
                Run Now
              </button>
            </div>

            <form onSubmit={handleSubmit} className="space-y-3">
              <textarea
                rows={4}
                value={instruction}
                onChange={(e) => setInstruction(e.target.value)}
                placeholder={
                  mode === "schedule"
                    ? "e.g., Every morning at 8 AM, research the latest AI and robotics news, prepare a summary PDF and send it to me on WhatsApp"
                    : "e.g., Research 2026 AI frameworks and generate a PDF summary"
                }
                className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-sm"
                required
              />
              {mode === "onetime" && (
                <input
                  type="datetime-local"
                  value={runAt}
                  onChange={(e) => setRunAt(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-xs"
                  required
                />
              )}
              <label className="flex items-center gap-2 text-xs text-slate-700">
                <input
                  type="checkbox"
                  checked={notifyWa}
                  onChange={(e) => setNotifyWa(e.target.checked)}
                />
                Proactively send summary & files to my WhatsApp
              </label>
              <button
                type="submit"
                disabled={submitting}
                className="w-full py-2.5 rounded-xl bg-gradient-to-r from-sky-500 to-violet-500 text-white text-sm font-medium flex items-center justify-center gap-1.5"
              >
                {mode === "schedule" ? <CalendarClock className="w-4 h-4" /> : <Play className="w-4 h-4" />}
                {submitting
                  ? "Scheduling..."
                  : mode === "schedule"
                  ? "Save Persistent Schedule"
                  : "Plan & Execute"}
              </button>
            </form>
          </div>

          {/* Persistent Recurring Schedules */}
          <div className="glass-card rounded-2xl p-5 shadow-soft space-y-3">
            <h3 className="text-sm font-semibold text-slate-900">Persistent Schedules</h3>
            {schedules.length === 0 ? (
              <p className="text-xs text-slate-500">No recurring schedules saved yet.</p>
            ) : (
              <div className="space-y-2.5 max-h-80 overflow-y-auto">
                {schedules.map((s) => (
                  <div key={s.id} className="p-3 rounded-xl bg-white border border-sky-100 text-xs space-y-1.5">
                    <div className="flex justify-between items-start gap-2">
                      <span className="font-semibold text-slate-800">{s.name}</span>
                      <span className="px-2 py-0.5 rounded bg-sky-50 text-sky-700 font-mono text-[10px]">
                        {s.cron_expression}
                      </span>
                    </div>
                    <p className="text-slate-500 line-clamp-2">{s.goal}</p>
                    {s.next_run_at && (
                      <div className="text-[10px] text-violet-600">
                        Next run: {new Date(s.next_run_at).toLocaleString()}
                      </div>
                    )}
                    <div className="flex items-center gap-1.5 pt-1">
                      <button
                        onClick={() => runScheduleNowApi(s.id).then(load)}
                        className="px-2 py-1 rounded bg-sky-50 text-sky-700 hover:bg-sky-100 font-medium flex items-center gap-1"
                      >
                        <Play className="w-3 h-3" /> Run Now
                      </button>
                      <button
                        onClick={() => toggleScheduleApi(s.id, !s.enabled).then(load)}
                        className="px-2 py-1 rounded bg-slate-50 text-slate-700 hover:bg-slate-100 flex items-center gap-1"
                      >
                        <Pause className="w-3 h-3" /> {s.enabled ? "Pause" : "Resume"}
                      </button>
                      <button
                        onClick={() => deleteScheduleApi(s.id).then(load)}
                        className="px-2 py-1 rounded bg-rose-50 text-rose-600 hover:bg-rose-100 ml-auto"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right: Persistent Task Queue & Execution History */}
        <div className="lg:col-span-2 space-y-4">
          {workflows.length === 0 ? (
            <div className="glass-card rounded-2xl p-8 text-center text-sm text-slate-500">
              No workflow runs recorded yet. Create a recurring schedule or run an autonomous task to see live progress.
            </div>
          ) : (
            workflows.map((wf) => (
              <div key={wf.id} className="glass-card rounded-2xl p-5 shadow-soft space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="font-semibold text-slate-900">{wf.name}</h3>
                    <p className="text-xs text-slate-500">{wf.goal}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="px-2.5 py-1 rounded-full text-xs font-semibold capitalize bg-sky-50 text-sky-700 border border-sky-200">
                      {String(wf?.status ?? "unknown").replace("_", " ")}
                    </span>
                    {(wf?.status === "running" || wf?.status === "awaiting_approval") && (
                      <button
                        onClick={() => cancelWorkflowApi(wf.id).then(load)}
                        className="px-2.5 py-1 rounded-lg bg-rose-50 text-rose-700 border border-rose-200 text-xs font-medium flex items-center gap-1"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                        Cancel
                      </button>
                    )}
                  </div>
                </div>

                {wf.requires_approval && (
                  <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-2 text-xs text-amber-800">
                      <AlertTriangle className="w-4 h-4 shrink-0" />
                      <span>Approval required: {wf.approval_action}</span>
                    </div>
                    <button
                      onClick={() => approveWorkflowApi(wf.id).then(load)}
                      className="px-3 py-1.5 rounded-lg bg-violet-600 text-white text-xs font-medium flex items-center gap-1"
                    >
                      <ShieldCheck className="w-3.5 h-3.5" />
                      Approve & Continue
                    </button>
                  </div>
                )}

                <div className="space-y-2">
                  {(Array.isArray(wf?.steps) ? wf.steps : []).filter((st: any) => st && typeof st === "object").map((st: any) => (
                    <div
                      key={st.step}
                      className="p-2.5 rounded-xl bg-white border border-sky-100 flex items-start justify-between gap-3 text-xs"
                    >
                      <div className="flex items-start gap-2">
                        {st?.status === "completed" ? (
                          <CheckCircle2 className="w-4 h-4 text-sky-600 shrink-0 mt-0.5" />
                        ) : st?.status === "running" ? (
                          <Clock className="w-4 h-4 text-violet-600 animate-spin shrink-0 mt-0.5" />
                        ) : (
                          <Clock className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
                        )}
                        <div>
                          <span className="font-semibold uppercase text-violet-700 mr-1.5">
                            [{st.agent}]
                          </span>
                          <span className="text-slate-700">{st.action}</span>
                        </div>
                      </div>
                      <span className="capitalize text-slate-400 shrink-0">{st?.status ?? "unknown"}</span>
                    </div>
                  ))}
                </div>

                {wf.artifacts && wf.artifacts.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {wf.artifacts.map((a: any, i: number) => (
                      <a
                        key={i}
                        href={a.download_url}
                        className="px-3 py-1.5 rounded-lg bg-sky-50 border border-sky-200 text-sky-700 text-xs font-medium"
                      >
                        Download {a.filename}
                      </a>
                    ))}
                  </div>
                )}

                {wf.logs && wf.logs.length > 0 && (
                  <details className="text-xs text-slate-500">
                    <summary className="cursor-pointer font-medium text-slate-600">
                      Execution Logs ({wf.logs.length})
                    </summary>
                    <pre className="mt-2 p-2.5 rounded-xl bg-slate-50 border border-slate-200 overflow-x-auto text-[11px]">
                      {wf.logs.join("\n")}
                    </pre>
                  </details>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
