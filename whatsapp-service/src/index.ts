import express from "express";
import cors from "cors";
import http from "http";
import path from "path";
import fs from "fs";
import dotenv from "dotenv";
import pino from "pino";
import QRCode from "qrcode";
import { WebSocketServer, WebSocket } from "ws";
import makeWASocket, {
  DisconnectReason,
  downloadMediaMessage,
  fetchLatestBaileysVersion,
  jidNormalizedUser,
  useMultiFileAuthState,
  WASocket,
} from "@whiskeysockets/baileys";
import { Boom } from "@hapi/boom";

dotenv.config({ path: path.resolve(__dirname, "../../.env") });

process.on("unhandledRejection", (reason) => {
  console.error("[JARVIS WhatsApp Baileys] Unhandled Rejection:", reason);
});

process.on("uncaughtException", (err) => {
  console.error("[JARVIS WhatsApp Baileys] Uncaught Exception:", err);
});

const PORT = Number(process.env.WHATSAPP_PORT || 3001);
const BACKEND_URL = process.env.BACKEND_URL || `http://localhost:${process.env.BACKEND_PORT || 8000}`;
const AUTHORIZED_WA_JID = process.env.AUTHORIZED_WHATSAPP_JID || "";
const AUTH_DIR = path.resolve(__dirname, "../auth_info_baileys");
const sentMessageIds = new Set<string>();

const app = express();
app.use(cors());
app.use(express.json());

const server = http.createServer(app);
const wss = new WebSocketServer({ server });

type ConnectionState = "disconnected" | "connecting" | "qr_ready" | "connected";

interface StoredMessage {
  id: string;
  from: string;
  pushName: string;
  text: string;
  fromMe: boolean;
  timestamp: string;
}

let sock: WASocket | null = null;
let connectionState: ConnectionState = "disconnected";
let currentQrDataUrl: string | null = null;
let connectedUser: { id: string; name?: string } | null = null;
let lastError: string | null = null;
const recentMessages: StoredMessage[] = [];

function broadcast(payload: unknown) {
  const data = JSON.stringify(payload);
  wss.clients.forEach((client) => {
    if (client.readyState === WebSocket.OPEN) {
      client.send(data);
    }
  });
}

function getStatusPayload() {
  return {
    status: connectionState,
    connected: connectionState === "connected",
    qr: currentQrDataUrl,
    user: connectedUser,
    detail: lastError,
  };
}

