import { useEffect, useState } from "react";
import { MessageCircle, QrCode, RefreshCw, Send, Terminal } from "lucide-react";
import {
  fetchWhatsAppCommandsApi,
  fetchWhatsAppMessages,
  fetchWhatsAppStatus,
  sendWhatsAppMessageApi,
} from "../services/api";

export function WhatsAppPanel() {
  const [status, setStatus] = useState<any>(null);
  const [messages, setMessages] = useState<any[]>([]);
  const [commands, setCommands] = useState<any[]>([]);
  const [to, setTo] = useState("");
  const [text, setText] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const load = async () => {
    try {
      const [s, cmds] = await Promise.all([fetchWhatsAppStatus(), fetchWhatsAppCommandsApi()]);
      setStatus(s);
      setCommands(cmds || []);
      if (s.connected) {
        const m = await fetchWhatsAppMessages();
        setMessages(m.messages || []);
      }
    } catch {
      setStatus({ status: "offline", connected: false, detail: "Backend unreachable" });
    }
  };

  useEffect(() => {
    load();
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, []);

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    try {
      const res = await sendWhatsAppMessageApi(to, text);
      setFeedback(`Sent to ${res.jid}`);
      setText("");
      await load();
    } catch (err: any) {
      setFeedback(err?.response?.data?.detail || err.message);
    }
  };

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="glass-card rounded-2xl p-6 shadow-soft space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <MessageCircle className="w-5 h-5 text-sky-600" />
              <h2 className="text-lg font-semibold text-slate-900">Personal WhatsApp (Baileys)</h2>
            </div>
            <button onClick={load} className="p-2 rounded-xl bg-sky-50 text-sky-700 hover:bg-sky-100 transition">
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>

          <div className="p-3.5 rounded-xl bg-white border border-sky-100 text-sm">
            <div>
              <span className="font-medium text-slate-600">Live Status: </span>
              <span className="font-semibold capitalize text-violet-700">
                {status?.status?.replace("_", " ") || "checking..."}
              </span>
            </div>
            {status?.user && (
              <div className="text-xs text-slate-500 mt-1">
                Connected as: {status.user.name || "Paired Personal Account"}
              </div>
            )}
            {status?.detail && <div className="text-xs text-rose-600 mt-1">{status.detail}</div>}
          </div>

          {status?.qr && (
            <div className="flex flex-col items-center p-4 rounded-2xl bg-white border border-violet-200">
              <div className="flex items-center gap-1.5 text-xs font-medium text-violet-700 mb-2">
                <QrCode className="w-4 h-4" />
                Scan with Personal WhatsApp → Linked Devices
              </div>
              <img src={status.qr} alt="WhatsApp Baileys QR" className="w-52 h-52 rounded-lg" />
            </div>
          )}

          <form onSubmit={handleSend} className="space-y-3 pt-2">
            <input
              type="text"
              value={to}
              onChange={(e) => setTo(e.target.value)}
              placeholder="Phone number with country code or 'me'"
              className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-sky-200 text-sm"
              required
            />
            <textarea
              rows={3}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Message to send via personal WhatsApp..."
              className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-sky-200 text-sm"
              required
            />
            {feedback && <div className="text-xs text-sky-700">{feedback}</div>}
            <button
              type="submit"
              disabled={!status?.connected}
              className="w-full py-2.5 rounded-xl bg-gradient-to-r from-sky-500 to-violet-500 text-white font-medium text-sm flex items-center justify-center gap-1.5 disabled:opacity-50"
            >
              <Send className="w-4 h-4" />
              Send WhatsApp Message
            </button>
          </form>
        </div>

        <div className="glass-card rounded-2xl p-6 shadow-soft space-y-4">
          <h3 className="text-base font-semibold text-slate-900">Recent Messages</h3>
          {messages.length === 0 ? (
            <p className="text-sm text-slate-500">
              {status?.connected
                ? "No recent messages captured in this session yet."
                : "Connect WhatsApp via QR code to view live messages."}
            </p>
          ) : (
            <div className="space-y-2.5 max-h-96 overflow-y-auto">
              {messages.map((m) => (
                <div key={m.id} className="p-3 rounded-xl bg-white border border-sky-100 text-sm">
                  <div className="flex justify-between text-xs text-slate-500 mb-1">
                    <span className="font-semibold text-sky-700">{m.fromMe ? "Me" : m.pushName}</span>
                    <span>{new Date(m.timestamp).toLocaleTimeString()}</span>
                  </div>
                  <p className="text-slate-800">{m.text}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* WhatsApp Owner Command History */}
      <div className="glass-card rounded-2xl p-6 shadow-soft space-y-3">
        <div className="flex items-center gap-2">
          <Terminal className="w-4 h-4 text-violet-600" />
          <h3 className="text-base font-semibold text-slate-900">WhatsApp Command History</h3>
        </div>
        {commands.length === 0 ? (
          <p className="text-xs text-slate-500">
            No private WhatsApp commands executed yet. Message yourself on WhatsApp to control JARVIS from your phone.
          </p>
        ) : (
          <div className="space-y-2 max-h-60 overflow-y-auto">
            {commands.map((c) => (
              <div key={c.id} className="p-3 rounded-xl bg-white border border-sky-100 text-xs space-y-1">
                <div className="flex justify-between text-slate-500">
                  <span className="font-semibold text-violet-700 uppercase">[{c.intent}]</span>
                  <span>{new Date(c.created_at).toLocaleString()}</span>
                </div>
                <div className="font-medium text-slate-800">Command: {c.command_text}</div>
                <div className="text-slate-600 line-clamp-2">Reply: {c.reply_text}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
