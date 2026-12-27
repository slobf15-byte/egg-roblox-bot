import { createHash } from "node:crypto";
import { db } from "@/lib/db";

let schemaReady: Promise<void> | null = null;
export async function ensureVisitorSchema() {
  if (!schemaReady) {
    schemaReady = (async () => {
      await db.query(`
        CREATE TABLE IF NOT EXISTS visitor_messages (
          id BIGSERIAL PRIMARY KEY,
          display_name VARCHAR(24) NOT NULL,
          message_text VARCHAR(280) NOT NULL,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS visitor_messages_created_at_idx ON visitor_messages(created_at DESC);
        CREATE TABLE IF NOT EXISTS visitor_message_submissions (
          id BIGSERIAL PRIMARY KEY,
          fingerprint CHAR(64) NOT NULL,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS visitor_message_submissions_lookup_idx ON visitor_message_submissions(fingerprint, created_at DESC);
      `);
    })().catch(error => { schemaReady = null; throw error; });
  }
  return schemaReady;
}

const blockedTerms = [
  "كس ام","كسم","قحبة","شرموط","شرموطة","منيوك","طيز","زب","نيك","متناك","خرا","خريان",
  "fuck","shit","bitch","asshole","motherfucker","nigger","faggot",
  "سياسة","سياسي","سياسيين","انتخابات","حزب سياسي","رئيس الدولة","الحكومة","حكومه",
  "politics","political","election","president","government","politician","war propaganda"
];
function normalize(value: string) {
  return value.toLowerCase().normalize("NFKC")
    .replace(/[\u064B-\u065F\u0670\u0640]/g, "")
    .replace(/[أإآٱ]/g, "ا").replace(/ى/g, "ي").replace(/ة/g, "ه")
    .replace(/[0@]/g, "ا").replace(/[3]/g, "ع").replace(/[5]/g, "خ")
    .replace(/[7]/g, "ح").replace(/[9]/g, "ص")
    .replace(/[._*\-\s\p{P}\p{S}]+/gu, "");
}
const normalizedTerms = blockedTerms.map(normalize);
export function validateVisitorMessage(name: unknown, message: unknown) {
  if (typeof name !== "string" || typeof message !== "string") return "اكتب الاسم والرسالة بشكل صحيح.";
  const cleanName = name.trim().replace(/\s+/g, " ");
  const cleanMessage = message.trim().replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, "");
  if (cleanName.length < 2 || cleanName.length > 24) return "الاسم يجب أن يكون بين حرفين و24 حرفاً.";
  if (cleanMessage.length < 3 || cleanMessage.length > 280) return "الرسالة يجب أن تكون بين 3 و280 حرفاً.";
  if (/[<>]/.test(cleanName + cleanMessage)) return "الرموز أو الأكواد غير مسموحة.";
  if (/(https?:\/\/|www\.|discord\.gg|t\.me\/)/i.test(cleanMessage)) return "الروابط والإعلانات غير مسموحة.";
  const normalized = normalize(cleanName + " " + cleanMessage);
  if (normalizedTerms.some(term => term && normalized.includes(term))) return "رسالتك تحتوي على كلمات غير مسموحة أو موضوعات خارج نطاق المجلس.";
  if (/(.)\1{7,}/u.test(cleanMessage) || /(https?:|www\.)/i.test(cleanMessage)) return "الرسالة تشبه الرسائل المزعجة.";
  return { name: cleanName, message: cleanMessage };
}
export function visitorFingerprint(ip: string) {
  return createHash("sha256").update((process.env.ADMIN_SESSION_TOKEN || process.env.BOT_INGEST_TOKEN || "eggslob-visitor") + ":" + ip).digest("hex");
}
