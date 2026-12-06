'use client';

import React, { useState, useEffect, useRef, useMemo } from 'react';
import AppShell from '@/components/layout/AppShell';
import {
  ShoppingBag,
  Clock,
  CheckCircle2,
  AlertCircle,
  Search,
  Printer,
  Sparkles,
  Flame,
  Utensils,
  Coffee,
  Check,
  RefreshCw,
  X,
  Phone,
  Layers,
} from 'lucide-react';
import { ApiClient } from '@/lib/api';
import { useVenue } from '@/components/venue/VenueProvider';
import { formatEGP } from '@/lib/currency';

interface OrderItem {
  id?: string;
  name: string;
  size?: string;
  quantity?: number;
  qty?: number;
  modifiers?: string[];
  special_instructions?: string;
  unit_price?: number;
  price?: number;
  category?: string;
  station?: string;
}

function mergeOrderItemModifiersAndNotes(rawModifiers: any, rawInstructions?: string | null): string[] {
  const merged: string[] = [];
  const seen = new Set<string>();
  const normKey = (val: string) =>
    val
      .trim()
      .replace(/[أإآ]/g, 'ا')
      .replace(/ة/g, 'ه')
      .replace(/ى/g, 'ي')
      .replace(/\s+/g, ' ')
      .toLowerCase();

  if (Array.isArray(rawModifiers)) {
    for (const m of rawModifiers) {
      const label = (typeof m === 'string' ? m : m?.name ? String(m.name) : '').trim();
      if (!label) continue;
      const key = normKey(label);
      if (!seen.has(key)) {
        seen.add(key);
        merged.push(label);
      }
    }
  }

  if (rawInstructions && String(rawInstructions).trim()) {
    for (const part of String(rawInstructions).split(/[،,;؛]+/)) {
      const cleanPart = part.trim();
      if (!cleanPart) continue;
      const key = normKey(cleanPart);
      if (!seen.has(key)) {
        seen.add(key);
        merged.push(cleanPart);
      }
    }
  }

  return merged;
}

interface OrderRecord {
  id: string;
  order_number: string;
  customer_name: string;
  customer_phone: string;
  delivery_address?: string;
  items: OrderItem[];
  subtotal: number;
  tax_amount?: number;
  tax?: number;
  total: number;
  status:
    | 'DRAFT'
    | 'PENDING'
    | 'PENDING_CONFIRMATION'
    | 'CONFIRMED'
    | 'SENT_TO_POS'
    | 'ACCEPTED'
    | 'PREPARING'
    | 'READY'
    | 'COMPLETED'
    | 'CANCELLED'
    | 'MANUAL_REVIEW';
  created_at: string;
  order_type: 'pickup' | 'delivery' | 'escalation' | string;
  payment_method: string;
  createdAtMs?: number;
  is_escalated?: boolean;
  escalation_reason?: string;
  special_instructions?: string;
}

type StationFilter = 'all' | 'grill' | 'fryer' | 'sushi' | 'bar';

interface KdsNotification {
  message: string;
  type: 'success' | 'error' | 'info';
}

function useDebounce<T>(value: T, delay = 250): T {
  const [debouncedValue, setDebouncedValue] = useState<T>(value);
  useEffect(() => {
    const handler = setTimeout(() => setDebouncedValue(value), delay);
    return () => clearTimeout(handler);
  }, [value, delay]);
  return debouncedValue;
}

function KdsTicketSkeleton() {
  return (
    <div className="rounded-2xl bg-[#111322] border border-white/10 shadow-xl overflow-hidden animate-pulse">
      {/* Header */}
      <div className="px-4 py-3 bg-white/[0.03] border-b border-white/10 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="h-4 w-14 bg-white/20 rounded" />
          <div className="h-4 w-12 bg-white/10 rounded-full" />
        </div>
        <div className="h-4 w-16 bg-white/10 rounded-full" />
      </div>

      {/* Customer Info */}
      <div className="px-4 pt-3 pb-2 flex items-center justify-between">
        <div className="space-y-1">
          <div className="h-3.5 w-24 bg-white/15 rounded" />
          <div className="h-2.5 w-28 bg-white/10 rounded" />
        </div>
        <div className="space-y-1 text-right">
          <div className="h-2.5 w-16 bg-white/10 rounded ml-auto" />
          <div className="h-4 w-14 bg-emerald-500/20 rounded ml-auto" />
        </div>
      </div>

      {/* Items list */}
      <div className="px-4 py-3 space-y-2 border-t border-b border-white/5 bg-black/20">
        <div className="flex justify-between items-center">
          <div className="h-3 w-32 bg-white/10 rounded" />
          <div className="h-3 w-10 bg-white/10 rounded" />
        </div>
        <div className="flex justify-between items-center">
          <div className="h-3 w-24 bg-white/10 rounded" />
          <div className="h-3 w-10 bg-white/10 rounded" />
        </div>
      </div>

      {/* Action buttons */}
      <div className="p-3 bg-white/[0.02] flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <div className="h-8 w-8 rounded-xl bg-white/10" />
          <div className="h-8 w-16 rounded-xl bg-emerald-500/10" />
        </div>
        <div className="h-8 flex-1 rounded-xl bg-indigo-600/30" />
      </div>
    </div>
  );
}

