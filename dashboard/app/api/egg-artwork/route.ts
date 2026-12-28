import { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const SOURCE = "https://steal-an-egg-roblox.wiki/images/egg/";

export async function GET(request: NextRequest) {
  const name = request.nextUrl.searchParams.get("name")?.trim() ?? "";
  if (!name || name.length > 120 || !/^[\\p{L}\\p{N} ._'()-]+$/u.test(name)) {
    return new Response("Invalid egg name", { status: 400 });
  }
  const upstreamUrl = SOURCE + encodeURIComponent(name) + ".png";
  try {
    const upstream = await fetch(upstreamUrl, {
      headers: {
        "User-Agent": "Mozilla/5.0 (compatible; EggSlobDashboard/1.0)",
        "Referer": "https://steal-an-egg-roblox.wiki/eggs/",
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
      },
      next: { revalidate: 86400 },
    });
    if (!upstream.ok) return new Response("Egg artwork not found", { status: upstream.status });
    const contentType = upstream.headers.get("content-type") || "image/png";
    if (!contentType.startsWith("image/")) return new Response("Invalid image response", { status: 502 });
    return new Response(upstream.body, {
      headers: {
        "Content-Type": contentType,
        "Cache-Control": "public, s-maxage=86400, stale-while-revalidate=604800",
        "X-Content-Type-Options": "nosniff",
      },
    });
  } catch {
    return new Response("Egg artwork source unavailable", { status: 502 });
  }
}
