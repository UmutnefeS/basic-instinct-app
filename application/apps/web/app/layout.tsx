import './globals.css';
import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'Basic Instinct',
  description: 'Basic Instinct workspace',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
