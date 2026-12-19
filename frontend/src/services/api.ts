import axios from "axios";
import type { AgentType, GeneratedDoc, SystemHealth } from "../types";

const rawApiUrl = (import.meta as any).env?.VITE_API_URL as string | undefined;
const apiBase = rawApiUrl ? `${rawApiUrl.replace(/\/+$/, "")}/api` : "/api";

const api = axios.create({
  baseURL: apiBase,
  timeout: 60000,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("jarvis_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export async function fetchSystemHealth(): Promise<SystemHealth> {
  const { data } = await api.get<SystemHealth>("/health");
  return data;
}

// --- Auth ---
export async function registerUserApi(email: string, full_name: string, password: string) {
  const { data } = await api.post("/auth/register", { email, full_name, password });
  return data;
}

export async function loginUserApi(email: string, password: string) {
  const { data } = await api.post("/auth/login", { email, password });
  return data;
}

// --- Chat ---
export async function sendChatMessage(
  message: string,
  conversationId?: number | null,
  preferredAgent?: AgentType
) {
  const { data } = await api.post("/chat", {
    message,
    conversation_id: conversationId ?? null,
    preferred_agent: preferredAgent && preferredAgent !== "auto" ? preferredAgent : null,
  });
  return data;
}

// --- Autonomous Workflows & Persistent Schedules ---
export async function listWorkflowsApi() {
  const { data } = await api.get("/workflows");
  return data;
}

export async function planWorkflowApi(
  name: string,
  goal: string,
  notify_whatsapp = false,
  whatsapp_recipient = "me"
) {
  const { data } = await api.post("/workflows/plan", {
    name,
    goal,
    notify_whatsapp,
    whatsapp_recipient,
  });
  return data;
}

export async function listSchedulesApi() {
  const { data } = await api.get("/schedules");
  return data.schedules;
}

export async function createScheduleApi(payload: {
  natural_instruction?: string;
  name?: string;
  goal?: string;
  cron_expression?: string;
  run_at?: string;
  notify_whatsapp?: boolean;
}) {
  const { data } = await api.post("/schedules", payload);
  return data;
}

export async function runScheduleNowApi(id: number) {
  const { data } = await api.post(`/schedules/${id}/run-now`);
  return data;
}

export async function toggleScheduleApi(id: number, enabled: boolean) {
  const { data } = await api.patch(`/schedules/${id}`, { enabled });
  return data;
}

export async function deleteScheduleApi(id: number) {
  const { data } = await api.delete(`/schedules/${id}`);
  return data;
}

export async function approveWorkflowApi(wfId: number) {
  const { data } = await api.post(`/workflows/${wfId}/approve`);
  return data;
}

export async function cancelWorkflowApi(wfId: number) {
  const { data } = await api.post(`/workflows/${wfId}/cancel`);
  return data;
}

// --- Personal Assistant (Tasks, Reminders, Daily Summary, Calendar) ---
export async function listTasksApi() {
  const { data } = await api.get("/tasks");
  return data;
}

export async function createTaskApi(payload: { title: string; priority: string; description?: string }) {
  const { data } = await api.post("/tasks", payload);
  return data;
}

export async function updateTaskStatusApi(id: number, status: string) {
  const { data } = await api.patch(`/tasks/${id}`, { status });
  return data;
}

export async function deleteTaskApi(id: number) {
  const { data } = await api.delete(`/tasks/${id}`);
  return data;
}

export async function fetchDailySummaryApi() {
  const { data } = await api.get("/assistant/daily-summary");
  return data;
}

export async function listRemindersApi() {
  const { data } = await api.get("/reminders");
  return data;
}

export async function createReminderApi(payload: {
  title: string;
  remind_at: string;
  channel?: string;
}) {
  const { data } = await api.post("/reminders", payload);
  return data;
}

export async function completeReminderApi(id: number) {
  const { data } = await api.patch(`/reminders/${id}/complete`);
  return data;
}

export async function listCalendarEventsApi() {
  const { data } = await api.get("/calendar/events");
  return data;
}

export async function createCalendarEventApi(payload: {
  title: string;
  description?: string;
  start_time: string;
  location?: string;
}) {
  const { data } = await api.post("/calendar/events", payload);
  return data;
}

// --- Document Studio & Document Intelligence ---
export async function generateDocumentApi(payload: {
  doc_type: "pdf" | "docx" | "xlsx" | "pptx" | "csv" | "txt";
  title: string;
  content?: string;
  prompt?: string;
}) {
  const { data } = await api.post("/documents/generate", payload);
  return data;
}

export async function listDocumentsApi(): Promise<GeneratedDoc[]> {
  const { data } = await api.get<{ documents: GeneratedDoc[] }>("/documents");
  return data.documents;
}

export async function uploadDocumentApi(file: File) {
  const form = new FormData();
  form.append("file", file);
  const { data } = await api.post("/documents/upload", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function listUploadedDocumentsApi() {
  const { data } = await api.get("/documents/uploaded");
  return data.documents;
}

export async function askUploadedDocumentApi(document_id: number, question: string) {
  const { data } = await api.post("/documents/ask", { document_id, question });
  return data;
}

// --- Research, Study & Business ---
export async function generateResearchReportApi(topic: string, export_format?: string) {
  const { data } = await api.post("/research/report", {
    topic,
    export_format: export_format || null,
  });
  return data;
}

export async function studyGenerateApi(mode: string, topic: string, document_id?: number | null) {
  const { data } = await api.post("/study/generate", {
    mode,
    topic,
    document_id: document_id ?? null,
  });
  return data;
}

export async function businessAnalyzeApi(mode: string, prompt: string, export_format?: string) {
  const { data } = await api.post("/business/analyze", {
    mode,
    prompt,
    export_format: export_format || null,
  });
  return data;
}

// --- Email & Gmail OAuth ---
export async function fetchEmailStatusApi() {
  const { data } = await api.get("/email/status");
  return data;
}

export async function fetchGmailAuthUrlApi() {
  const { data } = await api.get("/email/oauth/url");
  return data.auth_url as string;
}

export async function fetchGmailMessagesApi(q = "") {
  const { data } = await api.get("/email/messages", { params: { q } });
  return data;
}

export async function summarizeInboxApi(q = "") {
  const { data } = await api.post("/email/summarize", null, { params: { q } });
  return data;
}

export async function draftEmailApi(recipient: string, context: string, tone = "professional") {
  const { data } = await api.post("/email/draft", { recipient, context, tone });
  return data;
}

export async function sendEmailApprovedApi(to_email: string, subject: string, body: string) {
  const { data } = await api.post("/email/send", { to_email, subject, body, approved: true });
  return data;
}

// --- WhatsApp ---
export async function fetchWhatsAppStatus() {
  const { data } = await api.get("/whatsapp/status");
  return data;
}

export async function fetchWhatsAppMessages() {
  const { data } = await api.get("/whatsapp/messages");
  return data;
}

export async function sendWhatsAppMessageApi(to: string, message: string) {
  const { data } = await api.post("/whatsapp/send", { to, message });
  return data;
}

export async function fetchWhatsAppCommandsApi(limit = 30) {
  const { data } = await api.get("/whatsapp/commands", { params: { limit } });
  return data.commands;
}

// --- Notifications ---
export async function listNotificationsApi(limit = 40) {
  const { data } = await api.get("/notifications", { params: { limit } });
  return data;
}

export async function markNotificationReadApi(id: number) {
  const { data } = await api.patch(`/notifications/${id}/read`);
  return data;
}

export async function fetchNotificationPrefsApi() {
  const { data } = await api.get("/notifications/preferences");
  return data;
}

export async function updateNotificationPrefsApi(payload: {
  whatsapp_enabled?: boolean;
  browser_push_enabled?: boolean;
  notify_promotional?: boolean;
}) {
  const { data } = await api.put("/notifications/preferences", payload);
  return data;
}

// --- Email Monitor, Approvals & Bulk ---
export async function syncEmailNowApi() {
  const { data } = await api.post("/email/sync-now");
  return data;
}

export async function listEmailApprovalsApi() {
  const { data } = await api.get("/email/approvals");
  return data.approvals;
}

export async function createEmailApprovalApi(payload: {
  to_emails: string[];
  cc_emails?: string[];
  bcc_emails?: string[];
  subject: string;
  body: string;
  attachments?: string[];
  mode: "single" | "common" | "bcc" | "individual";
}) {
  const { data } = await api.post("/email/approvals", payload);
  return data;
}

export async function approveEmailOpApi(opId: string) {
  const { data } = await api.post(`/email/approvals/${opId}/approve`);
  return data;
}

export async function cancelEmailOpApi(opId: string) {
  const { data } = await api.post(`/email/approvals/${opId}/cancel`);
  return data;
}

export async function listEmailAuditApi() {
  const { data } = await api.get("/email/audit");
  return data.audit;
}
