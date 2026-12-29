
import "./globals.css";
import AppShell from "../components/AppShell";
import { AuthProvider } from "../components/AuthProvider";

export const metadata = {
  title: "Recall",
  description:
    "Your personal AI-powered memory and information assistant.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>
        <AuthProvider>
          <AppShell>{children}</AppShell>
        </AuthProvider>
      </body>
    </html>
  );
}
