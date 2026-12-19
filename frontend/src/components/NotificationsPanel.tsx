import { useEffect, useState } from "react";
import { Bell, CheckCircle2, Smartphone } from "lucide-react";
import {
  fetchNotificationPrefsApi,
  listNotificationsApi,
  markNotificationReadApi,
  updateNotificationPrefsApi,
} from "../services/api";

export function NotificationsPanel() {
  const [items, setItems] = useState<any[]>([]);
  const [unread, setUnread] = useState(0);
  const [prefs, setPrefs] = useState<any>(null);
  const [pushStatus, setPushStatus] = useState<string>(
    typeof Notification !== "undefined" ? Notification.permission : "unsupported"
  );

  const load = async () => {
    try {
      const [n, p] = await Promise.all([listNotificationsApi(), fetchNotificationPrefsApi()]);
      setItems(n.notifications || []);
      setUnread(n.unread_count || 0);
      setPrefs(p);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    load();
    const id = setInterval(load, 8000);
    return () => clearInterval(id);
  }, []);

  const requestPush = async () => {
    if (typeof Notification === "undefined") return;
    const perm = await Notification.requestPermission();
    setPushStatus(perm);
    if ("serviceWorker" in navigator) {
      await navigator.serviceWorker.register("/sw.js");
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
      <div className="glass-card rounded-2xl p-6 shadow-soft space-y-4 lg:col-span-1 h-fit">
        <div className="flex items-center gap-2">
          <Smartphone className="w-5 h-5 text-sky-600" />
          <h2 className="text-base font-semibold text-slate-900">Mobile & Push Settings</h2>
        </div>
        <div className="text-xs text-slate-600">
          Browser Notification Permission: <strong className="capitalize">{pushStatus}</strong>
        </div>
        {pushStatus !== "granted" && pushStatus !== "unsupported" && (
          <button
            onClick={requestPush}
            className="w-full py-2 rounded-xl bg-gradient-to-r from-sky-500 to-violet-500 text-white text-xs font-medium"
          >
            Enable Mobile / Browser Push
          </button>
        )}

        {prefs && (
          <div className="space-y-2.5 pt-2 border-t border-sky-100 text-xs">
            <label className="flex items-center justify-between">
              <span>Forward urgent alerts to WhatsApp</span>
              <input
                type="checkbox"
                checked={prefs.whatsapp_enabled}
                onChange={(e) =>
                  updateNotificationPrefsApi({ whatsapp_enabled: e.target.checked }).then(setPrefs)
                }
              />
            </label>
            <label className="flex items-center justify-between">
              <span>Browser / PWA notifications</span>
              <input
                type="checkbox"
                checked={prefs.browser_push_enabled}
                onChange={(e) =>
                  updateNotificationPrefsApi({ browser_push_enabled: e.target.checked }).then(setPrefs)
                }
              />
            </label>
            <label className="flex items-center justify-between">
              <span>Notify on promotional emails</span>
              <input
                type="checkbox"
                checked={prefs.notify_promotional}
                onChange={(e) =>
                  updateNotificationPrefsApi({ notify_promotional: e.target.checked }).then(setPrefs)
                }
              />
            </label>
          </div>
        )}
      </div>

      <div className="glass-card rounded-2xl p-6 shadow-soft lg:col-span-2 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Bell className="w-5 h-5 text-violet-600" />
            <h2 className="text-lg font-semibold text-slate-900">
              Central Notifications ({unread} unread)
            </h2>
          </div>
        </div>

        {items.length === 0 ? (
          <p className="text-sm text-slate-500">No notifications recorded yet.</p>
        ) : (
          <div className="space-y-2.5 max-h-[480px] overflow-y-auto">
            {items.map((n) => (
              <div
                key={n.id}
                className={`p-3.5 rounded-xl border text-xs space-y-1 ${
                  n.is_read ? "bg-white border-sky-100" : "bg-sky-50/70 border-sky-300"
                }`}
              >
                <div className="flex justify-between items-start gap-2">
                  <div className="font-semibold text-slate-900">
                    [{n.category.toUpperCase()}] {n.title}
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {n.whatsapp_sent && (
                      <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[10px]">
                        WA Sent
                      </span>
                    )}
                    {!n.is_read && (
                      <button
                        onClick={() => markNotificationReadApi(n.id).then(load)}
                        className="text-sky-700 hover:underline flex items-center gap-1"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" /> Mark read
                      </button>
                    )}
                  </div>
                </div>
                <p className="text-slate-700 whitespace-pre-wrap">{n.body}</p>
                <div className="text-[10px] text-slate-400">
                  {new Date(n.created_at).toLocaleString()}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
