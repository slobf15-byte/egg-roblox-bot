import { NextResponse } from "next/server";

export const revalidate = 300;
const UNIVERSE_ID = "10563114921";

type RobloxEvent = {
 id?: string;
 title?: string;
 description?: string;
 eventTime?: { startUtc?: string; endUtc?: string };
 startTime?: string;
 endTime?: string;
 thumbnailImageId?: string | number;
 imageId?: string | number;
 imageUrl?: string;
 thumbnailUrl?: string;
 thumbnails?: Array<{ imageUrl?: string; imageId?: string | number; id?: string | number }>;
};

export async function GET() {
 try {
  const response = await fetch(`https://apis.roblox.com/virtual-events/v1/universes/${UNIVERSE_ID}/virtual-events?limit=100`, {
   headers: { Accept: "application/json" },
   next: { revalidate: 300 },
  });
  if (!response.ok) throw new Error(`Roblox events API returned ${response.status}`);
  const payload = await response.json();
  const records: RobloxEvent[] = Array.isArray(payload.data) ? payload.data : Array.isArray(payload.events) ? payload.events : [];
  const ids = records.map((event) => event.thumbnailImageId ?? event.imageId ?? event.thumbnails?.[0]?.imageId ?? event.thumbnails?.[0]?.id).filter(Boolean);
  let thumbnailMap: Record<string,string> = {};
  if (ids.length) {
   const thumbs = await fetch(`https://thumbnails.roblox.com/v1/assets?assetIds=${[...new Set(ids)].join(",")}&size=768x432&format=Png&isCircular=false`, { next: { revalidate: 3600 } });
   if (thumbs.ok) {
    const thumbPayload = await thumbs.json();
    for (const item of thumbPayload.data ?? []) if (item.targetId && item.imageUrl) thumbnailMap[String(item.targetId)] = item.imageUrl;
   }
  }
  const events = records.map((event) => {
   const start = event.eventTime?.startUtc ?? event.startTime;
   const end = event.eventTime?.endUtc ?? event.endTime;
   const imageId = event.thumbnailImageId ?? event.imageId ?? event.thumbnails?.[0]?.imageId ?? event.thumbnails?.[0]?.id;
   return {
    id: String(event.id ?? event.title ?? ""),
    title: event.title ?? "Steal An Egg Event",
    description: event.description ?? "",
    start,
    end,
    image: event.imageUrl ?? event.thumbnailUrl ?? event.thumbnails?.[0]?.imageUrl ?? (imageId ? thumbnailMap[String(imageId)] : "") ?? "",
   };
  }).filter((event) => event.id && event.start && event.end && !Number.isNaN(Date.parse(event.start)) && !Number.isNaN(Date.parse(event.end)));
  events.sort((a,b) => Date.parse(b.start!) - Date.parse(a.start!));
  return NextResponse.json({ events, source: "Roblox Virtual Events API", updatedAt: new Date().toISOString() }, { headers: { "Cache-Control": "public, s-maxage=300, stale-while-revalidate=600" } });
 } catch (error) {
  return NextResponse.json({ events: [], error: error instanceof Error ? error.message : "Unable to load Roblox events" }, { status: 502 });
 }
}
