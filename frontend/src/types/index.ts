export type AgentType =
  | "auto"
  | "research"
  | "document"
  | "email"
  | "calendar"
  | "study"
  | "business"
  | "automation"
  | "whatsapp";

export interface SystemHealth {
  backend: { status: string; service?: string };
  database: { status: string; detail?: string };
  sqlite?: { status: string; engine?: string; detail?: string };
  ai?: { status: string; model?: string; detail?: string };
  gemini: { status: string; model?: string; detail?: string };
  whatsapp: {
    status: string;
    connected: boolean;
    qr?: string | null;
    user?: { id: string; name?: string } | null;
    detail?: string | null;
  };
  email: { status: string; detail?: string; host?: string };
}

export interface ChatArtifact {
  type: string;
  doc_type: string;
  title: string;
  filename: string;
  download_url: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  agentUsed?: string;
  artifacts?: ChatArtifact[];
  trace?: string[];
  timestamp: string;
}

export interface GeneratedDoc {
  filename: string;
  doc_type: string;
  size_bytes: number;
  download_url: string;
}
