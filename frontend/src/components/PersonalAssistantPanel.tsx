import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Bell, Calendar, CheckCircle2, CheckSquare, Plus, Sparkles, Trash2 } from "lucide-react";
import {
  completeReminderApi,
  createCalendarEventApi,
  createReminderApi,
  createTaskApi,
  deleteTaskApi,
  fetchDailySummaryApi,
  listCalendarEventsApi,
  listRemindersApi,
  listTasksApi,
  updateTaskStatusApi,
} from "../services/api";

export function PersonalAssistantPanel() {
  const [tasks, setTasks] = useState<any[]>([]);
  const [reminders, setReminders] = useState<any[]>([]);
  const [events, setEvents] = useState<any[]>([]);
  const [summary, setSummary] = useState<string>("");
  const [loadingSummary, setLoadingSummary] = useState(false);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const [storageMode, setStorageMode] = useState<string>("checking");

  const [taskTitle, setTaskTitle] = useState("");
  const [priority, setPriority] = useState("medium");
  const [remTitle, setRemTitle] = useState("");
  const [remTime, setRemTime] = useState("");
  const [evTitle, setEvTitle] = useState("");
  const [evTime, setEvTime] = useState("");

  const loadAll = async () => {
    try {
      const [t, r, c] = await Promise.all([
        listTasksApi(),
        listRemindersApi(),
        listCalendarEventsApi(),
      ]);
      setStorageMode(t.database_connected ? "PostgreSQL" : "Local SQLite (PostgreSQL Disconnected)");
      setTasks(t.tasks || []);
      setReminders(r.reminders || []);
      setEvents(c.events || []);
    } catch {
      setStorageMode("Unavailable");
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleDailySummary = async () => {
    setLoadingSummary(true);
    setSummaryError(null);
    try {
      const res = await fetchDailySummaryApi();
      setSummary(res.summary);
    } catch (err: any) {
      setSummaryError(err?.response?.data?.detail || err.message);
    } finally {
      setLoadingSummary(false);
    }
  };

  const handleAddTask = async (e: React.FormEvent) => {
    e.preventDefault();
    await createTaskApi({ title: taskTitle, priority });
    setTaskTitle("");
    await loadAll();
  };

  const handleAddReminder = async (e: React.FormEvent) => {
    e.preventDefault();
    await createReminderApi({
      title: remTitle,
      remind_at: new Date(remTime).toISOString(),
    });
    setRemTitle("");
    setRemTime("");
    await loadAll();
  };

  const handleAddEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    await createCalendarEventApi({ title: evTitle, start_time: new Date(evTime).toISOString() });
    setEvTitle("");
    setEvTime("");
    await loadAll();
  };

  return (
    <div className="space-y-4">
      <div className="px-4 py-2.5 rounded-2xl bg-sky-50 border border-sky-200 text-xs text-sky-800 flex items-center justify-between">
        <span>
          Persistence Engine: <strong>{storageMode}</strong>
        </span>
      </div>

      <div className="glass-card rounded-2xl p-5 shadow-soft flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Daily Executive Briefing</h2>
          <p className="text-xs text-slate-500">AI summary of your open tasks and schedule.</p>
        </div>
        <button
          onClick={handleDailySummary}
          disabled={loadingSummary}
          className="px-4 py-2 rounded-xl bg-gradient-to-r from-sky-500 to-violet-500 text-white text-xs font-medium flex items-center gap-1.5 disabled:opacity-50"
        >
          <Sparkles className="w-4 h-4" />
          {loadingSummary ? "Generating..." : "Generate Daily Summary"}
        </button>
        {summaryError && (
          <div className="w-full text-xs text-rose-600 mt-1">{summaryError}</div>
        )}
        {summary && (
          <div className="w-full prose prose-sm max-w-none bg-white p-3.5 rounded-xl border border-sky-100 mt-2">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{summary}</ReactMarkdown>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Tasks */}
        <div className="glass-card rounded-2xl p-5 shadow-soft space-y-4">
          <div className="flex items-center gap-2">
            <CheckSquare className="w-5 h-5 text-violet-600" />
            <h3 className="text-base font-semibold text-slate-900">Tasks & To-Do List</h3>
          </div>
          <form onSubmit={handleAddTask} className="flex gap-2">
            <input
              type="text"
              value={taskTitle}
              onChange={(e) => setTaskTitle(e.target.value)}
              placeholder="New task..."
              className="flex-1 px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-sm"
              required
            />
            <select
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
              className="px-2 py-2 rounded-xl bg-white border border-sky-200 text-xs"
            >
              <option value="low">Low</option>
              <option value="medium">Med</option>
              <option value="high">High</option>
            </select>
            <button type="submit" className="px-3 py-2 rounded-xl bg-sky-600 text-white text-xs font-medium">
              <Plus className="w-4 h-4" />
            </button>
          </form>

          <div className="space-y-2 max-h-72 overflow-y-auto">
            {tasks.map((t) => (
              <div key={t.id} className="flex items-center justify-between p-2.5 rounded-xl bg-white border border-sky-100 text-xs">
                <button
                  onClick={() =>
                    updateTaskStatusApi(t.id, t.status === "completed" ? "pending" : "completed").then(loadAll)
                  }
                  className={`text-left ${t.status === "completed" ? "line-through text-slate-400" : "text-slate-800"}`}
                >
                  {t.title} <span className="text-[10px] text-violet-600 uppercase">[{t.priority}]</span>
                </button>
                <button onClick={() => deleteTaskApi(t.id).then(loadAll)} className="text-rose-500">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>

        {/* Reminders */}
        <div className="glass-card rounded-2xl p-5 shadow-soft space-y-4">
          <div className="flex items-center gap-2">
            <Bell className="w-5 h-5 text-violet-600" />
            <h3 className="text-base font-semibold text-slate-900">Reminders</h3>
          </div>
          <form onSubmit={handleAddReminder} className="space-y-2">
            <input
              type="text"
              value={remTitle}
              onChange={(e) => setRemTitle(e.target.value)}
              placeholder="Reminder title..."
              className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-sm"
              required
            />
            <div className="flex gap-2">
              <input
                type="datetime-local"
                value={remTime}
                onChange={(e) => setRemTime(e.target.value)}
                className="flex-1 px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-xs"
                required
              />
              <button type="submit" className="px-3 py-2 rounded-xl bg-violet-600 text-white text-xs font-medium">
                Add
              </button>
            </div>
          </form>

          <div className="space-y-2 max-h-72 overflow-y-auto">
            {reminders.map((r) => (
              <div key={r.id} className="flex items-center justify-between p-2.5 rounded-xl bg-white border border-sky-100 text-xs">
                <div>
                  <div className={`font-medium ${r.sent ? "line-through text-slate-400" : "text-slate-800"}`}>
                    {r.title}
                  </div>
                  <div className="text-[11px] text-sky-700">{new Date(r.remind_at).toLocaleString()}</div>
                </div>
                {!r.sent && (
                  <button
                    onClick={() => completeReminderApi(r.id).then(loadAll)}
                    className="text-emerald-600 hover:text-emerald-700"
                    title="Mark Completed"
                  >
                    <CheckCircle2 className="w-4 h-4" />
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>

        {/* Calendar */}
        <div className="glass-card rounded-2xl p-5 shadow-soft space-y-4">
          <div className="flex items-center gap-2">
            <Calendar className="w-5 h-5 text-sky-600" />
            <h3 className="text-base font-semibold text-slate-900">Calendar Events</h3>
          </div>
          <form onSubmit={handleAddEvent} className="space-y-2">
            <input
              type="text"
              value={evTitle}
              onChange={(e) => setEvTitle(e.target.value)}
              placeholder="Event title..."
              className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-sm"
              required
            />
            <div className="flex gap-2">
              <input
                type="datetime-local"
                value={evTime}
                onChange={(e) => setEvTime(e.target.value)}
                className="flex-1 px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-xs"
                required
              />
              <button type="submit" className="px-3 py-2 rounded-xl bg-sky-600 text-white text-xs font-medium">
                Add
              </button>
            </div>
          </form>

          <div className="space-y-2 max-h-72 overflow-y-auto">
            {events.map((ev) => (
              <div key={ev.id} className="p-2.5 rounded-xl bg-white border border-sky-100 text-xs">
                <div className="font-semibold text-slate-800">{ev.title}</div>
                <div className="text-[11px] text-sky-700">{new Date(ev.start_time).toLocaleString()}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
