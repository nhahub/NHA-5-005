'use client';

import React, { useState, useEffect, useMemo, useRef } from 'react';
import AppShell from '@/components/layout/AppShell';
import {
  UtensilsCrossed,
  Search,
  CheckCircle2,
  XCircle,
  AlertCircle,
  Plus,
  Store,
  X,
  Sparkles,
  FileText,
  Pencil,
  Check,
} from 'lucide-react';
import { ApiClient } from '@/lib/api';
import { useVenue } from '@/components/venue/VenueProvider';
import { formatEGP } from '@/lib/currency';

interface MenuItem {
  id: string;
  category: string;
  name: string;
  description: string;
  ai_notes: string;
  price: number;
  is_available: boolean;
  dietary?: string[];
  allergens?: string[];
  rag_score?: number;
}

function useDebounce<T>(value: T, delay = 280): T {
  const [debouncedValue, setDebouncedValue] = useState<T>(value);
  useEffect(() => {
    const handler = setTimeout(() => setDebouncedValue(value), delay);
    return () => clearTimeout(handler);
  }, [value, delay]);
  return debouncedValue;
}

function MenuItemSkeleton() {
  return (
    <div className="glass-card p-5 border border-white/10 rounded-2xl animate-pulse flex flex-col justify-between space-y-4 min-h-[220px]">
      <div>
        <div className="flex items-start justify-between gap-3">
          <div className="space-y-1.5 w-2/3">
            <div className="h-2.5 w-16 bg-indigo-500/20 rounded" />
            <div className="h-4 w-36 bg-white/10 rounded" />
          </div>
          <div className="h-4 w-16 bg-emerald-500/20 rounded" />
        </div>
        <div className="mt-3 space-y-1.5">
          <div className="h-3 w-full bg-white/5 rounded" />
          <div className="h-3 w-4/5 bg-white/5 rounded" />
        </div>
        <div className="mt-3 h-10 w-full bg-indigo-500/10 rounded-xl" />
      </div>
      <div className="pt-4 border-t border-white/5 flex items-center justify-between">
        <div className="h-3 w-20 bg-white/5 rounded" />
        <div className="h-7 w-28 bg-white/10 rounded-xl" />
      </div>
    </div>
  );
}

