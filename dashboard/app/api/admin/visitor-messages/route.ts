import { NextRequest, NextResponse } from "next/server";
import { db } from "@/lib/db";
import { ensureVisitorSchema } from "@/lib/visitor-messages";
export const dynamic = "force-dynamic";

export async function GET() {
  try {
    await ensureVisitorSchema();
    const result = await db.query("SELECT id,display_name,message_text,created_at FROM visitor_messages ORDER BY created_at DESC LIMIT 200");
    return NextResponse.json({ messages: result.rows });
  } catch {
    return NextResponse.json({ error: "تعذر تحميل الرسائل." }, { status: 503 });
  }
}
export async function DELETE(req: NextRequest) {
  const body = await req.json().catch(() => ({}));
  const id = Number((body as { id?: unknown }).id);
  if (!Number.isSafeInteger(id) || id <= 0) return NextResponse.json({ error: "معرّف الرسالة غير صحيح." }, { status: 400 });
  try {
    await ensureVisitorSchema();
    const result = await db.query("DELETE FROM visitor_messages WHERE id=$1 RETURNING id", [id]);
    if (!result.rowCount) return NextResponse.json({ error: "الرسالة غير موجودة." }, { status: 404 });
    return NextResponse.json({ ok: true });
  } catch {
    return NextResponse.json({ error: "تعذر حذف الرسالة." }, { status: 503 });
  }
}
