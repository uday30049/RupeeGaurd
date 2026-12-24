
import "./globals.css";
import AppShell from "../components/AppShell";

export const metadata = {
  title: "RupeeGuard",
  description:
    "AI-powered UPI fraud detection, transaction investigation, and dispute resolution.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
