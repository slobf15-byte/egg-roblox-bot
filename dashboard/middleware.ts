import { NextRequest, NextResponse } from "next/server";
export function middleware(req: NextRequest) {
  const path = req.nextUrl.pathname;
  if (path === "/admin/login" || path === "/api/admin/login") return NextResponse.next();
  const token = req.cookies.get("eggslob_admin")?.value;
  if (!process.env.ADMIN_SESSION_TOKEN || token !== process.env.ADMIN_SESSION_TOKEN) {
    if (path.startsWith("/api/admin")) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
    return NextResponse.redirect(new URL("/admin/login", req.url));
  }
  return NextResponse.next();
}
export const config = { matcher: ["/admin/:path*", "/api/admin/:path*"] };
