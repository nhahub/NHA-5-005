/**
 * Frontend API client for AI Restaurant Voice Call Center.
 * Supports authentication tokens, REST endpoints, and WebSocket helper.
 */

export function getApiBase(): string {
  if (typeof window !== 'undefined' && window.location.hostname && window.location.hostname !== 'localhost' && window.location.hostname !== '127.0.0.1') {
    return `${window.location.protocol}//${window.location.hostname}:8000`;
  }
  return process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
}

export function getWsBase(): string {
  if (typeof window !== 'undefined' && window.location.hostname && window.location.hostname !== 'localhost' && window.location.hostname !== '127.0.0.1') {
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${proto}//${window.location.hostname}:8000`;
  }
  return process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000';
}

export interface Venue {
  id: string;
  name: string;
  slug: string;
  cuisine_type: string;
  tax_rate: number;
  currency?: string;
  location_id: string | null;
  phone: string;
  address: string;
  greeting: string;
  menu_id: string | null;
}

export interface CallRecord {
  id: string;
  restaurant_id: string;
  location_id: string;
  caller_number: string | null;
  caller_name: string | null;
  status: string;
  call_source: string;
  duration_seconds: number | null;
  ai_resolution: boolean | null;
  customer_sentiment: string | null;
  avg_confidence: number | null;
  created_at: string;
}

export interface EscalationRecord {
  id: string;
  call_id: string;
  restaurant_id: string;
  location_id: string;
  reason: string;
  priority: 'LOW' | 'NORMAL' | 'HIGH' | 'URGENT';
  description: string | null;
  ai_context: Record<string, unknown>;
  status: string;
  resolution_notes: string | null;
  created_at: string;
}

export interface KdsSnapshotMessage {
  type: 'snapshot';
  restaurant_id: string;
  orders: any[];
}

export class ApiClient {
  private static token: string | null = null;
  private static inFlightRequests = new Map<string, Promise<any>>();
  private static demoSessionRefreshPromise: Promise<string> | null = null;
  public static readonly REQUEST_TIMEOUT_MS = 15000;

  static setToken(token: string) {
    this.token = token;
    if (typeof window !== 'undefined') {
      localStorage.setItem('auth_token', token);
    }
  }

  static getToken(): string | null {
    if (this.token) return this.token;
    if (typeof window !== 'undefined') {
      this.token = localStorage.getItem('auth_token');
    }
    return this.token;
  }

  static clearToken() {
    this.token = null;
    if (typeof window !== 'undefined') {
      localStorage.removeItem('auth_token');
    }
  }