export default function KitchenDisplaySystemPage() {
  const { activeVenue } = useVenue();
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeStation, setActiveStation] = useState<StationFilter>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const debouncedSearch = useDebounce(searchQuery, 250);
  const [notification, setNotification] = useState<KdsNotification | null>(null);
  const notificationTimerRef = useRef<NodeJS.Timeout | null>(null);

  const showNotification = (message: string, type: 'success' | 'error' | 'info' = 'info') => {
    if (notificationTimerRef.current) clearTimeout(notificationTimerRef.current);
    setNotification({ message, type });
    notificationTimerRef.current = setTimeout(() => setNotification(null), 5000);
  };
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [isWsConnected, setIsWsConnected] = useState(false);
  const [selectedTicketForPrint, setSelectedTicketForPrint] = useState<OrderRecord | null>(null);
  const [currentTime, setCurrentTime] = useState<number>(Date.now());
  const socketRef = useRef<WebSocket | null>(null);

  // Clock tick every 10s for urgency timer re-render
  useEffect(() => {
    const timer = setInterval(() => setCurrentTime(Date.now()), 10000);
    return () => clearInterval(timer);
  }, []);

  const mapOrderPayload = (o: any): OrderRecord => ({
    id: o.id,
    order_number: o.order_number,
    customer_name: o.customer_name || 'Phone Caller',
    customer_phone: o.customer_phone || '',
    delivery_address: o.delivery_address || '',
    items: (o.items || []).map((it: any) => ({
      id: it.id,
      name: it.name,
      size: it.size || undefined,
      qty: it.quantity || it.qty || 1,
      modifiers: mergeOrderItemModifiersAndNotes(it.modifiers, it.special_instructions),
      special_instructions: it.special_instructions || undefined,
      price: it.price || it.item_total || 0,
      category: it.name,
      station: it.station,
    })),
    subtotal: o.subtotal || 0,
    tax: o.tax_amount || o.tax || 0,
    total: o.total || 0,
    status: o.status || 'PENDING',
    created_at: o.created_at || new Date().toISOString(),
    order_type: o.order_type || 'pickup',
    payment_method: o.payment_method || 'PAY_AT_PICKUP',
    createdAtMs: o.created_at ? new Date(o.created_at).getTime() : Date.now(),
    is_escalated: Boolean(o.is_escalated || o.status === 'MANUAL_REVIEW' || o.escalation_reason),
    escalation_reason: o.escalation_reason || (o.status === 'MANUAL_REVIEW' ? 'Requires Staff Assistance' : undefined),
    special_instructions: o.special_instructions,
  });

  // Ticket Deduplication Map (Feature 12): Deduplicates by ID and order_number without creating duplicate cards
  const mergeTickets = (current: OrderRecord[], incoming: OrderRecord[]): OrderRecord[] => {
    const map = new Map<string, OrderRecord>();
    for (const ord of current) {
      if (ord.id) map.set(ord.id, ord);
      if (ord.order_number) map.set(ord.order_number, ord);
    }
    for (const inc of incoming) {
      const existing = (inc.id && map.get(inc.id)) || (inc.order_number && map.get(inc.order_number));
      const merged = existing ? { ...existing, ...inc } : inc;
      if (inc.id) map.set(inc.id, merged);
      if (inc.order_number) map.set(inc.order_number, merged);
    }
    const unique: OrderRecord[] = [];
    const seen = new Set<string>();
    for (const ord of Array.from(map.values())) {
      const key = ord.id || ord.order_number;
      if (!seen.has(key)) {
        seen.add(key);
        if (ord.order_number) seen.add(ord.order_number);
        unique.push(ord);
      }
    }
    unique.sort((a, b) => (b.createdAtMs || 0) - (a.createdAtMs || 0));
    return unique;
  };

  // Fetch orders for active venue (merges recent orders list + full open KDS snapshot)
  const loadOrders = async (silent = false) => {
    if (!activeVenue?.id) {
      setOrders([]);
      setIsLoading(false);
      return;
    }
    if (!silent) setIsLoading(true);
    setError(null);
    try {
      const [ordersSettled, snapshotSettled] = await Promise.allSettled([
        ApiClient.getOrders({
          restaurant_id: activeVenue.id,
          per_page: 50,
        }),
        ApiClient.request<{ orders?: any[] }>(
          `/api/v1/orders/kds/snapshot?restaurant_id=${encodeURIComponent(activeVenue.id)}`
        ),
      ]);

      if (ordersSettled.status === 'rejected' && snapshotSettled.status === 'rejected') {
        throw ordersSettled.reason;
      }

      const combinedIncoming: OrderRecord[] = [];
      if (ordersSettled.status === 'fulfilled' && Array.isArray(ordersSettled.value?.orders)) {
        combinedIncoming.push(
          ...ordersSettled.value.orders
            .filter((o: any) => o && o.status !== 'DRAFT')
            .map(mapOrderPayload)
        );
      }
      if (snapshotSettled.status === 'fulfilled' && Array.isArray(snapshotSettled.value?.orders)) {
        combinedIncoming.push(
          ...snapshotSettled.value.orders
            .filter((o: any) => o && o.status !== 'DRAFT')
            .map(mapOrderPayload)
        );
      }

      if (combinedIncoming.length > 0) {
        setOrders((prev) => mergeTickets(prev, combinedIncoming));
      }
    } catch (e) {
      console.warn('Failed to fetch live orders:', e);
      setError('Unable to load orders for this restaurant.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    setOrders([]);
    loadOrders();
  }, [activeVenue?.id]);

  // Real-Time KDS WebSocket Subscription with Snapshot Recovery & Deduplication (Features 11 & 12)
  useEffect(() => {
    if (!activeVenue?.id) return;

    let socket: WebSocket | null = null;
    let reconnectTimeout: any = null;
    let isSubscribed = true;

    const connectWs = async () => {
      try {
        // Ensure valid demo session token before opening WebSocket to prevent WS 1008 rejection
        const token = await ApiClient.ensureDemoToken(activeVenue.id);
        if (!isSubscribed) return;

        socket = ApiClient.createKdsSocket(activeVenue.id, token);
        socketRef.current = socket;

        socket.onopen = () => {
          if (!isSubscribed) return;
          setIsWsConnected(true);
        };

        socket.onmessage = (event) => {
          if (!isSubscribed) return;
          try {
            const payload = JSON.parse(event.data);
            const msgType = (payload.type || payload.event || '').toLowerCase();
            const data = payload.data || payload;

            // 1. Snapshot Message: Bulk open ticket restoration without duplicates (Feature 11 & 12)
            if (msgType === 'snapshot' || (payload.orders && Array.isArray(payload.orders))) {
              const rawOrders: any[] = payload.orders || data.orders || [];
              const mapped = rawOrders
                .filter((o: any) => o && o.status !== 'DRAFT')
                .map(mapOrderPayload);
              setOrders((prev) => mergeTickets(prev, mapped));
              setIsLoading(false);
              return;
            }

            // 2. New Order Created / Confirmed / Accepted
            if (['order_created', 'order_confirmed', 'order_accepted', 'new_order'].includes(msgType)) {
              const newTicket = mapOrderPayload(data);
              if (newTicket.status === 'DRAFT') return;
              playKitchenChime();
              setOrders((prev) => mergeTickets(prev, [newTicket]));
              return;
            }

            // 3. Status Updated
            if (['status_updated', 'order_status_updated'].includes(msgType)) {
              const { order_id, order_number, status } = data;
              setOrders((prev) =>
                prev.map((ord) =>
                  ord.id === order_id || ord.order_number === order_number
                    ? { ...ord, status: status as any, is_escalated: status === 'MANUAL_REVIEW' ? true : ord.is_escalated }
                    : ord
                )
              );
              return;
            }

            // 4. Order Cancelled
            if (['order_cancelled', 'order_canceled'].includes(msgType)) {
              const { order_id, order_number, status } = data;
              setOrders((prev) =>
                prev.map((ord) =>
                  ord.id === order_id || ord.order_number === order_number
                    ? { ...ord, status: (status || 'CANCELLED') as any }
                    : ord
                )
              );
              return;
            }

            // 5. Staff Escalation
            if (['staff_escalation', 'escalation_created'].includes(msgType)) {
              playKitchenChime();
              const escTicket: OrderRecord = {
                id: data.id || `esc-${Date.now()}`,
                order_number: data.order_number || `ESC-${String(Date.now()).slice(-4)}`,
                customer_name: data.customer_name || data.caller_name || 'Staff Assistance Call',
                customer_phone: data.customer_phone || data.caller_phone || 'In-Store / Phone',
                items: [{
                  name: `Assistance: ${data.reason || 'Customer requested staff'}`,
                  qty: 1,
                  price: 0,
                  modifiers: data.description ? [data.description] : [],
                  station: 'all',
                }],
                subtotal: 0,
                tax: 0,
                total: 0,
                status: 'MANUAL_REVIEW',
                created_at: data.created_at || new Date().toISOString(),
                order_type: 'escalation',
                payment_method: 'PAY_AT_PICKUP',
                createdAtMs: Date.now(),
                is_escalated: true,
                escalation_reason: data.reason || data.description || 'Customer requested human staff',
              };
              setOrders((prev) => mergeTickets(prev, [escTicket]));
              showNotification(`🚨 Simulated Staff Escalation: ${escTicket.escalation_reason}`, 'error');
              return;
            }

            // 6. Item 86'd
            if (['item_86d', 'menu_item_availability_changed'].includes(msgType)) {
              const { item_id, name, is_available } = data || {};
              const itemName = name || `Item #${(item_id || '').slice(0, 8)}`;
              const alertMsg = is_available
                ? `Item restored: ${itemName} is now back in stock.`
                : `⚠️ Item 86'd: ${itemName} is OUT OF STOCK.`;
              showNotification(alertMsg, is_available ? 'success' : 'error');
              return;
            }
          } catch (err) {
            console.debug('KDS WS message parse error:', err);
          }
        };

        socket.onclose = () => {
          if (!isSubscribed) return;
          setIsWsConnected(false);
          reconnectTimeout = setTimeout(connectWs, 3000);
        };

        socket.onerror = () => {
          if (socket) socket.close();
        };
      } catch (e) {
        setIsWsConnected(false);
        reconnectTimeout = setTimeout(connectWs, 3000);
      }
    };

    connectWs();

    return () => {
      isSubscribed = false;
      if (reconnectTimeout) clearTimeout(reconnectTimeout);
      if (socket) {
        socket.onclose = null;
        socket.close();
      }
      socketRef.current = null;
      setIsWsConnected(false);
    };
  }, [activeVenue?.id]);

  // Fallback background polling (30s) only if WebSocket disconnects
  useEffect(() => {
    if (!autoRefresh || isWsConnected) return;
    const interval = setInterval(() => {
      loadOrders(true);
    }, 30000);
    return () => clearInterval(interval);
  }, [autoRefresh, activeVenue, isWsConnected]);

  // Station routing checker (Bilingual English + Egyptian Arabic)
  const itemMatchesStation = (item: OrderItem, station: StationFilter): boolean => {
    if (station === 'all') return true;
    if (item.station && item.station.toLowerCase() === station) return true;
    const n = item.name.toLowerCase();
    if (station === 'grill') {
      return [
        'burger', 'steak', 'ribeye', 'grilled', 'bbq', 'beef', 'patty',
        'برجر', 'كفتة', 'كفته', 'مشوي', 'بيف',
        'شاورما', 'صاروخ', 'شيش', 'فرخة', 'فرخه', 'لحم', 'فراخ', 'فتة', 'فته',
      ].some((k) => n.includes(k));
    }
    if (station === 'fryer') {
      return [
        'fries', 'fry', 'crispy', 'karaage', 'tempura', 'wing', 'nugget', 'rings',
        'بطاطس', 'فرايز', 'كريسبي', 'حلقات', 'موتزاريلا', 'مقلي',
      ].some((k) => n.includes(k));
    }
    if (station === 'sushi') {
      return [
        'roll', 'sushi', 'sashimi', 'salad', 'raw', 'tuna', 'salmon', 'maki',
        'سلطة', 'سلطه', 'صوص', 'كول سلو', 'براوني', 'كيك', 'آيس كريم',
        'كنافة', 'كنافه', 'بسبوسة', 'بسبوسه', 'بقلاوة', 'بقلاوه', 'ثومية', 'ثوميه', 'حمص',
      ].some((k) => n.includes(k));
    }
    if (station === 'bar') {
      return [
        'coke', 'sprite', 'tea', 'latte', 'drink', 'beverage', 'beer', 'soda', 'water', 'matcha',
        'بيبسي', 'عصير', 'سفن', 'ميرندا', 'مياه', 'ميلك شيك', 'شيك', 'مشروب', 'كولا',
      ].some((k) => n.includes(k));
    }
    return true;
  };


  // Bump Actions
  const handleUpdateStatus = async (orderId: string, newStatus: string) => {
    const targetOrder = orders.find((o) => o.id === orderId);
    if (!targetOrder) return;

    const previousStatus = targetOrder.status;

    // 1. Optimistic update
    setOrders((prev) =>
      prev.map((o) => (o.id === orderId ? { ...o, status: newStatus as any } : o))
    );

    // Play auditory chime for responsive feel
    playKitchenChime();

    // 2. Dispatch server call
    try {
      await ApiClient.updateOrderStatus(orderId, newStatus);
      showNotification(`Ticket #${targetOrder.order_number} moved to ${newStatus}`, 'success');
    } catch (err) {
      console.error('Failed to update status on server:', err);
      // 3. Rollback immediately
      setOrders((prev) =>
        prev.map((o) => (o.id === orderId ? { ...o, status: previousStatus } : o))
      );
      // 4. Alert kitchen staff
      showNotification(
        `⚠️ Server Error: Could not bump #${targetOrder.order_number} to ${newStatus}. Reverted to ${previousStatus}.`,
        'error'
      );
    }
  };

  // Kitchen Chime Generator (Web Audio API)
  const playKitchenChime = () => {
    try {
      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(880, ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(440, ctx.currentTime + 0.25);
      gain.gain.setValueAtTime(0.12, ctx.currentTime);
      gain.gain.linearRampToValueAtTime(0.01, ctx.currentTime + 0.25);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.26);
    } catch (e) {}
  };

  // Urgency Timer Calculator (KDS Skill Standard)
  const getTicketUrgency = (createdAtMs?: number) => {
    if (!createdAtMs) return { label: '< 2m', color: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30' };
    const elapsedMinutes = Math.floor((currentTime - createdAtMs) / 60000);
    if (elapsedMinutes < 10) {
      return {
        label: `${elapsedMinutes}m ago`,
        color: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
        pulse: false,
      };
    } else if (elapsedMinutes < 15) {
      return {
        label: `⚠️ ${elapsedMinutes}m (Urgent)`,
        color: 'bg-amber-500/20 text-amber-400 border-amber-500/30',
        pulse: false,
      };
    } else {
      return {
        label: `🚨 ${elapsedMinutes}m (Overdue)`,
        color: 'bg-rose-500/20 text-rose-400 border-rose-500/40 animate-pulse',
        pulse: true,
      };
    }
  };

  // Filter orders by station, search, and exclude completed/cancelled from active screen
  const filteredOrders = useMemo(() => {
    const q = debouncedSearch.trim().toLowerCase();
    return orders.filter((o) => {
      const matchesSearch =
        !q ||
        o.order_number.toLowerCase().includes(q) ||
        o.customer_name.toLowerCase().includes(q) ||
        o.items.some((i) => i.name.toLowerCase().includes(q));

      const hasStationItems =
        activeStation === 'all' || o.items.some((it) => itemMatchesStation(it, activeStation));

      return matchesSearch && hasStationItems;
    });
  }, [orders, debouncedSearch, activeStation]);

  const preparingOrders = useMemo(
    () =>
      filteredOrders.filter((o) =>
        [
          'PENDING',
          'PENDING_CONFIRMATION',
          'CONFIRMED',
          'SENT_TO_POS',
          'ACCEPTED',
          'PREPARING',
          'MANUAL_REVIEW',
        ].includes(o.status)
      ),
    [filteredOrders]
  );

  const readyOrders = useMemo(
    () => filteredOrders.filter((o) => o.status === 'READY'),
    [filteredOrders]
  );

  const completedOrders = useMemo(
    () => filteredOrders.filter((o) => ['COMPLETED', 'CANCELLED'].includes(o.status)),
    [filteredOrders]
  );

  return (
    <AppShell>
      <div className="flex flex-col h-full overflow-hidden bg-[#0a0b10] text-slate-100">
        {error && <div className="m-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}
        {/* KDS Header & Station Routing Bar */}
        <header className="px-6 py-4 border-b border-white/10 bg-[#0d0f18]/80 backdrop-blur-xl flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <div className="h-8 w-8 rounded-xl bg-gradient-to-tr from-amber-500 to-orange-500 flex items-center justify-center shadow-lg shadow-orange-500/20">
                <Flame className="h-4 w-4 text-white" />
              </div>
              <h1 className="text-xl font-bold tracking-tight text-white flex flex-wrap items-center gap-2">
                Kitchen Display System (KDS)
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 font-semibold">
                  {activeVenue?.name || 'All Venues'}
                </span>
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/40 font-bold uppercase tracking-wider flex items-center gap-1.5">
                  <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />
                  [SIMULATED KDS]
                </span>
              </h1>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Live bump screen for line cooks and expeditors • Real-time station routing & prep timers
            </p>
          </div>

          {/* Station Tabs */}
          <div className="flex items-center gap-1.5 p-1 rounded-xl bg-white/[0.04] border border-white/10">
            <button
              onClick={() => setActiveStation('all')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition ${
                activeStation === 'all'
                  ? 'bg-indigo-600 text-white shadow-md'
                  : 'text-slate-400 hover:text-white hover:bg-white/[0.06]'
              }`}
            >
              <Layers className="h-3.5 w-3.5" />
              Expo (All)
            </button>
            <button
              onClick={() => setActiveStation('grill')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition ${
                activeStation === 'grill'
                  ? 'bg-orange-600 text-white shadow-md'
                  : 'text-slate-400 hover:text-white hover:bg-white/[0.06]'
              }`}
            >
              <Flame className="h-3.5 w-3.5" />
              Grill
            </button>
            <button
              onClick={() => setActiveStation('fryer')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition ${
                activeStation === 'fryer'
                  ? 'bg-amber-600 text-white shadow-md'
                  : 'text-slate-400 hover:text-white hover:bg-white/[0.06]'
              }`}
            >
              <Utensils className="h-3.5 w-3.5" />
              Fryer
            </button>
            <button
              onClick={() => setActiveStation('sushi')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition ${
                activeStation === 'sushi'
                  ? 'bg-cyan-600 text-white shadow-md'
                  : 'text-slate-400 hover:text-white hover:bg-white/[0.06]'
              }`}
            >
              <Sparkles className="h-3.5 w-3.5" />
              Sushi/Cold
            </button>
            <button
              onClick={() => setActiveStation('bar')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition ${
                activeStation === 'bar'
                  ? 'bg-violet-600 text-white shadow-md'
                  : 'text-slate-400 hover:text-white hover:bg-white/[0.06]'
              }`}
            >
              <Coffee className="h-3.5 w-3.5" />
              Bar
            </button>
          </div>

          {/* Controls: Search, Refresh, Timer */}
          <div className="flex items-center gap-3">
            <div className="relative">
              <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Search ticket # or item..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="pl-8 pr-3 py-1.5 text-xs rounded-xl bg-white/[0.05] border border-white/10 text-white placeholder-slate-500 focus:outline-none focus:border-indigo-500 w-44"
              />
            </div>

            <button
              onClick={() => {
                loadOrders();
                if (socketRef.current && socketRef.current.readyState === WebSocket.OPEN) {
                  socketRef.current.send(JSON.stringify({ type: 'reload' }));
                }
              }}
              className="p-1.5 rounded-lg bg-white/[0.05] border border-white/10 hover:bg-white/10 text-slate-300 transition"
              title="Refresh tickets (HTTP & WebSocket Snapshot)"
            >
              <RefreshCw className={`h-4 w-4 ${isLoading ? 'animate-spin text-indigo-400' : ''}`} />
            </button>

            <button
              onClick={() => setAutoRefresh(!autoRefresh)}
              className={`px-2.5 py-1.5 rounded-lg text-xs font-medium border flex items-center gap-1.5 transition ${
                autoRefresh
                  ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                  : 'bg-white/[0.05] border-white/10 text-slate-400'
              }`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${autoRefresh ? 'bg-emerald-400 animate-pulse' : 'bg-slate-500'}`} />
              Auto-Sync
            </button>

            {isWsConnected ? (
              <span className="hidden sm:flex items-center gap-1.5 text-[11px] font-semibold text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 px-2.5 py-1 rounded-lg">
                <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
                Live Pub/Sub (&lt;50ms)
              </span>
            ) : (
              <span className="hidden sm:flex items-center gap-1.5 text-[11px] font-semibold text-amber-400 bg-amber-500/10 border border-amber-500/20 px-2.5 py-1 rounded-lg">
                <span className="h-2 w-2 rounded-full bg-amber-400" />
                Polling Fallback
              </span>
            )}
          </div>
        </header>

        {/* KDS Notification Banner */}
        {notification && (
          <div
            className={`px-6 py-2.5 text-xs font-semibold flex items-center justify-between border-b transition-all animate-fadeIn ${
              notification.type === 'error'
                ? 'bg-rose-500/20 border-rose-500/30 text-rose-300'
                : 'bg-emerald-500/20 border-emerald-500/30 text-emerald-300'
            }`}
          >
            <div className="flex items-center gap-2">
              {notification.type === 'error' ? (
                <AlertCircle className="h-4 w-4 text-rose-400 shrink-0" />
              ) : (
                <Check className="h-4 w-4 text-emerald-400 shrink-0" />
              )}
              <span>{notification.message}</span>
            </div>
            <button onClick={() => setNotification(null)}>
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}


        {/* Main KDS Columns Area */}
        <div className="flex-1 overflow-x-auto p-6">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6 h-full min-w-[900px]">
            {/* COLUMN 1: In Preparation / Pending */}
            <div className="flex flex-col h-full rounded-2xl bg-white/[0.02] border border-white/10 p-4">
              <div className="flex items-center justify-between mb-4 pb-3 border-b border-white/10">
                <div className="flex items-center gap-2">
                  <div className="h-3 w-3 rounded-full bg-amber-400 animate-pulse" />
                  <span className="font-bold text-sm tracking-wide text-white uppercase">In Kitchen Prep</span>
                </div>
                <span className="px-2.5 py-0.5 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/30 text-xs font-bold">
                  {preparingOrders.length}
                </span>
              </div>

              <div className="flex-1 overflow-y-auto space-y-4 pr-1">
                {isLoading ? (
                  <div className="space-y-4">
                    <KdsTicketSkeleton />
                    <KdsTicketSkeleton />
                  </div>
                ) : preparingOrders.length === 0 ? (
                  <div className="h-48 flex flex-col items-center justify-center text-slate-500 text-xs border border-dashed border-white/10 rounded-xl">
                    <CheckCircle2 className="h-6 w-6 mb-2 text-slate-600" />
                    No active tickets in prep
                  </div>
                ) : (
                  preparingOrders.map((order) => (
                    <TicketCard
                      key={order.id}
                      order={order}
                      activeStation={activeStation}
                      urgency={getTicketUrgency(order.createdAtMs)}
                      onAdvance={() => handleUpdateStatus(order.id, 'READY')}
                      advanceLabel="Mark Ready"
                      advanceColor="bg-emerald-600 hover:bg-emerald-500"
                      onPrint={() => setSelectedTicketForPrint(order)}
                      itemMatchesStation={itemMatchesStation}
                    />
                  ))
                )}
              </div>
            </div>

            {/* COLUMN 2: Ready for Pickup */}
            <div className="flex flex-col h-full rounded-2xl bg-white/[0.02] border border-white/10 p-4">
              <div className="flex items-center justify-between mb-4 pb-3 border-b border-white/10">
                <div className="flex items-center gap-2">
                  <div className="h-3 w-3 rounded-full bg-emerald-400" />
                  <span className="font-bold text-sm tracking-wide text-white uppercase">Ready at Front Counter</span>
                </div>
                <span className="px-2.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 text-xs font-bold">
                  {readyOrders.length}
                </span>
              </div>

              <div className="flex-1 overflow-y-auto space-y-4 pr-1">
                {isLoading ? (
                  <div className="space-y-4">
                    <KdsTicketSkeleton />
                  </div>
                ) : readyOrders.length === 0 ? (
                  <div className="h-48 flex flex-col items-center justify-center text-slate-500 text-xs border border-dashed border-white/10 rounded-xl">
                    <ShoppingBag className="h-6 w-6 mb-2 text-slate-600" />
                    No bagged orders waiting
                  </div>
                ) : (
                  readyOrders.map((order) => (
                    <TicketCard
                      key={order.id}
                      order={order}
                      activeStation={activeStation}
                      urgency={getTicketUrgency(order.createdAtMs)}
                      onAdvance={() => handleUpdateStatus(order.id, 'COMPLETED')}
                      advanceLabel="Bump / Picked Up"
                      advanceColor="bg-indigo-600 hover:bg-indigo-500"
                      onPrint={() => setSelectedTicketForPrint(order)}
                      itemMatchesStation={itemMatchesStation}
                    />
                  ))
                )}
              </div>
            </div>

            {/* COLUMN 3: Completed / Bump History */}
            <div className="flex flex-col h-full rounded-2xl bg-white/[0.02] border border-white/10 p-4 opacity-75 hover:opacity-100 transition">
              <div className="flex items-center justify-between mb-4 pb-3 border-b border-white/10">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-slate-400" />
                  <span className="font-bold text-sm tracking-wide text-slate-300 uppercase">Shift History (Bumped)</span>
                </div>
                <span className="px-2.5 py-0.5 rounded-full bg-white/10 text-slate-300 text-xs font-bold">
                  {completedOrders.length}
                </span>
              </div>

              <div className="flex-1 overflow-y-auto space-y-4 pr-1">
                {isLoading ? (
                  <div className="space-y-3">
                    <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/5 space-y-2 animate-pulse">
                      <div className="h-3 w-16 bg-white/15 rounded" />
                      <div className="h-3.5 w-24 bg-white/10 rounded" />
                      <div className="h-2.5 w-40 bg-white/5 rounded" />
                    </div>
                    <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/5 space-y-2 animate-pulse">
                      <div className="h-3 w-16 bg-white/15 rounded" />
                      <div className="h-3.5 w-24 bg-white/10 rounded" />
                      <div className="h-2.5 w-40 bg-white/5 rounded" />
                    </div>
                  </div>
                ) : completedOrders.length === 0 ? (
                  <div className="h-48 flex flex-col items-center justify-center text-slate-500 text-xs border border-dashed border-white/10 rounded-xl">
                    <Clock className="h-6 w-6 mb-2 text-slate-600" />
                    No completed orders yet
                  </div>
                ) : (
                  completedOrders.slice(0, 10).map((order) => (
                    <div
                      key={order.id}
                      className="p-3.5 rounded-xl bg-white/[0.02] border border-white/5 space-y-2 hover:bg-white/[0.04] transition"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-bold text-xs text-slate-300">#{order.order_number}</span>
                        <span className="text-[10px] px-2 py-0.5 rounded-md bg-white/10 text-slate-400 font-semibold">
                          {order.status}
                        </span>
                      </div>
                      <div className="text-xs font-semibold text-slate-200">{order.customer_name}</div>
                      <div className="text-[11px] text-slate-400 truncate">
                        {order.items.map((i) => `${i.qty || 1}x ${i.name}`).join(', ')}
                      </div>
                      <div className="flex items-center justify-between text-[10px] text-slate-500 pt-1 border-t border-white/5">
                        <span>Total: {formatEGP(order.total)}</span>
                        <button
                          onClick={() => setSelectedTicketForPrint(order)}
                          className="hover:text-slate-300 flex items-center gap-1"
                        >
                          <Printer className="h-3 w-3" /> Reprint
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>

        {/* ESC/POS Monospaced Thermal Ticket Modal */}
        {selectedTicketForPrint && (
          <ThermalTicketModal
            order={selectedTicketForPrint}
            venue={activeVenue}
            onClose={() => setSelectedTicketForPrint(null)}
          />
        )}
      </div>
    </AppShell>
  );
}

// ── Individual KDS Ticket Component ──
function TicketCard({
  order,
  activeStation,
  urgency,
  onAdvance,
  advanceLabel,
  advanceColor,
  onPrint,
  itemMatchesStation,
}: {
  order: OrderRecord;
  activeStation: StationFilter;
  urgency: { label: string; color: string; pulse?: boolean };
  onAdvance: () => void;
  advanceLabel: string;
  advanceColor: string;
  onPrint: () => void;
  itemMatchesStation: (item: OrderItem, station: StationFilter) => boolean;
}) {
  const visibleItems = order.items.filter((it) => itemMatchesStation(it, activeStation));
  const isEscalation = Boolean(
    order.is_escalated ||
    order.status === 'MANUAL_REVIEW' ||
    order.order_type === 'escalation' ||
    order.escalation_reason
  );

  return (
    <div className={`rounded-2xl bg-[#111322] border shadow-xl overflow-hidden flex flex-col transition hover:border-indigo-500/40 ${
      isEscalation ? 'border-rose-500/50 bg-[#16121e]' : 'border-white/10'
    }`}>
      {/* Header */}
      <div className="px-4 py-3 bg-white/[0.03] border-b border-white/10 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="font-mono font-black text-base text-white tracking-wider">#{order.order_number}</span>
          <span className="text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full font-bold bg-white/10 text-slate-300">
            {order.order_type}
          </span>
          {isEscalation && (
            <span className="text-[10px] font-black px-2 py-0.5 rounded-full bg-rose-500/20 text-rose-300 border border-rose-500/40 animate-pulse flex items-center gap-1">
              <AlertCircle className="h-3 w-3" />
              [SIMULATED ESCALATION]
            </span>
          )}
        </div>
        <span className={`text-[11px] font-bold px-2.5 py-0.5 rounded-full border ${urgency.color}`}>
          {urgency.label}
        </span>
      </div>

      {/* Escalation Notice */}
      {isEscalation && (
        <div className="mx-4 mt-3 px-3 py-2 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-200 text-xs flex items-center gap-2">
          <AlertCircle className="h-4 w-4 text-rose-400 shrink-0" />
          <div className="leading-tight">
            <span className="font-bold">Staff Handoff Requested: </span>
            <span className="text-slate-300">{order.escalation_reason || 'Customer asked to talk to a team member'}</span>
          </div>
        </div>
      )}

      {/* Customer Info & Truthful Payment Notice */}
      <div className="px-4 pt-3 pb-2 flex items-start justify-between text-xs gap-3">
        <div>
          <div className="font-bold text-white text-sm">{order.customer_name}</div>
          {order.customer_phone && (
            <div className="text-[11px] text-slate-400 font-mono flex items-center gap-1 mt-0.5">
              <Phone className="h-3 w-3" />
              {order.customer_phone}
            </div>
          )}
          {order.delivery_address && (
            <div dir="auto" className="text-[11px] text-amber-300 font-semibold mt-1 bg-amber-500/10 border border-amber-500/25 px-2 py-0.5 rounded-lg">
              عنوان التوصيل: {order.delivery_address}
            </div>
          )}
        </div>
        <div className="text-right">
          <div className="text-[10px] text-slate-400 uppercase font-semibold">Payment Method</div>
          <div className="text-xs font-bold text-amber-400">Pay at Pickup</div>
          <div className="text-[9px] font-mono text-amber-300/90 bg-amber-500/10 border border-amber-500/25 px-1.5 py-0.5 rounded mt-0.5 inline-block">
            [SIMULATED - NO PAYMENT TAKEN]
          </div>
          <div className="font-mono font-bold text-sm text-emerald-400 mt-1">{formatEGP(order.total)}</div>
        </div>
      </div>

      {/* Items List */}
      <div className="px-4 py-3 space-y-2 flex-1 border-t border-b border-white/5 bg-black/20">
        {visibleItems.length === 0 ? (
          <div className="text-[11px] text-slate-500 italic">No items for this station</div>
        ) : (
          visibleItems.map((item, idx) => (
            <div key={idx} className="flex items-start justify-between text-xs">
              <div dir="auto" className="pr-2">
                <span className="font-bold text-white text-sm mr-2">{item.qty || 1}x</span>
                <span className="text-slate-200 font-semibold">
                  {item.name} {item.size ? `(${item.size})` : ''}
                </span>
                {item.modifiers && item.modifiers.length > 0 && (
                  <div dir="auto" className="text-[11px] text-amber-300 font-medium pl-4 pr-3 space-y-0.5 mt-0.5">
                    {item.modifiers.map((m, mIdx) => (
                      <div key={mIdx}>• {m}</div>
                    ))}
                  </div>
                )}
              </div>
              <span className="font-mono text-slate-400 text-[11px]">{formatEGP(item.price)}</span>
            </div>
          ))
        )}
      </div>

      {/* Actions Toolbar - Fake SMS Link Removed */}
      <div className="p-3 bg-white/[0.02] flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={onPrint}
          className="p-2 rounded-xl bg-white/[0.06] border border-white/10 hover:bg-white/15 text-slate-300 transition"
          title="ESC/POS Thermal Ticket Preview"
        >
          <Printer className="h-4 w-4" />
        </button>

        <button
          type="button"
          onClick={onAdvance}
          className={`flex-1 py-2 px-3 rounded-xl font-bold text-xs text-white flex items-center justify-center gap-1.5 shadow-lg transition ${advanceColor}`}
        >
          <Check className="h-3.5 w-3.5" />
          {advanceLabel}
        </button>
      </div>
    </div>
  );
}

// ── Monospaced ESC/POS Thermal Ticket Modal ──
function ThermalTicketModal({
  order,
  venue,
  onClose,
}: {
  order: OrderRecord;
  venue: any;
  onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
      <div className="relative w-full max-w-sm rounded-2xl bg-[#0e101a] border border-white/20 p-6 shadow-2xl space-y-4">
        <div className="flex items-center justify-between border-b border-white/10 pb-3">
          <div className="flex items-center gap-2">
            <Printer className="h-4 w-4 text-indigo-400" />
            <h3 className="font-bold text-white text-sm">ESC/POS Thermal Kitchen Ticket</h3>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-white">
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Paper Receipt Monospaced Simulation */}
        <div className="p-4 rounded-xl bg-[#fafafa] text-black font-mono text-[11px] leading-tight space-y-2 shadow-inner select-all">
          <div className="text-center font-bold text-sm uppercase">{venue?.name || 'VOICEDINE RESTAURANT'}</div>
          {venue?.address && <div className="text-center text-[10px]">{venue.address}</div>}
          {venue?.phone && <div className="text-center text-[10px]">{venue.phone}</div>}
          <div className="border-b border-dashed border-black my-1.5" />

          <div className="flex justify-between font-bold text-xs">
            <span>TICKET #{order.order_number}</span>
            <span>{order.order_type.toUpperCase()}</span>
          </div>
          <div className="flex justify-between text-[10px]">
            <span>GUEST: {order.customer_name}</span>
            <span>{new Date(order.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
          </div>
          {order.customer_phone && <div className="text-[10px]">PHONE: {order.customer_phone}</div>}
          {order.delivery_address && <div dir="auto" className="text-[10px] font-bold">عنوان التوصيل: {order.delivery_address}</div>}
          <div className="border-b border-dashed border-black my-1.5" />

          {/* Items */}
          <div className="space-y-1 py-1">
            {order.items.map((it, i) => (
              <div key={i} className="space-y-0.5">
                <div className="flex justify-between font-bold">
                  <span>{it.qty || 1}x {it.name}</span>
                  <span>{formatEGP(it.price)}</span>
                </div>
                {it.modifiers && it.modifiers.map((m, mI) => (
                  <div key={mI} className="pl-3 text-[10px] font-semibold text-gray-700">
                    * {m}
                  </div>
                ))}
              </div>
            ))}
          </div>

          <div className="border-b border-dashed border-black my-1.5" />
          <div className="flex justify-between text-[10px]">
            <span>SUBTOTAL:</span>
            <span>{formatEGP(order.subtotal)}</span>
          </div>
          <div className="flex justify-between text-[10px]">
            <span>TAX (14%):</span>
            <span>{formatEGP(order.tax)}</span>
          </div>
          <div className="flex justify-between font-bold text-xs pt-1 border-t border-black">
            <span>TOTAL:</span>
            <span>{formatEGP(order.total)}</span>
          </div>
          <div className="text-[10px] pt-1 font-bold text-black">
            PAYMENT: Pay at Pickup [SIMULATED - NO PAYMENT TAKEN]
          </div>

          <div className="border-b border-dashed border-black my-2" />
          <div className="text-center text-[9px] font-mono font-bold text-gray-700">
            [SIMULATED KDS • LOCAL POS EMULATOR]
          </div>
        </div>

        <div className="flex items-center justify-end gap-2 pt-2">
          <button
            onClick={() => window.print()}
            className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 font-bold text-xs text-white flex items-center gap-1.5 shadow-lg"
          >
            <Printer className="h-3.5 w-3.5" />
            Print to Thermal
          </button>
        </div>
      </div>
    </div>
  );
}
