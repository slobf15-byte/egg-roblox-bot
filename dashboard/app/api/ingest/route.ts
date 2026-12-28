import { NextRequest,NextResponse } from "next/server";
import { db } from "@/lib/db";
export const dynamic = "force-dynamic";
export async function POST(req:NextRequest) {
 const token=process.env.BOT_INGEST_TOKEN;
 if(!token || req.headers.get("authorization")!=="Bearer "+token) return NextResponse.json({error:"unauthorized"},{status:401});
 let b:any; try{b=await req.json()}catch{return NextResponse.json({error:"invalid_json"},{status:400})}
 const rarity=String(b.rarity??"Unknown").trim();
 const sourceId=b.source_event_id?String(b.source_event_id):null;
 const rawPayload=b.raw_payload??b;
 const petImage=b.pet_image??rawPayload?.images?.[0]??b.image_url??null;
 const eggImage=b.egg_image??rawPayload?.images?.[1]??null;
 const c=await db.connect();
 try{
  await c.query("BEGIN");
  const r=await c.query(`INSERT INTO egg_alerts(source_event_id,alert_type,rarity,egg_name,pet_name,location,income,speed,game_url,image_url,pet_image,egg_image,message_text,source_name,spawn_at,alert_sent_at,raw_payload)
   VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17::jsonb)
   ON CONFLICT(source_event_id) DO UPDATE SET
    pet_image=COALESCE(EXCLUDED.pet_image,egg_alerts.pet_image),
    egg_image=COALESCE(EXCLUDED.egg_image,egg_alerts.egg_image),
    image_url=COALESCE(EXCLUDED.image_url,egg_alerts.image_url),
    raw_payload=CASE WHEN EXCLUDED.raw_payload IS NOT NULL THEN EXCLUDED.raw_payload ELSE egg_alerts.raw_payload END
   RETURNING id`,
   [sourceId,b.alert_type??"egg",rarity,b.egg_name??null,b.pet_name??null,b.location??null,b.income??null,b.speed??null,b.game_url??null,b.image_url??petImage,petImage,eggImage,b.message_text??null,b.source_name??"عبدالله الحربي",b.spawn_at??null,b.alert_sent_at??new Date().toISOString(),JSON.stringify(rawPayload)]);
  if(r.rowCount && rarity.toLowerCase().includes("divine")) await c.query("INSERT INTO divine_spawn_history(alert_id,source_event_id,egg_name,pet_name,location,spawn_at,raw_payload) VALUES($1,$2,$3,$4,$5,$6,$7::jsonb) ON CONFLICT DO NOTHING",[r.rows[0].id,sourceId,b.egg_name??null,b.pet_name??null,b.location??null,b.spawn_at??null,JSON.stringify(rawPayload)]);
  await c.query("INSERT INTO bot_heartbeat(id,status,last_seen_at,last_alert_at,updated_at) VALUES(1,'online',now(),CASE WHEN $1 THEN now() ELSE NULL END,now()) ON CONFLICT(id) DO UPDATE SET status='online',last_seen_at=now(),last_alert_at=CASE WHEN $1 THEN now() ELSE bot_heartbeat.last_alert_at END,updated_at=now()",[Boolean(r.rowCount)]);
  await c.query("INSERT INTO bot_logs(level,message,details) VALUES($1,$2,$3::jsonb)",["info","تم استقبال تنبيه من البوت",{alert_type:b.alert_type??"egg",rarity,has_pet_image:Boolean(petImage),has_egg_image:Boolean(eggImage)}]);
  await c.query("COMMIT");
  return NextResponse.json({ok:true,inserted:Boolean(r.rowCount),alert_id:r.rows[0]?.id??null,has_pet_image:Boolean(petImage),has_egg_image:Boolean(eggImage)});
 }catch{await c.query("ROLLBACK");return NextResponse.json({error:"insert_failed"},{status:500})}finally{c.release()}
}