import { NextResponse } from "next/server";
import { db } from "@/lib/db";
export const dynamic = "force-dynamic";
export async function GET() { try { const [a,t,h]=await Promise.all([db.query("SELECT id,alert_type,rarity,egg_name,pet_name,location,income,speed,game_url,image_url,spawn_at,alert_sent_at,created_at FROM egg_alerts ORDER BY COALESCE(spawn_at,created_at) DESC LIMIT 100"),db.query("SELECT COUNT(*)::int AS total,COUNT(*) FILTER (WHERE created_at >= date_trunc('day',now()))::int AS today FROM egg_alerts"),db.query("SELECT status,last_seen_at,last_source_poll_at,last_alert_at FROM bot_heartbeat WHERE id=1")]); return NextResponse.json({alerts:a.rows,totals:t.rows[0],heartbeat:h.rows[0]??null}); } catch { return NextResponse.json({error:"database_unavailable"},{status:503}); } }
