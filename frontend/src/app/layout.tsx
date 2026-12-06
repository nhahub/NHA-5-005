import type { Metadata } from 'next'
import './globals.css'
import { VenueProvider } from '@/components/venue/VenueProvider'

export const metadata: Metadata = {
  title: 'AI Restaurant Call Center | Dashboard',
  description: 'AI-powered restaurant voice call center SaaS platform',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen antialiased">
        <VenueProvider>{children}</VenueProvider>
      </body>
    </html>
  )
}
