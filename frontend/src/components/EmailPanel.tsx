import { useEffect, useState } from "react";
import { CheckCircle2, Mail, RefreshCw, ShieldAlert, Sparkles, XCircle } from "lucide-react";
import {
  approveEmailOpApi,
  cancelEmailOpApi,
  createEmailApprovalApi,
  draftEmailApi,
  fetchEmailStatusApi,
  fetchGmailAuthUrlApi,
  fetchGmailMessagesApi,
  listDocumentsApi,
  listEmailApprovalsApi,
  listEmailAuditApi,
  summarizeInboxApi,
  syncEmailNowApi,
} from "../services/api";

export function EmailPanel() {
  const [status, setStatus] = useState<any>(null);
  const [messages, setMessages] = useState<any[]>([]);
  const [approvals, setApprovals] = useState<any[]>([]);
  const [audit, setAudit] = useState<any[]>([]);
  const [docs, setDocs] = useState<any[]>([]);
  const [summary, setSummary] = useState<string>("");
  const [query, setQuery] = useState("");

  const [toEmails, setToEmails] = useState("");
  const [ccEmails, setCcEmails] = useState("");
  const [bccEmails, setBccEmails] = useState("");
  const [mode, setMode] = useState<"single" | "common" | "bcc" | "individual">("common");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [selectedAtt, setSelectedAtt] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const loadAll = async () => {
    try {
      const [s, ap, au, d] = await Promise.all([
        fetchEmailStatusApi(),
        listEmailApprovalsApi(),
        listEmailAuditApi(),
        listDocumentsApi(),
      ]);
      setStatus(s);
      setApprovals(ap || []);
      setAudit(au || []);
      setDocs(d || []);
      if (s.gmail?.status === "connected") {
        const m = await fetchGmailMessagesApi(query);
        setMessages(m.messages || []);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleConnectGmail = async () => {
    try {
      const url = await fetchGmailAuthUrlApi();
      window.location.href = url;
    } catch (err: any) {
      setFeedback(err?.response?.data?.detail || err.message);
    }
  };

  const handleQueueApproval = async (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    const parseList = (s: string) =>
      s
        .split(/[\s,;]+/)
        .map((x) => x.trim())
        .filter(Boolean);
    try {
      const op = await createEmailApprovalApi({
        to_emails: parseList(toEmails),
        cc_emails: parseList(ccEmails),
        bcc_emails: parseList(bccEmails),
        subject,
        body,
        attachments: selectedAtt ? [selectedAtt] : [],
        mode,
      });
      setFeedback(`Prepared approval #${op.op_id}. Review and click Approve & Send below.`);
      await loadAll();
    } catch (err: any) {
      setFeedback(err?.response?.data?.detail || err.message);
    }
  };

  const handleDraft = async () => {
    setFeedback(null);
    try {
      const res = await draftEmailApi(toEmails, body || subject || "Follow up");
      setBody(res.draft);
    } catch (err: any) {
      setFeedback(err?.response?.data?.detail || err.message);
    }
  };

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Left: Gmail OAuth, Monitor & Inbox */}
        <div className="glass-card rounded-2xl p-6 shadow-soft space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Mail className="w-5 h-5 text-sky-600" />
              <h2 className="text-lg font-semibold text-slate-900">Gmail OAuth & Inbox Monitor</h2>
            </div>
            <div className="flex gap-1.5">
              <button
                onClick={() => syncEmailNowApi().then(loadAll)}
                className="px-2.5 py-1.5 rounded-xl bg-violet-50 text-violet-700 text-xs font-medium"
              >
                Sync Now
              </button>
              <button onClick={loadAll} className="p-2 rounded-xl bg-sky-50 text-sky-700">
                <RefreshCw className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-white border border-sky-100 text-xs space-y-1">
            <div>
              <span className="font-semibold text-slate-600">Gmail OAuth: </span>
              <span className="text-violet-700 font-medium capitalize">
                {status?.gmail?.status?.replace("_", " ") || "checking..."}
              </span>
            </div>
            <div className="text-slate-500">{status?.gmail?.detail}</div>
            <div className="text-slate-500">
              Background Monitor: {status?.monitor?.sync?.last_status || "idle"}
              {status?.monitor?.sync?.last_sync_at
                ? ` • Last sync: ${new Date(status.monitor.sync.last_sync_at).toLocaleString()}`
                : ""}
            </div>
            {status?.gmail?.status === "oauth_ready" && (
              <button
                onClick={handleConnectGmail}
                className="mt-2 px-3 py-1.5 rounded-lg bg-gradient-to-r from-sky-500 to-violet-500 text-white font-medium"
              >
                Connect Gmail via Google OAuth
              </button>
            )}
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search Gmail (e.g., from:professor or is:unread)"
              className="flex-1 px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-xs"
            />
            <button onClick={loadAll} className="px-3 py-2 rounded-xl bg-sky-50 border border-sky-200 text-sky-700 text-xs font-medium">
              Search
            </button>
            <button
              onClick={() => summarizeInboxApi(query).then((r) => setSummary(r.summary)).catch((e) => setFeedback(e?.response?.data?.detail || e.message))}
              className="px-3 py-2 rounded-xl bg-violet-50 border border-violet-200 text-violet-700 text-xs font-medium"
            >
              Summarize
            </button>
          </div>

          {summary && (
            <div className="p-3 rounded-xl bg-violet-50/70 border border-violet-200 text-xs text-slate-800 whitespace-pre-wrap">
              {summary}
            </div>
          )}

          <div className="space-y-2 max-h-52 overflow-y-auto">
            {messages.length === 0 ? (
              <p className="text-xs text-slate-500">No Gmail messages loaded.</p>
            ) : (
              messages.map((m) => (
                <div key={m.id} className="p-3 rounded-xl bg-white border border-sky-100 text-xs">
                  <div className="font-semibold text-slate-800">{m.subject}</div>
                  <div className="text-sky-700">{m.from}</div>
                  <div className="text-slate-500 mt-1">{m.snippet}</div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Right: Compose Single / Bulk Email with Preview & Approval */}
        <div className="glass-card rounded-2xl p-6 shadow-soft space-y-3">
          <h3 className="text-lg font-semibold text-slate-900">Compose & Bulk Email (Approval Queue)</h3>
          <form onSubmit={handleQueueApproval} className="space-y-2.5">
            <input
              type="text"
              value={toEmails}
              onChange={(e) => setToEmails(e.target.value)}
              placeholder="To (comma-separated for bulk)"
              className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-xs"
              required
            />
            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                value={ccEmails}
                onChange={(e) => setCcEmails(e.target.value)}
                placeholder="CC (optional)"
                className="px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-xs"
              />
              <input
                type="text"
                value={bccEmails}
                onChange={(e) => setBccEmails(e.target.value)}
                placeholder="BCC (optional)"
                className="px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-xs"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value as any)}
                className="px-3 py-2 rounded-xl bg-white border border-sky-200 text-xs"
              >
                <option value="common">Common Email</option>
                <option value="bcc">Bulk via BCC (Private)</option>
                <option value="individual">Individual Emails</option>
                <option value="single">Single Recipient</option>
              </select>
              <select
                value={selectedAtt}
                onChange={(e) => setSelectedAtt(e.target.value)}
                className="px-3 py-2 rounded-xl bg-white border border-sky-200 text-xs"
              >
                <option value="">No Attachment</option>
                {docs.map((d) => (
                  <option key={d.filename} value={d.filename}>
                    {d.filename}
                  </option>
                ))}
              </select>
            </div>
            <input
              type="text"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="Subject"
              className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-xs"
              required
            />
            <textarea
              rows={4}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              placeholder="Email body..."
              className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-sky-200 text-xs"
              required
            />
            {feedback && <div className="text-xs text-sky-700">{feedback}</div>}
            <div className="flex gap-2">
              <button
                type="button"
                onClick={handleDraft}
                className="px-3.5 py-2 rounded-xl bg-violet-50 border border-violet-200 text-violet-700 text-xs font-medium flex items-center gap-1"
              >
                <Sparkles className="w-3.5 h-3.5" /> AI Draft
              </button>
              <button
                type="submit"
                className="flex-1 py-2 rounded-xl bg-gradient-to-r from-sky-500 to-violet-500 text-white text-xs font-medium"
              >
                Prepare Preview & Request Approval
              </button>
            </div>
          </form>
        </div>
      </div>

      {/* Pending Approvals & Audit Log */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="glass-card rounded-2xl p-5 shadow-soft space-y-3">
          <div className="flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-amber-600" />
            <h3 className="text-sm font-semibold text-slate-900">Pending Email Approvals</h3>
          </div>
          {approvals.length === 0 ? (
            <p className="text-xs text-slate-500">No email approvals queued.</p>
          ) : (
            <div className="space-y-2 max-h-60 overflow-y-auto">
              {approvals.map((a) => (
                <div key={a.op_id} className="p-3 rounded-xl bg-white border border-sky-100 text-xs space-y-1.5">
                  <div className="flex justify-between font-semibold">
                    <span>#{a.op_id} • {a.subject}</span>
                    <span className="capitalize text-violet-700">{a.status}</span>
                  </div>
                  <div className="text-slate-500">
                    To: {a.to_emails?.join(", ")} ({a.mode})
                  </div>
                  {a.status === "pending" && (
                    <div className="flex gap-2 pt-1">
                      <button
                        onClick={() =>
                          approveEmailOpApi(a.op_id)
                            .then(() => {
                              setFeedback(`Approved & sent #${a.op_id}`);
                              return loadAll();
                            })
                            .catch((e) => setFeedback(e?.response?.data?.detail || e.message))
                        }
                        className="px-2.5 py-1 rounded bg-emerald-600 text-white flex items-center gap-1"
                      >
                        <CheckCircle2 className="w-3 h-3" /> Approve & Send
                      </button>
                      <button
                        onClick={() => cancelEmailOpApi(a.op_id).then(loadAll)}
                        className="px-2.5 py-1 rounded bg-rose-50 text-rose-700 flex items-center gap-1"
                      >
                        <XCircle className="w-3 h-3" /> Cancel
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="glass-card rounded-2xl p-5 shadow-soft space-y-3">
          <h3 className="text-sm font-semibold text-slate-900">Email Audit Log</h3>
          {audit.length === 0 ? (
            <p className="text-xs text-slate-500">No emails sent yet.</p>
          ) : (
            <div className="space-y-2 max-h-60 overflow-y-auto">
              {audit.map((au) => (
                <div key={au.id} className="p-2.5 rounded-xl bg-white border border-sky-100 text-xs">
                  <div className="font-semibold text-slate-800">{au.subject} ({au.status})</div>
                  <div className="text-slate-500 truncate">To: {au.recipients}</div>
                  <div className="text-[10px] text-sky-700 truncate">IDs: {au.provider_message_ids}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
