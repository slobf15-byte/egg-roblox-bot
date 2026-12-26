import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = { title: "EGGSLOB | مركز تنبيهات البيض", description: "تنبيهات ظهور البيض وسجل الأرشيف المباشر" };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) { return <html lang="ar" dir="rtl"><body>{children}</body></html>; }
