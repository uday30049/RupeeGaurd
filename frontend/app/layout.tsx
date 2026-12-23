import './globals.css';

export const metadata = {
  title: "RupeeGuard",
  description:
    "AI-powered UPI fraud detection, transaction investigation, and dispute resolution.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        {children}
      </body>
    </html>
  );
}