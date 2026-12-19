import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Briefcase, Download, Search } from "lucide-react";
import { businessAnalyzeApi, generateResearchReportApi } from "../services/api";

export function ResearchBusinessPanel() {
  const [topic, setTopic] = useState("");
  const [researchFmt, setResearchFmt] = useState<string>("");
  const [researchRes, setResearchRes] = useState<any>(null);
  const [loadingResearch, setLoadingResearch] = useState(false);

  const [bizMode, setBizMode] = useState<"market" | "plan" | "analysis">("market");
  const [bizPrompt, setBizPrompt] = useState("");
  const [bizFmt, setBizFmt] = useState<string>("");
  const [bizRes, setBizRes] = useState<any>(null);
  const [loadingBiz, setLoadingBiz] = useState(false);

  const runResearch = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoadingResearch(true);
    try {
      const data = await generateResearchReportApi(topic, researchFmt || undefined);
      setResearchRes(data);
    } finally {
      setLoadingResearch(false);
    }
  };

  const runBusiness = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoadingBiz(true);
    try {
      const data = await businessAnalyzeApi(bizMode, bizPrompt, bizFmt || undefined);
      setBizRes(data);
    } finally {
      setLoadingBiz(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
      {/* Research Agent */}
      <div className="glass-card rounded-2xl p-6 shadow-soft space-y-4">
        <div className="flex items-center gap-2">
          <Search className="w-5 h-5 text-sky-600" />
          <h2 className="text-lg font-semibold text-slate-900">Research Agent & Export</h2>
        </div>

        <form onSubmit={runResearch} className="space-y-3">
          <input
            type="text"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="Research topic (e.g., Quantum computing breakthroughs 2026)"
            className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-sky-200 text-sm"
            required
          />
          <div className="flex items-center gap-2">
            <select
              value={researchFmt}
              onChange={(e) => setResearchFmt(e.target.value)}
              className="px-3 py-2 rounded-xl bg-white border border-sky-200 text-xs"
            >
              <option value="">View in UI only</option>
              <option value="pdf">Export as PDF</option>
              <option value="docx">Export as Word (DOCX)</option>
              <option value="xlsx">Export as Excel (XLSX)</option>
            </select>
            <button
              type="submit"
              disabled={loadingResearch}
              className="flex-1 py-2 rounded-xl bg-gradient-to-r from-sky-500 to-violet-500 text-white text-sm font-medium"
            >
              {loadingResearch ? "Researching..." : "Run Research"}
            </button>
          </div>
        </form>

        {researchRes && (
          <div className="space-y-3 pt-2 border-t border-sky-100">
            {researchRes.artifact && (
              <a
                href={researchRes.artifact.download_url}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-sky-50 border border-sky-200 text-sky-700 text-xs font-medium"
              >
                <Download className="w-3.5 h-3.5" />
                Download {researchRes.artifact.filename}
              </a>
            )}
            <div className="prose prose-sm max-w-none max-h-72 overflow-y-auto bg-white p-3.5 rounded-xl border border-sky-100">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{researchRes.report}</ReactMarkdown>
            </div>
            <div className="space-y-1.5">
              <div className="text-xs font-semibold text-slate-700">
                Verified Sources ({researchRes.sources?.length || 0}):
              </div>
              <ul className="space-y-1 max-h-32 overflow-y-auto text-xs">
                {(researchRes.sources || []).map((s: any, idx: number) => (
                  <li key={idx} className="truncate">
                    <a
                      href={s.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-sky-700 hover:underline"
                    >
                      [{idx + 1}] {s.title || s.url} {s.fetched ? "✓" : "(snippet only)"}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </div>

      {/* Business Assistant */}
      <div className="glass-card rounded-2xl p-6 shadow-soft space-y-4">
        <div className="flex items-center gap-2">
          <Briefcase className="w-5 h-5 text-violet-600" />
          <h2 className="text-lg font-semibold text-slate-900">Business Assistant</h2>
        </div>

        <form onSubmit={runBusiness} className="space-y-3">
          <div className="grid grid-cols-3 gap-2">
            {(["market", "plan", "analysis"] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setBizMode(m)}
                className={`py-1.5 rounded-xl text-xs font-medium capitalize border ${
                  bizMode === m
                    ? "bg-violet-600 text-white border-transparent"
                    : "bg-white text-slate-600 border-sky-200"
                }`}
              >
                {m}
              </button>
            ))}
          </div>

          <textarea
            rows={3}
            value={bizPrompt}
            onChange={(e) => setBizPrompt(e.target.value)}
            placeholder="Describe your market, competitor, business idea, or metrics..."
            className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-sky-200 text-sm"
            required
          />

          <div className="flex items-center gap-2">
            <select
              value={bizFmt}
              onChange={(e) => setBizFmt(e.target.value)}
              className="px-3 py-2 rounded-xl bg-white border border-sky-200 text-xs"
            >
              <option value="">View in UI only</option>
              <option value="pdf">Export PDF</option>
              <option value="docx">Export DOCX</option>
              <option value="xlsx">Export XLSX</option>
              <option value="pptx">Export PPTX</option>
            </select>
            <button
              type="submit"
              disabled={loadingBiz}
              className="flex-1 py-2 rounded-xl bg-gradient-to-r from-sky-500 to-violet-500 text-white text-sm font-medium"
            >
              {loadingBiz ? "Analyzing..." : "Run Analysis"}
            </button>
          </div>
        </form>

        {bizRes && (
          <div className="space-y-3 pt-2 border-t border-sky-100">
            {bizRes.artifact && (
              <a
                href={bizRes.artifact.download_url}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-violet-50 border border-violet-200 text-violet-700 text-xs font-medium"
              >
                <Download className="w-3.5 h-3.5" />
                Download {bizRes.artifact.filename}
              </a>
            )}
            <div className="prose prose-sm max-w-none max-h-72 overflow-y-auto bg-white p-3.5 rounded-xl border border-sky-100">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{bizRes.analysis}</ReactMarkdown>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
