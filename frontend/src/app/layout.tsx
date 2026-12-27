import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "EduGuide — Trợ lý tuyển sinh PTIT (Multi-hop RAG)",
  description:
    "Tra cứu tài liệu tuyển sinh, đào tạo và quy chế học vụ PTIT 2025–2026 bằng tiếng Việt với Multi-hop RAG, Supabase pgvector và GraphRAG.",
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