  private static decodeJwtPayload(token: string): Record<string, any> | null {
    try {
      const parts = token.split('.');
      if (parts.length !== 3) return null;
      const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
      const padded = base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), '=');
      const decoded =
        typeof atob === 'function'
          ? atob(padded)
          : Buffer.from(padded, 'base64').toString('utf-8');
      return JSON.parse(decoded);
    } catch {
      return null;
    }
  }

  static isTokenUsable(token: string | null, expectedRestaurantId?: string): boolean {
    if (!token || token === 'demo-token') return false;
    const payload = this.decodeJwtPayload(token);
    if (!payload || typeof payload !== 'object') return false;

    // Require non-expired JWT with at least a 30-second validity buffer
    if (typeof payload.exp !== 'number' || payload.exp * 1000 <= Date.now() + 30_000) {
      return false;
    }

    // If caller expects a specific demo venue, ensure demo token matches that restaurant_id
    const isDemoToken =
      payload.sub === 'demo-session' ||
      payload.is_demo === true ||
      payload.type === 'demo_session' ||
      payload.role === 'DEMO_USER';
    if (expectedRestaurantId && isDemoToken) {
      if (
        !payload.restaurant_id ||
        String(payload.restaurant_id).toLowerCase() !== String(expectedRestaurantId).toLowerCase()
      ) {
        return false;
      }
    }

    return true;
  }

  static clearInFlightRequests() {
    this.inFlightRequests.clear();
  }

  static async request<T>(endpoint: string, options: RequestInit = {}, _retried = false): Promise<T> {
    const method = (options.method || 'GET').toUpperCase();
    const isGet = method === 'GET';
    const isAuthEndpoint =
      endpoint.startsWith('/api/v1/auth/login') ||
      endpoint.startsWith('/api/v1/auth/register') ||
      endpoint.startsWith('/api/v1/auth/demo-session');

    let token = isAuthEndpoint ? null : this.getToken();

    // Auto-refresh missing/expired demo token before making non-auth browser API calls
    if (!isAuthEndpoint && typeof window !== 'undefined' && (!token || !this.isTokenUsable(token))) {
      try {
        token = await this.ensureDemoToken();
      } catch {
        // Proceed and let backend return explicit auth error if demo-session also fails
      }
    }

    // In-flight request deduplication for concurrent identical GET requests
    // Only deduplicate if caller did not provide their own AbortSignal
    const shouldDedupe = isGet && !options.signal;
    const dedupeKey = shouldDedupe
      ? `GET:${token || 'anon'}:${getApiBase()}${endpoint}`
      : null;

    if (dedupeKey && this.inFlightRequests.has(dedupeKey)) {
      return this.inFlightRequests.get(dedupeKey)! as Promise<T>;
    }

    const execute = async (): Promise<T> => {
      const controller = new AbortController();
      let didTimeout = false;

      // Forward caller-provided abort signal if present
      let callerAbortHandler: (() => void) | null = null;
      if (options.signal) {
        if (options.signal.aborted) {
          controller.abort(options.signal.reason);
        } else {
          callerAbortHandler = () => controller.abort(options.signal?.reason);
          options.signal.addEventListener('abort', callerAbortHandler, { once: true });
        }
      }

      // 15-second timeout via AbortController and setTimeout
      const timeoutId = setTimeout(() => {
        didTimeout = true;
        controller.abort();
      }, ApiClient.REQUEST_TIMEOUT_MS);

      const headers: Record<string, string> = {
        'Content-Type': 'application/json',
        ...((options.headers as Record<string, string>) || {}),
      };

      if (token && !isAuthEndpoint) {
        headers['Authorization'] = `Bearer ${token}`;
      }

      try {
        const res = await fetch(`${getApiBase()}${endpoint}`, {
          ...options,
          headers,
          signal: controller.signal,
        });

        // Recover transparently from HTTP 401 by refreshing the signed demo session token once
        if (res.status === 401 && !isAuthEndpoint && !_retried && typeof window !== 'undefined') {
          this.clearToken();
          let bodyRestaurantId: string | undefined;
          if (typeof options.body === 'string') {
            try {
              const parsed = JSON.parse(options.body);
              if (parsed?.restaurant_id) {
                bodyRestaurantId = String(parsed.restaurant_id);
              }
            } catch {}
          }
          try {
            await this.ensureDemoToken(bodyRestaurantId, true);
            return await this.request<T>(endpoint, options, true);
          } catch {
            // Fall through to standard error handling below
          }
        }

        if (!res.ok) {
          const errorData = await res.json().catch(() => ({ detail: res.statusText }));
          throw new Error(errorData.detail || `Request failed with status ${res.status}`);
        }

        return await res.json();
      } catch (err: any) {
        if (didTimeout) {
          throw new Error(`Request to ${endpoint} timed out after ${ApiClient.REQUEST_TIMEOUT_MS}ms`);
        }
        throw err;
      } finally {
        clearTimeout(timeoutId);
        if (options.signal && callerAbortHandler) {
          options.signal.removeEventListener('abort', callerAbortHandler);
        }
      }
    };

    if (dedupeKey) {
      const promise = execute().finally(() => {
        ApiClient.inFlightRequests.delete(dedupeKey);
      });
      ApiClient.inFlightRequests.set(dedupeKey, promise);
      return promise;
    }

    return execute();
  }

  // ── Auth ──
  static async login(email: string, password: string) {
    const data = await this.request<{ access_token: string; user_id: string; tenant_id: string; role: string }>(
      '/api/v1/auth/login',
      {
        method: 'POST',
        body: JSON.stringify({ email, password }),
      }
    );
    this.setToken(data.access_token);
    return data;
  }

  static async register(payload: { email: string; password: string; full_name: string; tenant_name: string; restaurant_name: string }) {
    const data = await this.request<{ access_token: string; user_id: string; tenant_id: string; role: string }>(
      '/api/v1/auth/register',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    );
    this.setToken(data.access_token);
    return data;
  }

  static async getMe() {
    return this.request<{ id: string; email: string; full_name: string; role: string; tenant_id: string; restaurant_id: string | null }>(
      '/api/v1/auth/me'
    );
  }

  // ── Demo Session Auth ──
  static async getDemoSession(restaurantId?: string) {
    const payload = restaurantId ? { restaurant_id: restaurantId } : {};
    const res = await this.request<{
      access_token: string;
      token_type: string;
      expires_in: number;
      restaurant_id: string;
      restaurant_name: string;
      currency: string;
    }>('/api/v1/auth/demo-session', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    if (res?.access_token) {
      this.setToken(res.access_token);
    }
    return res;
  }

  static async ensureDemoToken(restaurantId?: string, forceRefresh = false): Promise<string> {
    if (!forceRefresh) {
      const token = this.getToken();
      if (this.isTokenUsable(token, restaurantId)) {
        return token!;
      }
    } else {
      this.clearToken();
    }

    if (this.demoSessionRefreshPromise) {
      const pendingToken = await this.demoSessionRefreshPromise;
      if (this.isTokenUsable(pendingToken, restaurantId)) {
        return pendingToken;
      }
    }

    const refreshPromise = (async () => {
      try {
        const session = await this.getDemoSession(restaurantId);
        return session.access_token;
      } catch (err) {
        // If stored/requested restaurantId no longer exists (404), fall back cleanly to default demo venue
        if (restaurantId) {
          const fallbackSession = await this.getDemoSession(undefined);
          return fallbackSession.access_token;
        }
        throw err;
      }
    })().finally(() => {
      if (this.demoSessionRefreshPromise === refreshPromise) {
        this.demoSessionRefreshPromise = null;
      }
    });

    this.demoSessionRefreshPromise = refreshPromise;
    return refreshPromise;
  }

  // ── Analytics ──
  static async getDashboardMetrics(restaurantId?: string, days = 7) {
    const query = new URLSearchParams();
    if (restaurantId) query.set('restaurant_id', restaurantId);
    query.set('days', days.toString());
    return this.request<any>(`/api/v1/analytics/dashboard?${query.toString()}`);
  }

  static async getOrdersByStatus(restaurantId?: string) {
    const query = new URLSearchParams();
    if (restaurantId) query.set('restaurant_id', restaurantId);
    return this.request<Record<string, number>>(`/api/v1/analytics/orders-by-status?${query.toString()}`);
  }

  // ── Restaurants & Locations ──
  static async getRestaurants() {
    return this.request<any[]>('/api/v1/restaurants');
  }

  static async getVenues() {
    return this.request<Venue[]>('/api/v1/restaurants/venues');
  }

  static async onboardRestaurant(payload: {
    name: string;
    cuisine_type?: string;
    phone?: string;
    address?: string;
    city?: string;
    state?: string;
    zip_code?: string;
    tax_rate?: number;
    greeting?: string;
    categories: Array<{
      name: string;
      description?: string;
      items: Array<{
        name: string;
        base_price: number;
        description?: string;
        allergens?: string[];
        dietary_tags?: string[];
      }>;
    }>;
  }) {
    return this.request<any>('/api/v1/restaurants/onboard', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  static async getLocations(restaurantId: string) {
    return this.request<any[]>(`/api/v1/restaurants/${restaurantId}/locations`);
  }

  static async getAiConfig(restaurantId: string) {
    return this.request<any>(`/api/v1/restaurants/${restaurantId}/ai-config`);
  }

  static async updateAiConfig(restaurantId: string, data: any) {
    return this.request<any>(`/api/v1/restaurants/${restaurantId}/ai-config`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    });
  }

  // ── Menu ──
  static async getMenu(restaurantId: string) {
    return this.request<any>(`/api/v1/restaurants/${restaurantId}/menu`);
  }

  static async toggleItemAvailability(restaurantId: string, itemId: string) {
    return this.request<{ item_id: string; is_available: boolean }>(
      `/api/v1/restaurants/${restaurantId}/menu/items/${itemId}/toggle-availability`,
      { method: 'POST' }
    );
  }

  static async createMenuCategory(restaurantId: string, menuId: string, data: { name: string; description?: string }) {
    return this.request<any>(`/api/v1/restaurants/${restaurantId}/menu/${menuId}/categories`, { method: 'POST', body: JSON.stringify(data) });
  }

  static async createMenuItem(
    restaurantId: string,
    categoryId: string,
    data: { name: string; description?: string; ai_notes?: string; base_price: number }
  ) {
    return this.request<any>(`/api/v1/restaurants/${restaurantId}/menu/categories/${categoryId}/items`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  static async updateMenuItem(
    restaurantId: string,
    itemId: string,
    data: { name?: string; description?: string; ai_notes?: string; base_price?: number; is_available?: boolean }
  ) {
    return this.request<{ success: boolean; message: string; item: any }>(
      `/api/v1/restaurants/${restaurantId}/menu/items/${itemId}`,
      {
        method: 'PATCH',
        body: JSON.stringify(data),
      }
    );
  }

  static async ragSearchMenu(restaurantId: string, query: string, topK = 6, category?: string) {
    const params = new URLSearchParams();
    params.set('q', query);
    params.set('top_k', String(topK));
    if (category && category !== 'All') {
      params.set('category', category);
    }
    return this.request<{ query: string; results: any[]; count: number }>(
      `/api/v1/restaurants/${restaurantId}/menu/rag-search?${params.toString()}`
    );
  }

  // ── Orders ──
  static async getOrders(params: { restaurant_id?: string; location_id?: string; status?: string; page?: number; per_page?: number } = {}) {
    const query = new URLSearchParams();
    if (params.restaurant_id) query.set('restaurant_id', params.restaurant_id);
    if (params.location_id) query.set('location_id', params.location_id);
    if (params.status) query.set('status', params.status);
    if (params.page) query.set('page', params.page.toString());
    if (params.per_page) query.set('per_page', params.per_page.toString());
    return this.request<any>(`/api/v1/orders?${query.toString()}`);
  }

  static async updateOrderStatus(orderId: string, status: string) {
    return this.request<any>(`/api/v1/orders/${orderId}/status?status=${status}`, {
      method: 'PATCH',
    });
  }

  static async cancelOrder(orderId: string, reason: string) {
    return this.request<any>(`/api/v1/orders/${orderId}/cancel`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    });
  }

  // ── KDS Snapshot HTTP Fallback (Feature 11) ──
  static async getKdsSnapshot(restaurantId: string): Promise<KdsSnapshotMessage> {
    return this.request<KdsSnapshotMessage>(`/api/v1/orders/kds/snapshot?restaurant_id=${encodeURIComponent(restaurantId)}`);
  }

  // ── Calls ──
  static async getCalls(params: { restaurant_id?: string; status?: string; page?: number; per_page?: number } = {}) {
    const query = new URLSearchParams();
    if (params.restaurant_id) query.set('restaurant_id', params.restaurant_id);
    if (params.status) query.set('status', params.status);
    if (params.page) query.set('page', params.page.toString());
    if (params.per_page) query.set('per_page', params.per_page.toString());
    return this.request<{ calls: CallRecord[]; total: number; page: number; per_page: number }>(`/api/v1/calls?${query.toString()}`);
  }

  static async getCallTranscript(callId: string) {
    return this.request<{ call_id: string; turns: any[] }>(`/api/v1/calls/${callId}/transcript`);
  }

  // â”€â”€ Escalations â”€â”€
  static async getEscalations(params: { restaurant_id?: string; page?: number; per_page?: number } = {}) {
    const query = new URLSearchParams();
    if (params.restaurant_id) query.set('restaurant_id', params.restaurant_id);
    if (params.page) query.set('page', params.page.toString());
    if (params.per_page) query.set('per_page', params.per_page.toString());
    return this.request<{ escalations: EscalationRecord[]; total: number; page: number; per_page: number }>(`/api/v1/escalations?${query.toString()}`);
  }

  static async resolveEscalation(escalationId: string, resolutionNotes = '') {
    return this.request<EscalationRecord>(`/api/v1/escalations/${escalationId}/resolve`, {
      method: 'PATCH',
      body: JSON.stringify({ resolution_notes: resolutionNotes }),
    });
  }

  static async lookupCaller(phone: string, restaurantId?: string) {

    return this.request<{
      phone: string;
      profile: {
        name: string;
        order_count: number;
        favorite_item: string;
        allergens: string[];
        allergy: string;
        last_address: string;
      } | null;
      is_returning: boolean;
    }>('/api/v1/voice/caller-lookup', {
      method: 'POST',
      body: JSON.stringify({ phone, restaurant_id: restaurantId }),
    });
  }

  // ── Voice & AI Engine ──
  static async voiceChat(payload: {
    message: string;
    call_id?: string;
    restaurant_id?: string;
    location_id?: string;
    caller_phone?: string;
  }) {
    return this.request<{
      call_id: string;
      restaurant_id: string;
      restaurant_name?: string;
      response: string;
      tool_calls: Array<{ name: string; args: any; result: any }>;
      latency_ms: number;
      order?: any;
      greeting?: string;
      is_gpt: boolean;
      caller_context?: any;
    }>('/api/v1/voice/chat', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  static async getAiStatus() {
    return this.request<{
      model: string;
      provider: string;
      is_ready: boolean;
      has_api_key: boolean;
      engine_label: string;
      tts_voice: string;
      tts_voice_ar?: string;
    }>('/api/v1/voice/ai-status');
  }

  /** Synthesize an agent reply with the backend neural voice (Egyptian Salma for Arabic). Returns MP3. */
  static async synthesizeSpeech(text: string, signal?: AbortSignal): Promise<Blob> {
    const res = await fetch(`${getApiBase()}/api/v1/voice/tts`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
      signal,
    });
    if (!res.ok) {
      const errorData = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(errorData.detail || `TTS failed with status ${res.status}`);
    }
    return res.blob();
  }

  // ── Voice WebSocket ──
  static createVoiceSocket(
    restaurantId?: string,
    locationId?: string,
    callId?: string,
    tokenOverride?: string
  ): WebSocket {
    const token = tokenOverride || this.getToken() || '';
    const params = new URLSearchParams();
    if (token) params.set('token', token);
    if (restaurantId) params.set('restaurant_id', restaurantId);
    if (locationId) params.set('location_id', locationId);
    if (callId) params.set('call_id', callId);
    return new WebSocket(`${getWsBase()}/api/v1/voice/ws?${params.toString()}`);
  }

  // ── KDS WebSocket ──
  static createKdsSocket(restaurantId: string, tokenOverride?: string): WebSocket {
    const token = tokenOverride || this.getToken() || '';
    const params = new URLSearchParams();
    if (token) params.set('token', token);
    params.set('restaurant_id', restaurantId);
    return new WebSocket(`${getWsBase()}/api/v1/orders/kds/ws?${params.toString()}`);
  }
}

