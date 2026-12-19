import { useCallback, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Bot,
  Briefcase,
  Calendar,
  Download,
  FileText,
  GraduationCap,
  Mail,
  MessageSquare,
  Mic,
  MicOff,
  Search,
  Send,
  Sparkles,
  Volume2,
  VolumeX,
  Workflow,
} from "lucide-react";
import { useVoiceAssistant } from "../hooks/useVoiceAssistant";
import { sendChatMessage } from "../services/api";
import type { AgentType, ChatMessage } from "../types";

const AGENTS: { id: AgentType; label: string; icon: any }[] = [
  { id: "auto", label: "Auto Router", icon: Sparkles },
  { id: "research", label: "Research", icon: Search },
  { id: "document", label: "Document", icon: FileText },
  { id: "email", label: "Email", icon: Mail },
  { id: "calendar", label: "Calendar", icon: Calendar },
  { id: "study", label: "Study", icon: GraduationCap },
  { id: "business", label: "Business", icon: Briefcase },
  { id: "automation", label: "Automation", icon: Workflow },
  { id: "whatsapp", label: "WhatsApp", icon: MessageSquare },
];

export function ChatWorkspace() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [selectedAgent, setSelectedAgent] = useState<AgentType>("auto");
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [sending, setSending] = useState(false);
  const [voiceReplyEnabled, setVoiceReplyEnabled] = useState(false);

  const submitPrompt = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || sending) return;

      const userMsg: ChatMessage = {
        id: crypto.randomUUID(),
        role: "user",
        content: trimmed,
        timestamp: new Date().toLocaleTimeString(),
      };
      setMessages((prev) => [...prev, userMsg]);
      setInput("");
      setSending(true);

      try {
        const res = await sendChatMessage(trimmed, conversationId, selectedAgent);
        if (res.conversation_id) setConversationId(res.conversation_id);
        const assistantMsg: ChatMessage = {
          id: crypto.randomUUID(),
          role: "assistant",
          content: res.reply,
          agentUsed: res.agent_used,
          artifacts: res.artifacts,
          trace: res.trace,
          timestamp: new Date().toLocaleTimeString(),
        };
        setMessages((prev) => [...prev, assistantMsg]);
        if (voiceReplyEnabled) {
          speak(res.reply);
        }
      } catch (err: any) {
        setMessages((prev) => [
          ...prev,
          {
            id: crypto.randomUUID(),
            role: "assistant",
            content: `Backend request failed: ${err?.response?.data?.detail || err.message}`,
            agentUsed: "system",
            timestamp: new Date().toLocaleTimeString(),
          },
        ]);
      } finally {
        setSending(false);
      }
    },
    [conversationId, selectedAgent, sending, voiceReplyEnabled]
  );

  const { supported, isListening, isSpeaking, transcript, toggleListening, speak, stopSpeaking } =
    useVoiceAssistant((finalText) => {
      submitPrompt(finalText);
    });

  return (
    <div className="glass-card rounded-2xl shadow-soft flex flex-col h-[calc(100vh-11rem)] overflow-hidden">
      {/* Agent Selector Strip */}
      <div className="px-4 py-3 border-b border-sky-100 bg-white/70 flex items-center gap-2 overflow-x-auto">
        {AGENTS.map((a) => {
          const Icon = a.icon;
          const active = selectedAgent === a.id;
          return (
            <button
              key={a.id}
              onClick={() => setSelectedAgent(a.id)}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium whitespace-nowrap transition ${
                active
                  ? "bg-gradient-to-r from-sky-500 to-violet-500 text-white shadow-sm"
                  : "bg-sky-50/70 text-slate-600 hover:bg-lavender-100 hover:bg-violet-50 hover:text-violet-700"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {a.label}
            </button>
          );
        })}
      </div>

      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto p-5 space-y-4">
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center max-w-lg mx-auto">
            <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-sky-100 to-violet-100 border border-sky-200 flex items-center justify-center mb-4">
              <Bot className="w-8 h-8 text-violet-600" />
            </div>
            <h2 className="text-xl font-semibold text-slate-800">Good evening. How can JARVIS assist?</h2>
            <p className="text-sm text-slate-500 mt-1.5">
              LangGraph supervisor automatically routes your request to Research, Document, Email,
              Calendar, Study, Business, Automation, or Personal WhatsApp agents.
            </p>
          </div>
        ) : (
          messages.map((m) => (
            <div
              key={m.id}
              className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-[82%] rounded-2xl px-4 py-3 text-sm shadow-sm ${
                  m.role === "user"
                    ? "bg-gradient-to-r from-sky-500 to-violet-500 text-white"
                    : "bg-white border border-sky-100 text-slate-800"
                }`}
              >
                {m.agentUsed && (
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-violet-600 mb-1">
                    {m.agentUsed} agent
                  </div>
                )}
                <div className="prose prose-sm max-w-none prose-slate">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown>
                </div>

                {m.artifacts && m.artifacts.length > 0 && (
                  <div className="mt-3 space-y-2">
                    {m.artifacts.map((art, i) => (
                      <a
                        key={i}
                        href={art.download_url}
                        className="flex items-center justify-between gap-3 px-3 py-2 rounded-xl bg-sky-50 border border-sky-200 text-sky-800 hover:bg-sky-100 transition"
                      >
                        <div className="flex items-center gap-2 text-xs font-medium">
                          <FileText className="w-4 h-4 text-sky-600" />
                          <span>{art.filename}</span>
                        </div>
                        <Download className="w-4 h-4" />
                      </a>
                    ))}
                  </div>
                )}

                <div
                  className={`text-[10px] mt-1.5 ${
                    m.role === "user" ? "text-sky-100" : "text-slate-400"
                  }`}
                >
                  {m.timestamp}
                </div>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Input + Voice Bar */}
      <div className="p-4 border-t border-sky-100 bg-white/80">
        {isListening && (
          <div className="mb-2 px-3 py-1.5 rounded-xl bg-violet-50 border border-violet-200 text-xs text-violet-700 flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-violet-600 animate-ping" />
            Listening: {transcript || "Speak now..."}
          </div>
        )}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            submitPrompt(input);
          }}
          className="flex items-center gap-2"
        >
          <button
            type="button"
            disabled={!supported}
            onClick={toggleListening}
            title={supported ? "Voice input (Web Speech API)" : "Voice not supported in this browser"}
            className={`p-2.5 rounded-xl border transition ${
              isListening
                ? "bg-violet-600 text-white border-violet-600"
                : "bg-sky-50 text-sky-700 border-sky-200 hover:bg-sky-100"
            }`}
          >
            {isListening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
          </button>

          <button
            type="button"
            onClick={() => {
              if (isSpeaking) stopSpeaking();
              setVoiceReplyEnabled((v) => !v);
            }}
            title="Toggle spoken responses"
            className={`p-2.5 rounded-xl border transition ${
              voiceReplyEnabled
                ? "bg-violet-100 text-violet-700 border-violet-300"
                : "bg-white text-slate-500 border-slate-200 hover:bg-slate-50"
            }`}
          >
            {voiceReplyEnabled ? <Volume2 className="w-4 h-4" /> : <VolumeX className="w-4 h-4" />}
          </button>

          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask JARVIS to research, generate a PDF/PPTX, draft an email, or message WhatsApp..."
            className="flex-1 px-4 py-2.5 rounded-xl bg-slate-50 border border-sky-200 focus:outline-none focus:ring-2 focus:ring-violet-400 text-sm"
          />

          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-sky-500 to-violet-500 text-white font-medium text-sm flex items-center gap-1.5 hover:opacity-95 disabled:opacity-50 transition shadow-sm"
          >
            <Send className="w-4 h-4" />
            {sending ? "Thinking..." : "Send"}
          </button>
        </form>
      </div>
    </div>
  );
}
