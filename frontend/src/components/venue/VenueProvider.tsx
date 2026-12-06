'use client';

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { ApiClient, Venue } from '@/lib/api';

interface VenueContextValue {
  venues: Venue[];
  activeVenue: Venue | null;
  isLoading: boolean;
  error: string | null;
  selectVenue: (venue: Venue) => void;
  refreshVenues: () => Promise<void>;
  addVenue: (venue: Venue) => void;
}

const VenueContext = createContext<VenueContextValue | undefined>(undefined);
const STORAGE_KEY = 'active_venue_id';

export function VenueProvider({ children }: { children: React.ReactNode }) {
  const [venues, setVenues] = useState<Venue[]>([]);
  const [activeVenue, setActiveVenue] = useState<Venue | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refreshVenues = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const list = await ApiClient.getVenues();
      const savedId = window.localStorage.getItem(STORAGE_KEY);
      const selected = list.find((venue) => venue.id === savedId) ?? list[0] ?? null;
      setVenues(list);
      setActiveVenue(selected);
      if (selected) {
        window.localStorage.setItem(STORAGE_KEY, selected.id);
        window.localStorage.setItem('active_venue_data', JSON.stringify(selected));
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to load restaurants.');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => { void refreshVenues(); }, [refreshVenues]);

  const selectVenue = useCallback((venue: Venue) => {
    setActiveVenue(venue);
    window.localStorage.setItem(STORAGE_KEY, venue.id);
    window.localStorage.setItem('active_venue_data', JSON.stringify(venue));
    window.dispatchEvent(new CustomEvent('venue_changed', { detail: venue }));
  }, []);

  const addVenue = useCallback((venue: Venue) => {
    setVenues((current) => [venue, ...current.filter((item) => item.id !== venue.id)]);
    selectVenue(venue);
  }, [selectVenue]);

  const value = useMemo(() => ({ venues, activeVenue, isLoading, error, selectVenue, refreshVenues, addVenue }), [venues, activeVenue, isLoading, error, selectVenue, refreshVenues, addVenue]);
  return <VenueContext.Provider value={value}>{children}</VenueContext.Provider>;
}

export function useVenue() {
  const context = useContext(VenueContext);
  if (!context) throw new Error('useVenue must be used inside VenueProvider.');
  return context;
}
