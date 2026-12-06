import type { Metadata } from "next";
import { Roboto, Roboto_Mono } from "next/font/google";
import { Suspense } from "react";
import { AppShell } from "@/components/app-shell";
import { KbNotFoundNotice, KbSelector } from "@/components/kb-selector";
import { Providers } from "@/components/providers";
import "./globals.css";

const roboto = Roboto({ subsets: ["latin"], weight: ["400", "500", "700"], variable: "--font-roboto" });
const robotoMono = Roboto_Mono({ subsets: ["latin"], variable: "--font-roboto-mono" });

export const metadata: Metadata = {
  title: "RAG Studio",
  description: "Local-first RAG studio",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`dark ${roboto.variable} ${robotoMono.variable}`} style={{ colorScheme: "dark" }}>
      <body>
        <Providers>
          <AppShell
            selector={
              <Suspense>
                <KbSelector />
              </Suspense>
            }
            notice={
              <Suspense>
                <KbNotFoundNotice />
              </Suspense>
            }
          >
            {children}
          </AppShell>
        </Providers>
      </body>
    </html>
  );
}
