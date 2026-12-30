import { NextResponse } from "next/server";
import { db } from "@/lib/db";
export const dynamic = "force-dynamic";
export async function GET() {
 try {
  const [a,t,h,d,dc]=await Promise.all([
   db.query(`SELECT id,alert_type,rarity,egg_name,pet_name,location,income,speed,\n    COALESCE(raw_payload->>'egg_size', raw_payload->>'size', raw_payload->'raw'->>'egg_size', raw_payload->'raw'->>'size') AS egg_size,\n    game_url,image_url,
    COALESCE(raw_payload->>'pet_image', raw_payload->'images'->>0,
     (SELECT pet_image FROM divine_spawn_archive WHERE divine_name=egg_alerts.pet_name ORDER BY observed_at DESC LIMIT 1), image_url) AS pet_image,
    COALESCE(raw_payload->>'egg_image', raw_payload->'images'->>1,
     (SELECT egg_image FROM divine_spawn_archive WHERE divine_name=egg_alerts.pet_name ORDER BY observed_at DESC LIMIT 1)) AS egg_image,
    spawn_at,alert_sent_at,created_at,message_text,(raw_payload - 'images' - 'pet_image' - 'egg_image') AS raw_payload FROM egg_alerts WHERE COALESCE(raw_payload->>'source','') <> 'stealegg_live_history' AND LOWER(COALESCE(source_name,'')) <> 'stealegg live stock' ORDER BY COALESCE(spawn_at,created_at) DESC LIMIT 100`),
   db.query("SELECT COUNT(*)::int AS total,COUNT(*) FILTER (WHERE created_at >= date_trunc('day',now()))::int AS today FROM egg_alerts WHERE COALESCE(raw_payload->>'source','') <> 'stealegg_live_history' AND LOWER(COALESCE(source_name,'')) <> 'stealegg live stock'"),
   db.query("SELECT status,last_seen_at,last_source_poll_at,last_alert_at FROM bot_heartbeat WHERE id=1"),
   db.query("SELECT id, divine_name AS pet_name, location, spawn_at, observed_at, rarity, source_name, COALESCE(pet_image, egg_image) AS image_url FROM divine_spawn_archive WHERE COALESCE(spawn_at, observed_at) >= NOW() - INTERVAL '30 days' ORDER BY COALESCE(spawn_at, observed_at) DESC LIMIT 100"),
   db.query("SELECT COUNT(*)::int AS count FROM divine_spawn_archive WHERE COALESCE(spawn_at, observed_at) >= NOW() - INTERVAL '30 days'")
  ]);
  return NextResponse.json({alerts:a.rows,divines:d.rows,totals:{...t.rows[0],divines:dc.rows[0]?.count??0},heartbeat:h.rows[0]??null});
 } catch { return NextResponse.json({error:"database_unavailable"},{status:503}); }
}