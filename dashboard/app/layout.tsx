import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = { title: "تنبيهات ماب البيض العربي", description: "تنبيهات ماب البيض العربي وسجل ظهور البيض المباشر" };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) { return <html lang="ar" dir="rtl"><body>{children}</body></html>; }
