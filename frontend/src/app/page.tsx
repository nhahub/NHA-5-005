'use client';

import Link from 'next/link';
import { AlertTriangle, ArrowRight, CheckCircle2, ClipboardList, PhoneCall, ReceiptText } from 'lucide-react';
import { useEffect, useState } from 'react';
import AppShell from '@/components/layout/AppShell';
import { useVenue } from '@/components/venue/VenueProvider';
import { ApiClient, EscalationRecord } from '@/lib/api';
import { formatEGP } from '@/lib/currency';

interface DashboardMetrics { total_calls: number; ai_resolution_rate: number; total_orders: number; total_revenue: number; }
interface RecentOrder { id: string; order_number: string; customer_name?: string | null; total: number; status: string; created_at: string; }

const emptyMetrics: DashboardMetrics = { total_calls: 0, ai_resolution_rate: 0, total_orders: 0, total_revenue: 0 };
const metricCards = [
  { key: 'total_calls', label: 'Calls', icon: PhoneCall, format: (value: number) => value.toLocaleString() },
  { key: 'ai_resolution_rate', label: 'Resolved', icon: CheckCircle2, format: (value: number) => `${value.toFixed(0)}%` },
  { key: 'total_orders', label: 'Orders', icon: ClipboardList, format: (value: number) => value.toLocaleString() },
  { key: 'total_revenue', label: 'Call revenue', icon: ReceiptText, format: (value: number) => formatEGP(value) },
] as const;

export default function DashboardPage() {
  const { activeVenue, isLoading: isVenueLoading } = useVenue();
  const [metrics, setMetrics] = useState<DashboardMetrics>(emptyMetrics);
  const [orders, setOrders] = useState<RecentOrder[]>([]);
  const [escalations, setEscalations] = useState<EscalationRecord[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    if (!activeVenue) { setIsLoading(isVenueLoading); return; }
    let cancelled = false;
    setIsLoading(true);
    setError(null);
    Promise.all([
      ApiClient.getDashboardMetrics(activeVenue.id),
      ApiClient.getOrders({ restaurant_id: activeVenue.id, page: 1, per_page: 5 }),
      ApiClient.getEscalations({ restaurant_id: activeVenue.id, page: 1, per_page: 3 }),
    ]).then(([nextMetrics, orderResult, escalationResult]) => {
      if (cancelled) return;
      setMetrics(nextMetrics);
      setOrders(orderResult.orders as RecentOrder[]);
      setEscalations(escalationResult.escalations);
    }).catch((cause) => !cancelled && setError(cause instanceof Error ? cause.message : 'Unable to load the overview.'))
      .finally(() => !cancelled && setIsLoading(false));
    return () => { cancelled = true; };
  }, [activeVenue, isVenueLoading]);

  return <AppShell><div className="space-y-6 max-w-6xl mx-auto">
    <section className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
      <div><h2 className="text-2xl font-bold tracking-tight">Today at a glance</h2><p className="text-sm text-slate-500">Calls, orders, and exceptions for {activeVenue?.name ?? 'your restaurant'}.</p></div>
      <Link href="/orders" className="btn-ghost inline-flex items-center gap-1">View orders <ArrowRight size={15} /></Link>
    </section>
    {error && <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">{error}</div>}
    <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {metricCards.map(({ key, label, icon: Icon, format }) => <div className="glass-card p-5" key={key}><div className="flex items-center justify-between text-slate-500"><span className="text-sm font-medium">{label}</span><Icon size={17} /></div><p className="mt-4 text-2xl font-bold">{isLoading ? '—' : format(metrics[key])}</p></div>)}
    </section>
    {escalations.length > 0 && <section className="rounded-xl border border-amber-200 bg-amber-50 p-5"><div className="flex gap-3"><AlertTriangle className="mt-0.5 text-amber-700" size={19}/><div className="flex-1"><h3 className="font-semibold text-amber-950">{escalations.length} call{escalations.length === 1 ? '' : 's'} need attention</h3><p className="mt-1 text-sm text-amber-800">{escalations[0].reason.replaceAll('_', ' ').toLowerCase()} needs a staff response.</p></div><Link className="text-sm font-semibold text-amber-900" href="/calls?view=attention">Review</Link></div></section>}
    <section className="glass-card overflow-hidden"><div className="flex items-center justify-between border-b border-slate-200 p-5"><div><h3 className="font-semibold">Recent orders</h3><p className="mt-1 text-sm text-slate-500">Latest voice-captured orders.</p></div><Link href="/orders" className="text-sm font-semibold text-blue-700">All orders</Link></div>
      {isLoading ? <p className="p-8 text-center text-sm text-slate-500">Loading orders…</p> : orders.length === 0 ? <p className="p-8 text-center text-sm text-slate-500">No orders have been received yet.</p> : <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-5 py-3">Order</th><th className="px-5 py-3">Customer</th><th className="px-5 py-3">Status</th><th className="px-5 py-3 text-right">Total</th></tr></thead><tbody className="divide-y divide-slate-100">{orders.map((order) => <tr key={order.id}><td className="px-5 py-4 font-semibold">#{order.order_number}</td><td className="px-5 py-4 text-slate-600">{order.customer_name || 'Phone customer'}</td><td className="px-5 py-4"><span className="status-pill status-confirmed">{order.status.replaceAll('_', ' ')}</span></td><td className="px-5 py-4 text-right font-medium">{formatEGP(order.total)}</td></tr>)}</tbody></table></div>}
    </section>
  </div></AppShell>;
}
