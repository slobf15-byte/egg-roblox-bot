import { NextRequest, NextResponse } from "next/server";
import { db } from "@/lib/db";
import { ensureVisitorSchema, validateVisitorMessage, visitorFingerprint } from "@/lib/visitor-messages";
export const dynamic = "force-dynamic";

export async function GET() {
  try {
    await ensureVisitorSchema();
    const result = await db.query("SELECT id, display_name, message_text, created_at FROM visitor_messages ORDER BY created_at DESC LIMIT 100");
    return NextResponse.json({ messages: result.rows });
  } catch {
    return NextResponse.json({ error: "تعذر تحميل رسائل المجلس حالياً." }, { status: 503 });
  }
}

export async function POST(req: NextRequest) {
  let body: unknown;
  try { body = await req.json(); } catch { return NextResponse.json({ error: "صيغة الرسالة غير صحيحة." }, { status: 400 }); }
  const input = body as { name?: unknown; message?: unknown };
  const checked = validateVisitorMessage(input?.name, input?.message);
  if (typeof checked === "string") return NextResponse.json({ error: checked }, { status: 400 });

  const forwarded = req.headers.get("x-forwarded-for")?.split(",")[0]?.trim();
  const ip = forwarded || req.headers.get("x-real-ip") || "unknown";
  const fingerprint = visitorFingerprint(ip);
  const client = await db.connect();
  try {
    await ensureVisitorSchema();
    await client.query("BEGIN");
    await client.query("SELECT pg_advisory_xact_lock(hashtext($1))", [fingerprint]);
    const rate = await client.query(
      "SELECT COUNT(*)::int AS count, EXTRACT(EPOCH FROM (NOW() - MAX(created_at)))::int AS seconds_since FROM visitor_message_submissions WHERE fingerprint=$1 AND created_at > NOW() - INTERVAL '24 hours'",
      [fingerprint]
    );
    if (rate.rows[0].count >= 5) {
      await client.query("ROLLBACK");
      return NextResponse.json({ error: "وصلت للحد اليومي: 5 رسائل خلال 24 ساعة." }, { status: 429 });
    }
    if (rate.rows[0].seconds_since !== null && rate.rows[0].seconds_since < 45) {
      await client.query("ROLLBACK");
      return NextResponse.json({ error: "انتظر قليلاً قبل إرسال رسالة أخرى." }, { status: 429 });
    }
    const inserted = await client.query(
      "INSERT INTO visitor_messages(display_name,message_text) VALUES($1,$2) RETURNING id,display_name,message_text,created_at",
      [checked.name, checked.message]
    );
    await client.query("INSERT INTO visitor_message_submissions(fingerprint) VALUES($1)", [fingerprint]);
    await client.query("DELETE FROM visitor_message_submissions WHERE created_at < NOW() - INTERVAL '2 days'");
    await client.query("COMMIT");
    return NextResponse.json({ ok: true, message: inserted.rows[0] }, { status: 201 });
  } catch {
    await client.query("ROLLBACK").catch(() => {});
    return NextResponse.json({ error: "تعذر إرسال الرسالة حالياً." }, { status: 503 });
  } finally { client.release(); }
}
