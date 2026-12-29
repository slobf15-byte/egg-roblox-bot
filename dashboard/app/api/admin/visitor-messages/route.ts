import { NextRequest, NextResponse } from "next/server";
import { db } from "@/lib/db";
import { ensureVisitorSchema } from "@/lib/visitor-messages";
import { writeAdminAudit } from "@/lib/admin-audit";
export const dynamic = "force-dynamic";
export async function GET() {
  try {
    await ensureVisitorSchema();
    const result = await db.query("SELECT id,display_name,message_text,created_at FROM visitor_messages ORDER BY created_at DESC LIMIT 500");
    return NextResponse.json({messages:result.rows});
  } catch {
    return NextResponse.json({error:"تعذر تحميل الرسائل."},{status:503});
  }
}
export async function DELETE(req: NextRequest) {
  const body = await req.json().catch(()=>({}));
  const rawIds = Array.isArray(body?.ids) ? body.ids : [body?.id];
  const ids = [...new Set(rawIds.map((v:unknown)=>Number(v)).filter((v:number)=>Number.isSafeInteger(v)&&v>0))].slice(0,100);
  if (!ids.length) return NextResponse.json({error:"حدد رسالة صالحة للحذف."},{status:400});
  try {
    await ensureVisitorSchema();
    const result = await db.query("DELETE FROM visitor_messages WHERE id=ANY($1::bigint[]) RETURNING id",[ids]);
    const deleted = result.rows.map((row:any)=>Number(row.id));
    if (deleted.length) await writeAdminAudit("delete","visitor_message",deleted,{count:deleted.length});
    return NextResponse.json({ok:true,deleted:deleted.length,ids:deleted});
  } catch {
    return NextResponse.json({error:"تعذر حذف الرسائل."},{status:503});
  }
}