export default function MenuManagementPage() {
  const { activeVenue } = useVenue();
  const [selectedCategory, setSelectedCategory] = useState('All');
  const [searchQuery, setSearchQuery] = useState('');
  const debouncedSearch = useDebounce(searchQuery, 280);
  const [ragResults, setRagResults] = useState<MenuItem[] | null>(null);
  const [isRagSearching, setIsRagSearching] = useState(false);

  const [toast, setToast] = useState<{ message: string; type: 'success' | 'error' } | null>(null);
  const toastTimerRef = useRef<NodeJS.Timeout | null>(null);

  const showToast = (message: string, type: 'success' | 'error' = 'success') => {
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    setToast({ message, type });
    toastTimerRef.current = setTimeout(() => setToast(null), 4000);
  };

  const [categories, setCategories] = useState<string[]>(['All']);
  const [menuItems, setMenuItems] = useState<MenuItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [categoryIds, setCategoryIds] = useState<Record<string, string>>({});
  const [menuId, setMenuId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Inline AI Note Editor State
  const [editingNoteId, setEditingNoteId] = useState<string | null>(null);
  const [noteDraft, setNoteDraft] = useState('');
  const [isSavingNote, setIsSavingNote] = useState(false);

  // Add Item Modal
  const [showAddModal, setShowAddModal] = useState(false);
  const [newItemName, setNewItemName] = useState('');
  const [newItemCat, setNewItemCat] = useState('');
  const [newItemPrice, setNewItemPrice] = useState('');
  const [newItemDesc, setNewItemDesc] = useState('');
  const [newItemAiNote, setNewItemAiNote] = useState('');

  // Load menu for venue
  const loadMenuForVenue = async (venueId: string) => {
    setIsLoading(true);
    try {
      const data = await ApiClient.getMenu(venueId);
      const flat: MenuItem[] = [];
      const cats: string[] = ['All'];
      const nextCategoryIds: Record<string, string> = {};

      if (data && data.menus) {
        data.menus.forEach((m: any) => {
          (m.categories || []).forEach((c: any) => {
            if (!cats.includes(c.name)) cats.push(c.name);
            nextCategoryIds[c.name] = c.id;
            (c.items || []).forEach((it: any) => {
              flat.push({
                id: it.id,
                category: c.name,
                name: it.name,
                description: it.description || '',
                ai_notes: it.ai_notes || '',
                price: it.base_price,
                is_available: it.is_available !== false,
                allergens: it.allergens || [],
                dietary: it.dietary_tags || [],
              });
            });
          });
        });
      }

      setCategories(cats);
      setCategoryIds(nextCategoryIds);
      setMenuId(data.menus?.[0]?.id ?? null);
      setMenuItems(flat);
      if (!cats.includes(selectedCategory)) {
        setSelectedCategory('All');
      }
    } catch (err) {
      console.error('Failed to load menu for venue:', err);
      setError('Unable to load this restaurant menu.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    if (activeVenue?.id) void loadMenuForVenue(activeVenue.id);
  }, [activeVenue?.id]);

  // Run live Hybrid Menu RAG retrieval whenever searchQuery has >= 2 chars
  useEffect(() => {
    const q = debouncedSearch.trim();
    if (!activeVenue?.id || q.length < 2) {
      setRagResults(null);
      setIsRagSearching(false);
      return;
    }

    let cancelled = false;
    setIsRagSearching(true);
    ApiClient.ragSearchMenu(
      activeVenue.id,
      q,
      9,
      selectedCategory !== 'All' ? selectedCategory : undefined
    )
      .then((res) => {
        if (cancelled) return;
        const mapped: MenuItem[] = (res.results || []).map((it: any) => ({
          id: it.id,
          category: it.category || it._category_name || '',
          name: it.name,
          description: it.description || '',
          ai_notes: it.ai_notes || '',
          price: it.base_price,
          is_available: it.is_available !== false,
          allergens: it.allergens || [],
          dietary: it.dietary_tags || [],
          rag_score: typeof it.rag_score === 'number' ? it.rag_score : undefined,
        }));
        setRagResults(mapped);
      })
      .catch(() => {
        if (!cancelled) setRagResults(null);
      })
      .finally(() => {
        if (!cancelled) setIsRagSearching(false);
      });

    return () => {
      cancelled = true;
    };
  }, [activeVenue?.id, debouncedSearch, selectedCategory]);

  const toggleAvailability = async (itemId: string) => {
    if (!activeVenue?.id) return;
    const targetItem = menuItems.find((it) => it.id === itemId);
    if (!targetItem) return;

    const previousState = targetItem.is_available;
    const nextState = !previousState;

    setMenuItems((prev) =>
      prev.map((it) => (it.id === itemId ? { ...it, is_available: nextState } : it))
    );
    if (ragResults) {
      setRagResults((prev) =>
        prev ? prev.map((it) => (it.id === itemId ? { ...it, is_available: nextState } : it)) : null
      );
    }

    try {
      await ApiClient.toggleItemAvailability(activeVenue.id, itemId);
      showToast(
        `"${targetItem.name}" is now ${nextState ? 'Available' : "86'd (Out of stock)"} (RAG index updated).`,
        'success'
      );
    } catch (err) {
      console.error('Failed to toggle availability on backend:', err);
      setMenuItems((prev) =>
        prev.map((it) => (it.id === itemId ? { ...it, is_available: previousState } : it))
      );
      showToast(
        `Server error: Could not update "${targetItem.name}". Reverted to ${previousState ? 'Available' : "86'd"}.`,
        'error'
      );
    }
  };

  const startEditingNote = (item: MenuItem) => {
    setEditingNoteId(item.id);
    setNoteDraft(item.ai_notes || '');
  };

  const saveItemNote = async (item: MenuItem) => {
    if (!activeVenue?.id) return;
    setIsSavingNote(true);
    const trimmedNote = noteDraft.trim();
    try {
      await ApiClient.updateMenuItem(activeVenue.id, item.id, { ai_notes: trimmedNote });
      setMenuItems((prev) =>
        prev.map((it) => (it.id === item.id ? { ...it, ai_notes: trimmedNote } : it))
      );
      if (ragResults) {
        setRagResults((prev) =>
          prev ? prev.map((it) => (it.id === item.id ? { ...it, ai_notes: trimmedNote } : it)) : null
        );
      }
      setEditingNoteId(null);
      showToast(`تم حفظ ملاحظة "${item.name}" وتحديث فهرس الـ RAG فوراً.`, 'success');
    } catch (err) {
      console.error('Failed to save item AI note:', err);
      showToast('تعذر حفظ الملاحظة، يرجى المحاولة مرة أخرى.', 'error');
    } finally {
      setIsSavingNote(false);
    }
  };

  const handleAddDish = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newItemName.trim() || !newItemPrice || !activeVenue?.id) return;

    const cat = newItemCat.trim() || 'Specialties';
    try {
      setError(null);
      let categoryId = categoryIds[cat];
      if (!categoryId) {
        if (!menuId) throw new Error('Create a menu before adding a dish.');
        const category = await ApiClient.createMenuCategory(activeVenue.id, menuId, { name: cat });
        categoryId = category.id;
      }
      await ApiClient.createMenuItem(activeVenue.id, categoryId, {
        name: newItemName.trim(),
        description: newItemDesc.trim() || undefined,
        ai_notes: newItemAiNote.trim() || undefined,
        base_price: Number(newItemPrice),
      });
      await loadMenuForVenue(activeVenue.id);
      setShowAddModal(false);
      setNewItemName('');
      setNewItemPrice('');
      setNewItemDesc('');
      setNewItemAiNote('');
      showToast('تمت إضافة الصنف وملاحظته إلى قاعدة معرفة الـ Menu RAG بنجاح.', 'success');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to add the dish.');
    }
  };

  const displayedItems = useMemo(() => {
    if (ragResults !== null && debouncedSearch.trim().length >= 2) {
      return ragResults;
    }
    const q = debouncedSearch.trim().toLowerCase();
    return menuItems.filter((item) => {
      const matchesCat = selectedCategory === 'All' || item.category === selectedCategory;
      if (!matchesCat) return false;
      if (!q) return true;
      return (
        item.name.toLowerCase().includes(q) ||
        item.description.toLowerCase().includes(q) ||
        (item.ai_notes || '').toLowerCase().includes(q)
      );
    });
  }, [menuItems, ragResults, selectedCategory, debouncedSearch]);

  const total86ed = menuItems.filter((i) => !i.is_available).length;
  const notesCount = menuItems.filter((i) => Boolean(i.ai_notes && i.ai_notes.trim())).length;

  return (
    <AppShell>
      <div className="space-y-6 max-w-7xl mx-auto">
        {error && <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}
        {/* Header Banner */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-xl font-bold text-white tracking-tight">Menu RAG & 86&apos;ing Controller</h2>
              <span className="text-xs px-2.5 py-0.5 rounded-full bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 font-semibold flex items-center gap-1">
                <Store className="h-3 w-3" />
                <span>{activeVenue?.name || 'Loading'}</span>
              </span>
              <span className="text-xs px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-semibold flex items-center gap-1">
                <Sparkles className="h-3 w-3" />
                <span>Hybrid RAG Active ({notesCount}/{menuItems.length} Notes Indexed)</span>
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Add per-item AI notes (portions, prep details, combos) and toggle live availability. Changes re-index in the Voice RAG engine immediately.
            </p>
          </div>

          <div className="flex items-center gap-3">
            {total86ed > 0 && (
              <div className="px-3 py-1.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-400 text-xs font-medium flex items-center gap-2">
                <AlertCircle className="h-4 w-4" />
                <span>{total86ed} 86&apos;d (Out of Stock)</span>
              </div>
            )}

            <button
              onClick={() => setShowAddModal(true)}
              className="px-3.5 py-2 rounded-xl bg-gradient-to-r from-emerald-600 to-indigo-600 hover:from-emerald-500 hover:to-indigo-500 text-white text-xs font-bold transition flex items-center gap-1.5 shadow-lg shadow-emerald-500/20"
            >
              <Plus className="h-4 w-4" />
              <span>Add Dish + Note</span>
            </button>
          </div>
        </div>

        {/* Category Filter & Semantic RAG Search Bar */}
        <div className="glass-card p-4 flex flex-col md:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-2 overflow-x-auto w-full md:w-auto">
            {categories.map((cat) => (
              <button
                key={cat}
                onClick={() => setSelectedCategory(cat)}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition whitespace-nowrap ${
                  selectedCategory === cat
                    ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/30'
                    : 'bg-white/5 text-slate-400 hover:text-white hover:bg-white/10'
                }`}
              >
                {cat}
              </button>
            ))}
          </div>

          <div className="relative w-full md:w-96">
            <Search className="h-4 w-4 text-indigo-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="بحث دلالي بالـ RAG (مثال: وجبة تكفي ٤ أفراد، تحلية ساخنة...)"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="input-dark pl-9 pr-16 py-1.5 text-xs w-full"
            />
            {searchQuery && (
              <button
                onClick={() => setSearchQuery('')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>

        {ragResults !== null && debouncedSearch.trim().length >= 2 && (
          <div className="flex items-center justify-between px-3.5 py-2 rounded-xl bg-indigo-500/10 border border-indigo-500/25 text-xs text-indigo-200">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-indigo-400" />
              <span>
                نتائج الاسترجاع الدلالي الهجين (Vector + BM25 RAG) لعبارة: <strong>«{debouncedSearch}»</strong>
              </span>
            </div>
            <span className="text-[11px] font-mono text-indigo-300">
              {isRagSearching ? 'Searching...' : `Top ${displayedItems.length} chunks`}
            </span>
          </div>
        )}

        {/* Menu Items Grid */}
        {isLoading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {Array.from({ length: 6 }).map((_, i) => (
              <MenuItemSkeleton key={i} />
            ))}
          </div>
        ) : displayedItems.length === 0 ? (
          <div className="glass-card p-12 text-center text-slate-400 text-xs space-y-2">
            <UtensilsCrossed className="h-8 w-8 mx-auto text-slate-500" />
            <div className="font-semibold text-white">No matching menu items found</div>
            <p>Try another query or click &quot;Add Dish + Note&quot; above.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {displayedItems.map((item) => {
              const isEditingThis = editingNoteId === item.id;
              return (
                <div
                  key={item.id}
                  className={`glass-card p-5 transition-all flex flex-col justify-between border ${
                    item.is_available
                      ? 'border-white/10 hover:border-indigo-500/30'
                      : 'border-rose-500/30 bg-rose-950/10'
                  }`}
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="text-[10px] uppercase font-bold text-indigo-400 tracking-wider">
                            {item.category}
                          </span>
                          {typeof item.rag_score === 'number' && (
                            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-200 border border-indigo-500/30">
                              RAG {Math.round(item.rag_score * 100)}%
                            </span>
                          )}
                        </div>
                        <h3 className="text-sm font-bold text-white mt-0.5">{item.name}</h3>
                      </div>
                      <span className="font-mono font-bold text-emerald-400 text-sm shrink-0">
                        {formatEGP(item.price)}
                      </span>
                    </div>

                    {item.description && (
                      <p className="text-xs text-slate-400 mt-2 line-clamp-2">{item.description}</p>
                    )}

                    {/* Per-Item AI RAG Note Box */}
                    <div className="mt-3 rounded-xl bg-indigo-950/35 border border-indigo-500/20 p-2.5">
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <span className="text-[11px] font-semibold text-indigo-300 flex items-center gap-1">
                          <FileText className="h-3 w-3" />
                          <span>ملاحظة الـ AI (RAG Note)</span>
                        </span>
                        {!isEditingThis && (
                          <button
                            onClick={() => startEditingNote(item)}
                            className="text-[11px] text-slate-300 hover:text-white flex items-center gap-1 px-1.5 py-0.5 rounded bg-white/5 hover:bg-white/10 transition"
                          >
                            <Pencil className="h-2.5 w-2.5" />
                            <span>{item.ai_notes ? 'تعديل' : 'إضافة ملاحظة'}</span>
                          </button>
                        )}
                      </div>

                      {isEditingThis ? (
                        <div className="space-y-2 mt-1.5" dir="rtl">
                          <textarea
                            rows={2}
                            value={noteDraft}
                            onChange={(e) => setNoteDraft(e.target.value)}
                            placeholder="مثال: يكفي ٣ أفراد، يُقدم مع ثومية ومخلل مجاناً..."
                            className="input-dark w-full text-xs py-1.5 px-2.5"
                          />
                          <div className="flex items-center justify-end gap-1.5">
                            <button
                              type="button"
                              onClick={() => setEditingNoteId(null)}
                              disabled={isSavingNote}
                              className="px-2.5 py-1 rounded-lg text-[11px] text-slate-400 hover:text-white bg-white/5"
                            >
                              إلغاء
                            </button>
                            <button
                              type="button"
                              onClick={() => void saveItemNote(item)}
                              disabled={isSavingNote}
                              className="px-2.5 py-1 rounded-lg text-[11px] font-bold bg-indigo-600 hover:bg-indigo-500 text-white flex items-center gap-1"
                            >
                              <Check className="h-3 w-3" />
                              <span>{isSavingNote ? 'جاري الحفظ...' : 'حفظ في الـ RAG'}</span>
                            </button>
                          </div>
                        </div>
                      ) : item.ai_notes ? (
                        <p className="text-xs text-indigo-100/90 leading-relaxed" dir="rtl">
                          {item.ai_notes}
                        </p>
                      ) : (
                        <p className="text-[11px] text-slate-500 italic">
                          لا توجد ملاحظة مخصصة بعد — اضغط «إضافة ملاحظة» لتزويد المساعد الصوتي بتفاصيل إضافية.
                        </p>
                      )}
                    </div>

                    {/* Tags */}
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {item.allergens &&
                        item.allergens.map((a) => (
                          <span
                            key={a}
                            className="text-[10px] px-2 py-0.5 rounded bg-white/5 text-slate-400 border border-white/5"
                          >
                            Allergen: {a}
                          </span>
                        ))}
                      {item.dietary &&
                        item.dietary.map((d) => (
                          <span
                            key={d}
                            className="text-[10px] px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-300 border border-emerald-500/20"
                          >
                            {d}
                          </span>
                        ))}
                    </div>
                  </div>

                  {/* Availability Toggle Button */}
                  <div className="pt-4 mt-4 border-t border-white/5 flex items-center justify-between">
                    <span className="text-xs text-slate-400">Stock Status:</span>
                    <button
                      onClick={() => toggleAvailability(item.id)}
                      className={`px-3 py-1.5 rounded-xl text-xs font-bold transition flex items-center gap-1.5 ${
                        item.is_available
                          ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 hover:bg-rose-500/20 hover:text-rose-300 hover:border-rose-500/30'
                          : 'bg-rose-500/20 text-rose-300 border border-rose-500/30 hover:bg-emerald-500/20 hover:text-emerald-300 hover:border-emerald-500/30'
                      }`}
                    >
                      {item.is_available ? (
                        <>
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          <span>Available</span>
                        </>
                      ) : (
                        <>
                          <XCircle className="h-3.5 w-3.5" />
                          <span>86&apos;d (Out of Stock)</span>
                        </>
                      )}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* ── Add Dish Modal ── */}
        {showAddModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-md">
            <div className="relative w-full max-w-md rounded-3xl bg-[#131522] border border-white/10 p-6 shadow-2xl space-y-4">
              <button
                onClick={() => setShowAddModal(false)}
                className="absolute top-4 right-4 p-1 rounded-full text-slate-400 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>

              <div className="flex items-center gap-2.5 pb-2 border-b border-white/10">
                <UtensilsCrossed className="h-5 w-5 text-indigo-400" />
                <h3 className="text-sm font-bold text-white">Add Dish to {activeVenue?.name}</h3>
              </div>

              <form onSubmit={handleAddDish} className="space-y-3">
                <div>
                  <label className="text-xs font-semibold text-slate-300">Dish Name *</label>
                  <input
                    type="text"
                    required
                    placeholder="مثال: وجبة شاورما عربي سوبر"
                    value={newItemName}
                    onChange={(e) => setNewItemName(e.target.value)}
                    className="input-dark w-full mt-1 text-xs"
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs font-semibold text-slate-300">Category</label>
                    <input
                      type="text"
                      placeholder="مثال: شاورما فراخ"
                      value={newItemCat}
                      onChange={(e) => setNewItemCat(e.target.value)}
                      className="input-dark w-full mt-1 text-xs"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-semibold text-slate-300">السعر (جنيه) *</label>
                    <input
                      type="number"
                      step="1"
                      required
                      placeholder="150"
                      value={newItemPrice}
                      onChange={(e) => setNewItemPrice(e.target.value)}
                      className="input-dark w-full mt-1 text-xs font-mono"
                    />
                  </div>
                </div>

                <div>
                  <label className="text-xs font-semibold text-slate-300">Description / Ingredients</label>
                  <textarea
                    rows={2}
                    placeholder="المكونات الأساسية للصنف..."
                    value={newItemDesc}
                    onChange={(e) => setNewItemDesc(e.target.value)}
                    className="input-dark w-full mt-1 text-xs"
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-indigo-300 flex items-center gap-1">
                    <Sparkles className="h-3.5 w-3.5" />
                    <span>ملاحظة الصنف للمساعد الذكي (AI RAG Note)</span>
                  </label>
                  <textarea
                    rows={2}
                    dir="rtl"
                    placeholder="مثال: يكفي فردين، يُقدم مع بطاطس وعلبة ثومية مجاناً، يُحضر خلال ١٠ دقائق..."
                    value={newItemAiNote}
                    onChange={(e) => setNewItemAiNote(e.target.value)}
                    className="input-dark w-full mt-1 text-xs border-indigo-500/30"
                  />
                </div>

                <div className="flex items-center justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setShowAddModal(false)}
                    className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-400 hover:text-white"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="px-5 py-2 rounded-xl bg-gradient-to-r from-emerald-600 to-indigo-600 hover:from-emerald-500 hover:to-indigo-500 text-white text-xs font-bold transition shadow-lg shadow-emerald-500/20"
                  >
                    Add Dish & Index in RAG
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* Toast Notification */}
        {toast && (
          <div
            className={`fixed bottom-6 right-6 z-50 flex items-center gap-2.5 px-4 py-3 rounded-2xl shadow-2xl border text-xs font-semibold backdrop-blur-xl transition-all animate-fadeIn ${
              toast.type === 'error'
                ? 'bg-rose-950/90 border-rose-500/40 text-rose-200 shadow-rose-950/50'
                : 'bg-emerald-950/90 border-emerald-500/40 text-emerald-200 shadow-emerald-950/50'
            }`}
          >
            {toast.type === 'error' ? (
              <AlertCircle className="h-4 w-4 text-rose-400 shrink-0" />
            ) : (
              <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0" />
            )}
            <span>{toast.message}</span>
            <button onClick={() => setToast(null)} className="ml-2 text-slate-400 hover:text-white">
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </div>
    </AppShell>
  );
}
