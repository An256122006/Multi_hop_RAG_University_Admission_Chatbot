import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "EduGuide — Trợ lý Tuyển sinh & Đào tạo PTIT",
  description:
    "Tra cứu thông tin tuyển sinh, chương trình đào tạo, học phí và quy chế học vụ PTIT 2025–2026.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="vi">
      <body className="min-h-screen bg-[#faf9f6] text-[#222c3d] antialiased selection:bg-[#f4ad79]/40">
        {children}
      </body>
    </html>
  );
}