async function startBaileys() {
  connectionState = "connecting";
  lastError = null;
  broadcast({ type: "status", ...getStatusPayload() });

  const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
  const { version } = await fetchLatestBaileysVersion();

  sock = makeWASocket({
    version,
    logger: pino({ level: "silent" }),
    auth: state,
    printQRInTerminal: false,
    browser: ["JARVIS AI", "Chrome", "1.0.0"],
  });

  sock.ev.on("creds.update", saveCreds);

  sock.ev.on("connection.update", async (update) => {
    const { connection, lastDisconnect, qr } = update;

    if (qr) {
      currentQrDataUrl = await QRCode.toDataURL(qr);
      connectionState = "qr_ready";
      broadcast({ type: "status", ...getStatusPayload() });
    }

    if (connection === "open") {
      connectionState = "connected";
      currentQrDataUrl = null;
      lastError = null;
      connectedUser = sock?.user
        ? { id: sock.user.id, name: sock.user.name }
        : null;
      broadcast({ type: "status", ...getStatusPayload() });
    }

    if (connection === "close") {
      const statusCode = (lastDisconnect?.error as Boom)?.output?.statusCode;
      const shouldReconnect = statusCode !== DisconnectReason.loggedOut;
      connectionState = "disconnected";
      connectedUser = null;
      currentQrDataUrl = null;
      lastError = lastDisconnect?.error?.message || "Connection closed";
      broadcast({ type: "status", ...getStatusPayload() });

      if (shouldReconnect) {
        setTimeout(() => {
          startBaileys().catch((err) => {
            lastError = String(err);
          });
        }, 4000);
      }
    }
  });

  sock.ev.on("messages.upsert", async ({ messages, type }) => {
    if (type !== "notify") return;

    for (const msg of messages) {
      const remoteJid = msg.key.remoteJid || "";
      if (!remoteJid || remoteJid === "status@broadcast" || remoteJid.endsWith("@g.us")) {
        continue;
      }

      const unwrapped = msg.message?.ephemeralMessage?.message || msg.message;
      const imageMsg = unwrapped?.imageMessage;
      const audioMsg = unwrapped?.audioMessage;
      const docMsg = unwrapped?.documentMessage;
      const videoMsg = unwrapped?.videoMessage;

      // Handle incoming multimodal media (image, audio voice note, document, video)
      if (!msg.key.fromMe && (imageMsg || audioMsg || docMsg || videoMsg)) {
        const mediaType = imageMsg
          ? "image"
          : audioMsg
          ? "audio"
          : docMsg
          ? "document"
          : "video";
        const caption =
          imageMsg?.caption || docMsg?.caption || videoMsg?.caption || "";
        const mimeType =
          imageMsg?.mimetype ||
          audioMsg?.mimetype ||
          docMsg?.mimetype ||
          videoMsg?.mimetype ||
          "application/octet-stream";
        const filename = docMsg?.fileName || undefined;

        console.log(`[WhatsApp Media] type=${mediaType} mime=${mimeType} from=${remoteJid}`);

        try {
          if (mediaType === "video") {
            if (sock && connectionState === "connected") {
              await sock.sendMessage(remoteJid, {
                text: "Video analysis is not enabled yet. Please send a photo, screenshot, voice note, or PDF/DOCX/XLSX/TXT document.",
              });
            }
            continue;
          }

          const mediaBuffer = (await downloadMediaMessage(
            msg,
            "buffer",
            {}
          )) as Buffer;

          if (!mediaBuffer || mediaBuffer.length === 0) {
            throw new Error("Downloaded media buffer is empty.");
          }
          if (mediaBuffer.length > 10 * 1024 * 1024) {
            if (sock && connectionState === "connected") {
              await sock.sendMessage(remoteJid, {
                text: "That file is larger than 10 MB. Please send a smaller image, voice note, or document.",
              });
            }
            continue;
          }

          const resp = await fetch(`${BACKEND_URL}/api/whatsapp/incoming-media`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              from_jid: remoteJid,
              sender_name: msg.pushName || remoteJid,
              media_type: mediaType,
              mime_type: mimeType,
              media_base64: mediaBuffer.toString("base64"),
              caption,
              filename,
            }),
          });

          if (!resp.ok) {
            const errText = await resp.text();
            console.error(`[WhatsApp Media -> FastAPI] HTTP ${resp.status}: ${errText}`);
            if (sock && connectionState === "connected") {
              await sock.sendMessage(remoteJid, {
                text: "I received your media, but encountered an error while analyzing it. Please try again.",
              });
            }
            continue;
          }

          const data = (await resp.json()) as { reply?: string; agent_used?: string };
          if (data.reply && sock && connectionState === "connected") {
            await sock.sendMessage(remoteJid, { text: data.reply });
            console.log(`[WhatsApp Media Reply Sent] to=${remoteJid} agent=${data.agent_used || "media"}`);
          }
        } catch (err) {
          console.error("[WhatsApp Media Processing Error]:", err);
        }
        continue;
      }

      const text =
        unwrapped?.conversation ||
        unwrapped?.extendedTextMessage?.text ||
        "";
      if (!text.trim()) continue;

      const entry: StoredMessage = {
        id: msg.key.id || String(Date.now()),
        from: remoteJid,
        pushName: msg.pushName || remoteJid,
        text,
        fromMe: Boolean(msg.key.fromMe),
        timestamp: new Date().toISOString(),
      };
      recentMessages.unshift(entry);
      if (recentMessages.length > 100) recentMessages.pop();
      broadcast({ type: "message", message: entry });

      const msgId = msg.key.id || "";
      // Ignore JARVIS's own sent replies to prevent infinite loops
      if (msg.key.fromMe && sentMessageIds.has(msgId)) {
        sentMessageIds.delete(msgId);
        continue;
      }

      const ownIdBare = sock?.user?.id ? sock.user.id.split(":")[0].split("@")[0] : "";
      const ownLidBare = sock?.user?.lid ? sock.user.lid.split(":")[0].split("@")[0] : "";
      const remoteBare = remoteJid.split(":")[0].split("@")[0];
      const isSelfChat = Boolean(
        msg.key.fromMe &&
          ((ownIdBare && remoteBare === ownIdBare) || (ownLidBare && remoteBare === ownLidBare))
      );
      const isOwner = isSelfChat || Boolean(AUTHORIZED_WA_JID && remoteJid === AUTHORIZED_WA_JID);

      // Ignore outgoing messages to other contacts
      if (msg.key.fromMe && !isOwner) continue;

      console.log(`[WhatsApp Incoming] from=${remoteJid} isOwner=${isOwner} name="${entry.pushName}"`);

      try {
        const resp = await fetch(`${BACKEND_URL}/api/whatsapp/incoming`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            from_jid: remoteJid,
            sender_name: entry.pushName,
            message: text,
            message_id: entry.id,
            is_owner: isOwner,
          }),
        });

        if (!resp.ok) {
          const errText = await resp.text();
          console.error(`[WhatsApp -> FastAPI] HTTP ${resp.status}: ${errText}`);
          continue;
        }

        const data = (await resp.json()) as {
          reply?: string;
          agent_used?: string;
          artifact?: { filename?: string; doc_type?: string } | null;
        };
        if (data.reply && sock && connectionState === "connected") {
          const sent = await sock.sendMessage(remoteJid, { text: data.reply });
          if (sent?.key?.id) {
            sentMessageIds.add(sent.key.id);
            if (sentMessageIds.size > 500) sentMessageIds.clear();
          }
          const outEntry: StoredMessage = {
            id: sent?.key?.id || String(Date.now()),
            from: remoteJid,
            pushName: "JARVIS",
            text: data.reply,
            fromMe: true,
            timestamp: new Date().toISOString(),
          };
          recentMessages.unshift(outEntry);
          if (recentMessages.length > 100) recentMessages.pop();
          broadcast({ type: "message", message: outEntry });
          console.log(`[WhatsApp Reply Sent] to=${remoteJid} agent=${data.agent_used || "general"}`);

          // Deliver generated document attachment if produced by Document Agent
          if (data.artifact?.filename) {
            const docPath = path.resolve(__dirname, "../../backend/generated_docs", path.basename(data.artifact.filename));
            if (fs.existsSync(docPath)) {
              const mimeMap: Record<string, string> = {
                pdf: "application/pdf",
                docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                pptx: "application/vnd.presentationml.presentation",
              };
              const ext = (data.artifact.doc_type || "pdf").toLowerCase();
              await sock.sendMessage(remoteJid, {
                document: fs.readFileSync(docPath),
                mimetype: mimeMap[ext] || "application/octet-stream",
                fileName: data.artifact.filename,
              });
              console.log(`[WhatsApp Document Sent] to=${remoteJid} file=${data.artifact.filename}`);
            }
          }
        }
      } catch (err) {
        console.error("[WhatsApp Auto-Reply Error]:", err);
      }
    }
  });
}

