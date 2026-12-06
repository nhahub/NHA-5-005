'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { BarChart3, Headphones, Menu, PackageCheck, PhoneCall, UtensilsCrossed, X } from 'lucide-react';
import { useState } from 'react';
import { useVenue } from '@/components/venue/VenueProvider';

const navigation = [
  { label: 'Overview', href: '/', icon: BarChart3 },
  { label: 'Orders', href: '/orders', icon: PackageCheck },
  { label: 'Calls', href: '/calls', icon: Headphones },
  { label: 'Menu', href: '/menu', icon: UtensilsCrossed },
];

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { activeVenue, isLoading } = useVenue();
  const [isMenuOpen, setIsMenuOpen] = useState(false);

  const currentPage = navigation.find((item) => item.href === pathname)?.label ?? 'Calls';

  const venueName = activeVenue?.name || 'المطعم';
  const currencyCode = activeVenue?.currency || 'EGP';

  return (
    <div className="app-shell">
      <aside className={`app-sidebar ${isMenuOpen ? 'app-sidebar-open' : ''}`}>
        <div className="app-brand">
          <div className="app-brand-mark"><PhoneCall size={18} /></div>
          <span>VoiceDine</span>
          <button className="mobile-close" onClick={() => setIsMenuOpen(false)} aria-label="Close navigation"><X size={18} /></button>
        </div>

        {/* Active Restaurant Badge with Currency & 14% VAT */}
        <div className="venue-picker">
          <div className="flex items-center gap-2.5 px-3 py-2.5 rounded-xl bg-slate-900/60 border border-amber-500/30 text-white shadow-sm">
            <span className="text-xl">🍽️</span>
            <div className="flex-1 min-w-0">
              <div className="text-[10px] uppercase font-semibold text-amber-400 tracking-wider truncate">
                {activeVenue?.cuisine_type || 'المطعم النشط'}
              </div>
              <div className="font-bold text-sm truncate text-white">{isLoading ? 'جاري التحميل…' : venueName}</div>
              <div className="text-[10px] text-slate-400 mt-0.5 flex items-center gap-1.5 font-mono">
                <span>{currencyCode}</span>
                <span>•</span>
                <span>14% VAT</span>
              </div>
            </div>
            <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-400 font-mono border border-emerald-500/30">نشط</span>
          </div>
        </div>

        <nav className="app-navigation" aria-label="Main navigation">
          {navigation.map((item) => {
            const Icon = item.icon;
            return <Link key={item.href} href={item.href} className={pathname === item.href ? 'active' : ''} onClick={() => setIsMenuOpen(false)}><Icon size={17} />{item.label}</Link>;
          })}
        </nav>
      </aside>

      <div className="app-content">
        <header className="app-header">
          <button className="mobile-menu" onClick={() => setIsMenuOpen(true)} aria-label="Open navigation"><Menu size={20} /></button>
          
          <div>
            <p className="eyebrow">{venueName} • إدارة الطلبات</p>
            <h1>{currentPage}</h1>
          </div>

          <div className="flex items-center gap-2.5 flex-wrap justify-end">
            <Link href="/live-calls" className="primary-action">
              <PhoneCall size={16} />
              <span>محاكي المكالمات الحية</span>
            </Link>
          </div>
        </header>

        <main>{children}</main>
      </div>
    </div>
  );
}

