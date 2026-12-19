import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { BookOpen, Download, FileText, GraduationCap, Upload } from "lucide-react";
import {
  askUploadedDocumentApi,
  generateDocumentApi,
  listDocumentsApi,
  listUploadedDocumentsApi,
  studyGenerateApi,
  uploadDocumentApi,
} from "../services/api";
import type { GeneratedDoc } from "../types";

export function DocumentStudyPanel() {
  const [subTab, setSubTab] = useState<"intel" | "studio" | "study">("intel");

  // Document Intelligence
  const [uploaded, setUploaded] = useState<any[]>([]);
  const [selectedDocId, setSelectedDocId] = useState<number | null>(null);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [uploading, setUploading] = useState(false);

  // Document Studio
  const [docType, setDocType] = useState<"pdf" | "docx" | "xlsx" | "pptx" | "csv" | "txt">("pdf");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [generated, setGenerated] = useState<GeneratedDoc[]>([]);

  // Study Assistant
  const [studyMode, setStudyMode] = useState<"explain" | "notes" | "quiz" | "schedule">("notes");
  const [studyTopic, setStudyTopic] = useState("");
  const [studyOutput, setStudyOutput] = useState("");
  const [studyLoading, setStudyLoading] = useState(false);

  const refreshLists = async () => {
    try {
      const [u, g] = await Promise.all([listUploadedDocumentsApi(), listDocumentsApi()]);
      setUploaded(u);
      setGenerated(g);
      if (u.length > 0 && selectedDocId === null) setSelectedDocId(u[0].id);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    refreshLists();
  }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const res = await uploadDocumentApi(file);
      setSelectedDocId(res.id);
      await refreshLists();
    } finally {
      setUploading(false);
    }
  };

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedDocId || !question.trim()) return;
    const res = await askUploadedDocumentApi(selectedDocId, question);
    setAnswer(res.answer);
  };

  const handleGenerateDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    await generateDocumentApi({ doc_type: docType, title, content });
    setTitle("");
    setContent("");
    await refreshLists();
  };

  const handleStudy = async (e: React.FormEvent) => {
    e.preventDefault();
    setStudyLoading(true);
    try {
      const res = await studyGenerateApi(studyMode, studyTopic, selectedDocId);
      setStudyOutput(res.content);
    } finally {
      setStudyLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {[
          { id: "intel", label: "Document Intelligence (Upload & Q&A)", icon: BookOpen },
          { id: "studio", label: "Document Studio (PDF/DOCX/XLSX/PPTX)", icon: FileText },
          { id: "study", label: "Study Assistant (Notes, Quiz, Schedule)", icon: GraduationCap },
        ].map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              onClick={() => setSubTab(t.id as any)}
              className={`flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-medium border transition ${
                subTab === t.id
                  ? "bg-gradient-to-r from-sky-500 to-violet-500 text-white border-transparent"
                  : "bg-white text-slate-600 border-sky-200"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {subTab === "intel" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="glass-card rounded-2xl p-6 shadow-soft space-y-4">
            <h2 className="text-lg font-semibold text-slate-900">Upload & Analyze Document</h2>
            <label className="flex flex-col items-center justify-center p-6 border-2 border-dashed border-sky-300 rounded-2xl bg-sky-50/50 cursor-pointer hover:bg-sky-50">
              <Upload className="w-6 h-6 text-sky-600 mb-2" />
              <span className="text-xs font-medium text-slate-700">
                {uploading ? "Extracting & summarizing..." : "Click to upload PDF, DOCX, XLSX, or TXT"}
              </span>
              <input type="file" accept=".pdf,.docx,.xlsx,.txt,.md" onChange={handleUpload} className="hidden" />
            </label>

            <div className="space-y-2 max-h-60 overflow-y-auto">
              {uploaded.map((d) => (
                <div
                  key={d.id}
                  onClick={() => setSelectedDocId(d.id)}
                  className={`p-3 rounded-xl border cursor-pointer text-xs ${
                    selectedDocId === d.id
                      ? "bg-violet-50 border-violet-300"
                      : "bg-white border-sky-100"
                  }`}
                >
                  <div className="font-semibold text-slate-800">{d.filename}</div>
                  <div className="text-slate-500 mt-1 line-clamp-2">{d.summary}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="glass-card rounded-2xl p-6 shadow-soft space-y-4">
            <h3 className="text-lg font-semibold text-slate-900">Ask Questions About Document</h3>
            <form onSubmit={handleAsk} className="flex gap-2">
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask a question about the selected document..."
                className="flex-1 px-3.5 py-2 rounded-xl bg-slate-50 border border-sky-200 text-sm"
                required
              />
              <button
                type="submit"
                disabled={!selectedDocId}
                className="px-4 py-2 rounded-xl bg-gradient-to-r from-sky-500 to-violet-500 text-white text-sm font-medium disabled:opacity-50"
              >
                Ask
              </button>
            </form>
            {answer && (
              <div className="prose prose-sm max-w-none bg-white p-4 rounded-xl border border-sky-100 max-h-80 overflow-y-auto">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{answer}</ReactMarkdown>
              </div>
            )}
          </div>
        </div>
      )}

      {subTab === "studio" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <form onSubmit={handleGenerateDoc} className="glass-card rounded-2xl p-6 shadow-soft space-y-3">
            <h2 className="text-lg font-semibold text-slate-900">Generate Downloadable File</h2>
            <div className="grid grid-cols-3 sm:grid-cols-6 gap-2">
              {(["pdf", "docx", "xlsx", "pptx", "csv", "txt"] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setDocType(t)}
                  className={`py-2 rounded-xl text-xs font-semibold uppercase border ${
                    docType === t ? "bg-violet-600 text-white" : "bg-white text-slate-600 border-sky-200"
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Title"
              className="w-full px-3.5 py-2 rounded-xl bg-slate-50 border border-sky-200 text-sm"
              required
            />
            <textarea
              rows={6}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="Content..."
              className="w-full px-3.5 py-2 rounded-xl bg-slate-50 border border-sky-200 text-sm"
              required
            />
            <button
              type="submit"
              className="w-full py-2.5 rounded-xl bg-gradient-to-r from-sky-500 to-violet-500 text-white text-sm font-medium"
            >
              Generate {docType.toUpperCase()}
            </button>
          </form>

          <div className="glass-card rounded-2xl p-6 shadow-soft space-y-2">
            <h3 className="text-base font-semibold text-slate-900 mb-2">Generated Files</h3>
            {generated.map((g) => (
              <div key={g.filename} className="flex items-center justify-between p-3 rounded-xl bg-white border border-sky-100 text-xs">
                <span className="font-medium truncate">{g.filename}</span>
                <a href={g.download_url} className="text-sky-700 font-medium flex items-center gap-1">
                  <Download className="w-3.5 h-3.5" />
                  Download
                </a>
              </div>
            ))}
          </div>
        </div>
      )}

      {subTab === "study" && (
        <div className="glass-card rounded-2xl p-6 shadow-soft space-y-4">
          <h2 className="text-lg font-semibold text-slate-900">Study Assistant</h2>
          <form onSubmit={handleStudy} className="space-y-3">
            <div className="grid grid-cols-4 gap-2">
              {(["explain", "notes", "quiz", "schedule"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setStudyMode(m)}
                  className={`py-2 rounded-xl text-xs font-medium capitalize border ${
                    studyMode === m ? "bg-sky-600 text-white" : "bg-white text-slate-600 border-sky-200"
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>
            <div className="flex gap-2">
              <input
                type="text"
                value={studyTopic}
                onChange={(e) => setStudyTopic(e.target.value)}
                placeholder="Topic or instructions (optionally uses selected uploaded PDF/DOCX)"
                className="flex-1 px-3.5 py-2.5 rounded-xl bg-slate-50 border border-sky-200 text-sm"
                required
              />
              <button
                type="submit"
                disabled={studyLoading}
                className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-sky-500 to-violet-500 text-white text-sm font-medium"
              >
                {studyLoading ? "Generating..." : "Generate"}
              </button>
            </div>
          </form>
          {studyOutput && (
            <div className="prose prose-sm max-w-none bg-white p-4 rounded-xl border border-sky-100 max-h-96 overflow-y-auto">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{studyOutput}</ReactMarkdown>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