app.get("/status", (_req, res) => {
  res.json(getStatusPayload());
});

app.get("/messages", (req, res) => {
  const limit = Number(req.query.limit || 30);
  res.json({
    connected: connectionState === "connected",
    messages: recentMessages.slice(0, limit),
  });
});

function resolveTargetJid(to: string): string {
  if (to === "me" && sock?.user) {
    if (sock.user.lid) {
      return jidNormalizedUser(sock.user.lid);
    }
    return jidNormalizedUser(sock.user.id);
  }
  const digits = to.replace(/[^0-9]/g, "");
  return to.includes("@") ? to : `${digits}@s.whatsapp.net`;
}

app.post("/send", async (req, res) => {
  const { to, message } = req.body as { to?: string; message?: string };
  if (!to || !message) {
    res.status(400).json({ error: "Both 'to' and 'message' are required." });
    return;
  }
  if (!sock || connectionState !== "connected") {
    res.status(503).json({
      error: "WhatsApp is not connected. Scan the QR code first.",
      status: connectionState,
    });
    return;
  }

  const jid = resolveTargetJid(to);

  try {
    const sent = await sock.sendMessage(jid, { text: message });
    console.log(`[WhatsApp Proactive Text] to=${jid}`);
    res.json({ sent: true, jid, messageId: sent?.key?.id });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post("/send-document", async (req, res) => {
  const { to, filename, docType, caption } = req.body as {
    to?: string;
    filename?: string;
    docType?: string;
    caption?: string;
  };
  if (!to || !filename) {
    res.status(400).json({ error: "Both 'to' and 'filename' are required." });
    return;
  }
  if (!sock || connectionState !== "connected") {
    res.status(503).json({
      error: "WhatsApp is not connected.",
      status: connectionState,
    });
    return;
  }

  const safeName = path.basename(filename);
  const docPath = path.resolve(__dirname, "../../backend/generated_docs", safeName);
  if (!fs.existsSync(docPath)) {
    res.status(404).json({ error: `Document not found: ${safeName}` });
    return;
  }

  const jid = resolveTargetJid(to);
  const mimeMap: Record<string, string> = {
    pdf: "application/pdf",
    docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    pptx: "application/vnd.presentationml.presentation",
  };
  const ext = (docType || path.extname(safeName).replace(".", "") || "pdf").toLowerCase();

  try {
    const sent = await sock.sendMessage(jid, {
      document: fs.readFileSync(docPath),
      mimetype: mimeMap[ext] || "application/octet-stream",
      fileName: safeName,
      caption: caption || undefined,
    });
    console.log(`[WhatsApp Proactive Document] to=${jid} file=${safeName}`);
    res.json({ sent: true, jid, filename: safeName, messageId: sent?.key?.id });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

app.post("/logout", async (_req, res) => {
  try {
    if (sock) {
      await sock.logout();
    }
    if (fs.existsSync(AUTH_DIR)) {
      fs.rmSync(AUTH_DIR, { recursive: true, force: true });
    }
    connectionState = "disconnected";
    connectedUser = null;
    currentQrDataUrl = null;
    await startBaileys();
    res.json({ ok: true, status: connectionState });
  } catch (err) {
    res.status(500).json({ error: String(err) });
  }
});

wss.on("connection", (ws) => {
  ws.send(JSON.stringify({ type: "status", ...getStatusPayload() }));
});

server.listen(PORT, () => {
  console.log(`[JARVIS WhatsApp Baileys] Listening on http://localhost:${PORT}`);
  startBaileys().catch((err) => {
    lastError = String(err);
    console.error("[JARVIS WhatsApp Baileys] Init error:", err);
  });
});
