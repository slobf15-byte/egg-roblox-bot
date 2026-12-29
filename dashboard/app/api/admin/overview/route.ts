import { NextResponse } from "next/server";
import { db } from "@/lib/db";
import { ensureAdminAudit } from "@/lib/admin-audit";
import { ensureVisitorSchema } from "@/lib/visitor-messages";
export const dynamic = "force-dynamic";
export async function GET() {
  try {
    await Promise.all([ensureAdminAudit(),ensureVisitorSchema()]);
    const [counts,heartbeat,logs,divine,visitors,audit] = await Promise.all([
      db.query("SELECT COUNT(*)::int AS alerts,COUNT(*) FILTER(WHERE created_at>=date_trunc('day',now()))::int AS today FROM egg_alerts WHERE COALESCE(raw_payload->>'source','') <> 'stealegg_live_history' AND LOWER(COALESCE(source_name,'')) <> 'stealegg live stock'"),
      db.query("SELECT * FROM bot_heartbeat WHERE id=1"),
      db.query("SELECT id,level,message,created_at FROM bot_logs ORDER BY created_at DESC LIMIT 50"),
      db.query("SELECT COUNT(*)::int AS total,MAX(COALESCE(spawn_at,observed_at)) AS latest FROM divine_spawn_archive"),
      db.query("SELECT COUNT(*)::int AS total FROM visitor_messages"),
      db.query("SELECT id,action,entity_type,entity_ids,details,created_at FROM admin_audit_logs ORDER BY created_at DESC LIMIT 20")
    ]);
    return NextResponse.json({counts:counts.rows[0],heartbeat:heartbeat.rows[0]??null,logs:logs.rows,divine:divine.rows[0],visitors:visitors.rows[0],audit:audit.rows});
  } catch {
    return NextResponse.json({error:"database_unavailable"},{status:503});
  }
}
