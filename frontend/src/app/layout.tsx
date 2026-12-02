import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Studio Kanban",
  description: "Un espace de travail Kanban simple et concentré.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="fr">
      <body>{children}</body>
    </html>
  );
}
