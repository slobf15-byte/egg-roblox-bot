import { NextResponse } from "next/server";
import { db } from "@/lib/db";
export const dynamic = "force-dynamic";
export async function GET() {
 try {
  const [a,t,h,d]=await Promise.all([
   db.query("SELECT id,alert_type,rarity,egg_name,pet_name,location,income,speed,game_url,image_url,spawn_at,alert_sent_at,created_at,message_text FROM egg_alerts ORDER BY COALESCE(spawn_at,created_at) DESC LIMIT 500"),
   db.query("SELECT COUNT(*)::int AS total,COUNT(*) FILTER (WHERE created_at >= date_trunc('day',now()))::int AS today FROM egg_alerts"),
   db.query("SELECT status,last_seen_at,last_source_poll_at,last_alert_at FROM bot_heartbeat WHERE id=1"),
   db.query("SELECT d.id,d.egg_name,d.pet_name,d.location,d.spawn_at,d.created_at,a.image_url,a.rarity,a.message_text FROM divine_spawn_history d LEFT JOIN egg_alerts a ON a.id=d.alert_id WHERE COALESCE(d.spawn_at,d.created_at) >= NOW() - INTERVAL '30 days' ORDER BY COALESCE(d.spawn_at,d.created_at) DESC LIMIT 500")
  ]);
  return NextResponse.json({alerts:a.rows,divines:d.rows,totals:t.rows[0],heartbeat:h.rows[0]??null});
 } catch { return NextResponse.json({error:"database_unavailable"},{status:503}); }
}