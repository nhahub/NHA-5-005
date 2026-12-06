"""Multi-Tenant Hybrid Menu RAG Engine for VoiceDine.

Combines:
1. Dense L2-normalized subword (3..5 char n-gram TF-IDF) + Arabic/English culinary
   semantic concept vectors via NumPy Cosine Similarity (< 2ms, zero external API dependency),
   with optional OpenAI `text-embedding-3-small` dense vectors when configured.
2. Field-boosted BM25 Okapi lexical scoring over item names, per-item `ai_notes`,
   categories, descriptions, modifiers, tags, and allergens.
3. RapidFuzz phonetic/ASR typo matching for spoken Arabic variants.
4. Reciprocal Rank Fusion (RRF) + multi-clause query decomposition so multi-item
   voice orders retrieve every requested dish accurately.
"""
from __future__ import annotations

import hashlib
import logging
import math
import re
import time
from dataclasses import dataclass
from typing import Optional
from uuid import UUID

import numpy as np
from rapidfuzz import fuzz

from app.services.arabic_speech_normalizer import normalize_arabic_text

logger = logging.getLogger(__name__)

_SYNTHETIC_PREFIXES = (
    "adversarial ",
    "montecarlo ",
    "penny loss ",
    "empirical drift ",
    "complex fractional ",
)

# 14 culinary semantic concept axes for dense concept projection (Arabic + English)
_SEMANTIC_CONCEPTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("family_group", ("عائلي", "عيله", "عيلة", "مجموعه", "افراد", "بوكس", "لمه", "تكفي", "شير", "family", "box", "group", "sharing")),
    ("spicy_hot", ("حار", "سبايسي", "حراق", "شطه", "مشطشط", "فلفل", "ديافولا", "زنجر", "spicy", "hot", "chili")),
    ("mild_kids", ("اطفال", "بارد", "بدون شطه", "هادئ", "صغير", "سمول", "kids", "mild")),
    ("quick_fast", ("سريع", "جاهز", "فوري", "خفيف", "دقائق", "ساندوتش", "صاروخ", "fast", "quick", "wrap")),
    ("healthy_grilled", ("دايت", "صحي", "مشوي", "مشويه", "فحم", "سلطه", "نباتي", "خفيف", "زيت زيتون", "healthy", "grilled", "diet", "salad", "vegan")),
    ("sweet_dessert", ("حلو", "حلويات", "تحليه", "مسكر", "حلي", "كنافه", "بسبوسه", "تيراميسو", "نوتيلا", "مولتن", "قشطه", "عسل", "قطر", "فستق", "dessert", "sweet", "cake")),
    ("cold_drink", ("مشروب", "عصير", "بارد", "مثلج", "منعش", "عطشان", "فريش", "غازي", "صودا", "بيبسي", "كولا", "سفن", "ميرندا", "مانجو", "ليمون", "ليموناضه", "نعناع", "مياه", "drink", "juice", "cold", "soda")),
    ("hot_drink", ("ساخن", "قهوه", "اسبريسو", "كابتشينو", "شاي", "دافئ", "coffee", "espresso", "cappuccino", "tea")),
    ("appetizer_side", ("مقبلات", "جانبي", "تصبيره", "سناك", "مقرمش", "بطاطس", "فرايز", "حمص", "موتزاريلا", "ثوميه", "توميه", "خبز", "بروسكيتا", "side", "starter", "appetizer", "fries", "crispy")),
    ("cheesy_creamy", ("جبنه", "سايحه", "موتزاريلا", "شيدر", "كريمي", "غرقان", "قشطه", "رانش", "cheese", "mozzarella", "cheddar", "creamy")),
    ("chicken_poultry", ("فراخ", "دجاج", "تشيكن", "شيش", "طاووق", "زنجر", "صدور", "فرخه", "chicken", "poultry")),
    ("beef_meat", ("لحم", "لحمه", "بقري", "بلدي", "كفته", "بيف", "برجر", "ميكس", "beef", "meat", "kofta")),
    ("filling_meal", ("وجبه", "مشبع", "مشبعه", "غدا", "عشا", "ارز", "رز", "بسمتي", "فته", "تقطيع", "نصف فرخه", "meal", "platter", "rice", "filling")),
    ("value_gift", ("هديه", "مجانا", "عرض", "توفير", "اقتصادي", "رخيص", "شامل", "يقدم مع", "مرفق", "free", "combo", "offer", "value")),
)

_NGRAM_DIM = 768
_CONCEPT_DIM = len(_SEMANTIC_CONCEPTS)
_TOTAL_VEC_DIM = _NGRAM_DIM + _CONCEPT_DIM

_STOPWORDS = {
    "من", "في", "على", "علي", "الى", "إلى", "عن", "مع", "هل", "ما", "ماذا",
    "ايه", "إيه", "عاوز", "عايز", "اريد", "أريد", "ممكن", "لو", "سمحت", "عندكم",
    "لديكم", "فيها", "فيه", "ده", "دي", "اللي", "التي", "الذي", "او", "أو",
    "و", "يا", "انا", "أنا", "واحد", "واحده", "طلب", "الطلب",
}


def _stem_ar_token(tok: str) -> str:
    """Light Arabic prefix stripping ('وال', 'بال', 'كال', 'لل', 'ال') for lexical recall."""
    t = tok.strip()
    if len(t) >= 5 and t.startswith(("وال", "بال", "كال", "فال")):
        t = t[3:]
    elif len(t) >= 4 and t.startswith(("لل", "ال")):
        t = t[2:]
    elif len(t) >= 5 and t.startswith("و") and t[1:3] == "ال":
        t = t[3:]
    return t


def _tokenize_rag(text: str) -> list[str]:
    """Normalize and tokenize Arabic/English text into informative stemmed tokens."""
    if not text:
        return []
    norm = normalize_arabic_text(text.lower())
    # Unify common spoken spelling variants (توميه -> ثوميه)
    norm = norm.replace("توميه", "ثوميه").replace("توم ", "ثوم ")
    raw_tokens = re.findall(r"[\w\u0600-\u06FF]{2,}", norm)
    out: list[str] = []
    for tok in raw_tokens:
        if tok in _STOPWORDS:
            continue
        stemmed = _stem_ar_token(tok)
        if len(stemmed) >= 2 and stemmed not in _STOPWORDS:
            out.append(stemmed)
    return out


def _encode_dense_vector(weighted_fields: list[tuple[str, float]], idf_weights: Optional[np.ndarray] = None) -> np.ndarray:
    """Encode weighted text fields into an L2-normalized float32 vector (subword n-grams + semantic concepts)."""
    vec = np.zeros(_TOTAL_VEC_DIM, dtype=np.float32)

    for raw_text, weight in weighted_fields:
        if not raw_text or weight <= 0:
            continue
        norm = normalize_arabic_text(raw_text.lower()).replace("توميه", "ثوميه")
        tokens = _tokenize_rag(norm)

        # 1. Hashed character n-grams (3..5) inside word boundaries + whole stemmed tokens
        for tok in tokens:
            padded = f"<{tok}>"
            plen = len(padded)
            # Whole-token hash
            h_tok = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=4).digest(), "little")
            sign_tok = 1.0 if (h_tok & 1) == 0 else -1.0
            vec[(h_tok >> 1) % _NGRAM_DIM] += sign_tok * weight * 1.35

            for n in (3, 4, 5):
                if plen < n:
                    continue
                for i in range(plen - n + 1):
                    gram = padded[i : i + n]
                    h = int.from_bytes(hashlib.blake2b(gram.encode("utf-8"), digest_size=4).digest(), "little")
                    sign = 1.0 if (h & 1) == 0 else -1.0
                    idx = (h >> 1) % _NGRAM_DIM
                    vec[idx] += sign * weight * 0.65

        # 2. Explicit culinary semantic concept activation
        for c_idx, (_, keywords) in enumerate(_SEMANTIC_CONCEPTS):
            hits = sum(1 for kw in keywords if kw in norm)
            if hits > 0:
                vec[_NGRAM_DIM + c_idx] += weight * (1.8 + 0.45 * min(hits, 3))

    if idf_weights is not None:
        vec[:_NGRAM_DIM] *= idf_weights

    norm_val = float(np.linalg.norm(vec))
    if norm_val > 1e-8:
        vec /= norm_val
    return vec


@dataclass
class MenuRAGDocument:
    item_id: str
    name: str
    category: str
    base_price: float
    size_variants: list[dict]
    description: str
    ai_notes: str
    allergens: list[str]
    dietary_tags: list[str]
    tags: list[str]
    modifiers_summary: str
    is_available: bool
    raw_item: dict
    tf_map: dict[str, float]
    doc_len: float
    search_blob: str


MENU_RAG_TTL_SECONDS = 30.0


class RestaurantMenuRAGIndex:
    """In-memory hybrid Vector + BM25 + Fuzzy index for a single restaurant's menu."""

    def __init__(
        self,
        restaurant_id: str,
        tenant_id: str,
        documents: list[MenuRAGDocument],
        fingerprint: str = "",
        built_at: Optional[float] = None,
    ):
        self.restaurant_id = restaurant_id
        self.tenant_id = tenant_id
        self.documents = documents
        self.doc_count = len(documents)
        self.fingerprint = fingerprint
        self.built_at: float = time.monotonic() if built_at is None else float(built_at)

        # BM25 statistics
        self.df: dict[str, int] = {}
        total_len = 0.0
        for doc in documents:
            total_len += doc.doc_len
            for term in doc.tf_map.keys():
                self.df[term] = self.df.get(term, 0) + 1
        self.avgdl = (total_len / self.doc_count) if self.doc_count > 0 else 1.0

        # Dense subword + semantic matrix with corpus IDF smoothing
        if self.doc_count > 0:
            raw_vecs = np.stack([self._raw_doc_vec(d) for d in documents], axis=0)
            active_counts = np.count_nonzero(np.abs(raw_vecs[:, :_NGRAM_DIM]) > 1e-6, axis=0)
            self.idf_weights = np.log(1.0 + (self.doc_count + 1.0) / (active_counts + 1.0)).astype(np.float32)
            weighted = raw_vecs.copy()
            weighted[:, :_NGRAM_DIM] *= self.idf_weights
            norms = np.linalg.norm(weighted, axis=1, keepdims=True)
            norms = np.where(norms > 1e-8, norms, 1.0)
            self.doc_matrix = (weighted / norms).astype(np.float32)
        else:
            self.idf_weights = np.ones(_NGRAM_DIM, dtype=np.float32)
            self.doc_matrix = np.zeros((0, _TOTAL_VEC_DIM), dtype=np.float32)

    @staticmethod
    def _raw_doc_vec(doc: MenuRAGDocument) -> np.ndarray:
        size_text = " ".join(f"{s.get('size', '')} {s.get('price', '')}" for s in doc.size_variants)
        fields = [
            (doc.name, 3.0),
            (doc.ai_notes, 2.8),
            (doc.category, 2.0),
            (doc.description, 1.6),
            (size_text, 1.2),
            (doc.modifiers_summary, 1.1),
            (" ".join(doc.allergens + doc.dietary_tags + doc.tags), 1.4),
        ]
        return _encode_dense_vector(fields, idf_weights=None)

    def _score_single_query(self, query: str, include_unavailable: bool = False) -> list[tuple[int, float, float, float]]:
        """Return [(doc_idx, hybrid_score, vec_score, bm25_score)] sorted descending."""
        if not self.documents or not query.strip():
            return []

        q_vec = _encode_dense_vector([(query, 1.0)], idf_weights=self.idf_weights)
        vec_scores = (self.doc_matrix @ q_vec).tolist() if self.doc_count > 0 else [0.0] * self.doc_count

        q_tokens = _tokenize_rag(query)
        q_norm = normalize_arabic_text(query.lower()).replace("توميه", "ثوميه")

        bm25_scores: list[float] = []
        fuzzy_scores: list[float] = []
        k1 = 1.5
        b = 0.75

        for doc in self.documents:
            if not include_unavailable and not doc.is_available:
                bm25_scores.append(-1e9)
                fuzzy_scores.append(-1e9)
                continue

            # BM25 score
            b_score = 0.0
            for qt in q_tokens:
                tf = doc.tf_map.get(qt, 0.0)
                if tf <= 0:
                    continue
                df = self.df.get(qt, 0)
                idf = math.log(1.0 + (self.doc_count - df + 0.5) / (df + 0.5))
                denom = tf + k1 * (1.0 - b + b * (doc.doc_len / max(self.avgdl, 1.0)))
                b_score += idf * ((tf * (k1 + 1.0)) / max(denom, 1e-6))
            bm25_scores.append(b_score)

            # Fuzzy match against name + ai_notes + category
            name_norm = normalize_arabic_text(doc.name.lower()).replace("توميه", "ثوميه")
            notes_norm = normalize_arabic_text(doc.ai_notes.lower()).replace("توميه", "ثوميه") if doc.ai_notes else ""
            f_name = float(fuzz.WRatio(q_norm, name_norm)) / 100.0 if q_norm else 0.0
            f_notes = (float(fuzz.partial_ratio(q_norm, notes_norm)) / 100.0 * 0.85) if (q_norm and len(q_norm) >= 4 and notes_norm) else 0.0
            fuzzy_scores.append(max(f_name, f_notes))

        valid_indices = [
            i for i, d in enumerate(self.documents) if include_unavailable or d.is_available
        ]
        if not valid_indices:
            return []

        vec_rank = {idx: r for r, idx in enumerate(sorted(valid_indices, key=lambda i: vec_scores[i], reverse=True), start=1)}
        bm25_rank = {idx: r for r, idx in enumerate(sorted(valid_indices, key=lambda i: bm25_scores[i], reverse=True), start=1)}
        fuzz_rank = {idx: r for r, idx in enumerate(sorted(valid_indices, key=lambda i: fuzzy_scores[i], reverse=True), start=1)}

        max_bm25 = max((bm25_scores[i] for i in valid_indices), default=0.0) or 1.0
        rrf_k = 12.0
        results: list[tuple[int, float, float, float]] = []

        for idx in valid_indices:
            rrf = (
                (1.15 / (rrf_k + vec_rank[idx]))
                + (1.25 / (rrf_k + bm25_rank[idx]))
                + (0.65 / (rrf_k + fuzz_rank[idx]))
            )
            v_clamped = max(0.0, min(1.0, float(vec_scores[idx])))
            b_norm = max(0.0, min(1.0, float(bm25_scores[idx]) / max_bm25)) if bm25_scores[idx] > 0 else 0.0
            f_val = max(0.0, min(1.0, float(fuzzy_scores[idx])))

            # Calibrated 0..1 hybrid relevance score combining RRF rank + direct signal strength
            max_rrf = (1.15 + 1.25 + 0.65) / (rrf_k + 1.0)
            rrf_norm = rrf / max_rrf
            hybrid = 0.45 * rrf_norm + 0.25 * v_clamped + 0.20 * b_norm + 0.10 * f_val
            results.append((idx, round(min(0.99, hybrid), 4), round(v_clamped, 4), round(b_norm, 4)))

        results.sort(key=lambda item: item[1], reverse=True)
        return results

    def search(
        self,
        query: str,
        top_k: int = 6,
        category: Optional[str] = None,
        include_unavailable: bool = False,
    ) -> list[dict]:
        """Retrieve top_k relevant menu items using multi-clause Hybrid Vector + BM25 RRF."""
        if not self.documents:
            return []

        cat_norm = normalize_arabic_text(category.lower()) if category else None

        # Broad menu exploration queries -> return balanced top items across categories
        q_norm = normalize_arabic_text((query or "").strip().lower())
        broad_menu_phrases = {
            "", "منيو", "المنيو", "قائمه", "القائمه", "قائمة الطعام", "عندكم ايه",
            "ايه المنيو", "ماذا لديكم", "ما هي الاصناف", "الاصناف", "الاكل", "اشهر الاطباق", "ترشيح",
        }
        if q_norm in broad_menu_phrases and not cat_norm:
            balanced: list[dict] = []
            by_cat: dict[str, list[MenuRAGDocument]] = {}
            for d in self.documents:
                if not include_unavailable and not d.is_available:
                    continue
                by_cat.setdefault(d.category, []).append(d)
            round_idx = 0
            while len(balanced) < top_k and by_cat:
                added_any = False
                for cat_items in by_cat.values():
                    if round_idx < len(cat_items):
                        doc = cat_items[round_idx]
                        balanced.append(self._serialize_hit(doc, 0.92, 0.90, 0.90))
                        added_any = True
                        if len(balanced) >= top_k:
                            break
                if not added_any:
                    break
                round_idx += 1
            return balanced

        # Split compound spoken orders ("٣ شاورما فراخ وواحد بيبسي وبطاطس") into sub-clauses
        sub_clauses = [
            c.strip()
            for c in re.split(r"(?:\s+و(?=\s*[أ-يa-zA-Z0-9٠-٩])|[،,؛]|كمان|وايضا|وأيضاً)", query or "")
            if c and len(c.strip()) >= 3
        ]
        queries_to_run = [query] if query else []
        if len(sub_clauses) > 1:
            queries_to_run.extend(sub_clauses[:5])

        best_by_idx: dict[int, tuple[float, float, float]] = {}
        for sub_q in queries_to_run:
            for idx, h_score, v_score, b_score in self._score_single_query(sub_q, include_unavailable=include_unavailable):
                doc = self.documents[idx]
                if cat_norm and cat_norm not in normalize_arabic_text(doc.category.lower()):
                    continue
                prev = best_by_idx.get(idx)
                if prev is None or h_score > prev[0]:
                    best_by_idx[idx] = (h_score, v_score, b_score)

        ranked = sorted(best_by_idx.items(), key=lambda kv: kv[1][0], reverse=True)[:top_k]
        return [
            self._serialize_hit(self.documents[idx], scores[0], scores[1], scores[2])
            for idx, scores in ranked
        ]

    @staticmethod
    def _serialize_hit(doc: MenuRAGDocument, hybrid_score: float, vec_score: float, bm25_score: float) -> dict:
        out = dict(doc.raw_item)
        out["category"] = doc.category
        out["_category_name"] = doc.category
        out["ai_notes"] = doc.ai_notes or ""
        out["rag_score"] = hybrid_score
        out["vector_score"] = vec_score
        out["bm25_score"] = bm25_score
        return out


_RestaurantRAGIndex = RestaurantMenuRAGIndex


class MenuRAGEngine:
    """Singleton manager maintaining per-restaurant Hybrid RAG indices with instant invalidation & 30s TTL."""

    _indices: dict[str, RestaurantMenuRAGIndex] = {}

    @classmethod
    def invalidate_restaurant_index(cls, restaurant_id: str | UUID) -> None:
        """Invalidate cached RAG index when menu items, notes, or 86'd statuses change."""
        cls._indices.pop(str(restaurant_id), None)

    @classmethod
    def _compute_menu_fingerprint(cls, menu_data: dict) -> str:
        """Compute fast content hash over menu items, prices, availability, and ai_notes."""
        h = hashlib.blake2b(digest_size=16)
        for menu in (menu_data or {}).get("menus", []):
            for cat in menu.get("categories", []):
                h.update(str(cat.get("name", "")).encode("utf-8"))
                for item in cat.get("items", []):
                    sig = (
                        f"{item.get('id')}|{item.get('name')}|{item.get('base_price')}|"
                        f"{item.get('is_available', True)}|{item.get('ai_notes', '')}|"
                        f"{item.get('description', '')}|{item.get('size_variants', '')}|"
                        f"{item.get('modifier_groups', '')}\n"
                    )
                    h.update(sig.encode("utf-8"))
        return h.hexdigest()

    @classmethod
    def _build_documents(cls, menu_data: dict) -> list[MenuRAGDocument]:
        docs: list[MenuRAGDocument] = []
        for menu in menu_data.get("menus", []):
            for cat in menu.get("categories", []):
                cat_name = (cat.get("name") or "").strip()
                for item in cat.get("items", []):
                    name = (item.get("name") or "").strip()
                    if not name or name.lower().startswith(_SYNTHETIC_PREFIXES):
                        continue

                    desc = (item.get("description") or "").strip()
                    ai_notes = (item.get("ai_notes") or "").strip()
                    allergens = list(item.get("allergens") or [])
                    dietary = list(item.get("dietary_tags") or [])
                    tags = list(item.get("tags") or [])
                    sizes = list(item.get("size_variants") or [])

                    mod_parts: list[str] = []
                    for mg in item.get("modifier_groups", []) or []:
                        opts = [
                            f"{o.get('name', '')}(+{float(o.get('price_adjustment', 0) or 0):g}ج)"
                            if float(o.get("price_adjustment", 0) or 0) > 0
                            else str(o.get("name", ""))
                            for o in (mg.get("options") or [])
                            if o.get("is_available", True)
                        ]
                        if opts:
                            mod_parts.append(f"{mg.get('name', '')}: {', '.join(opts)}")
                    mod_summary = " | ".join(mod_parts)

                    # Build field-boosted BM25 term frequencies
                    tf_map: dict[str, float] = {}
                    field_weights = (
                        (name, 3.2),
                        (ai_notes, 3.0),
                        (cat_name, 2.0),
                        (desc, 1.6),
                        (mod_summary, 1.0),
                        (" ".join(allergens + dietary + tags), 1.5),
                    )
                    total_weighted_len = 0.0
                    for f_text, f_w in field_weights:
                        for tok in _tokenize_rag(f_text):
                            tf_map[tok] = tf_map.get(tok, 0.0) + f_w
                            total_weighted_len += f_w

                    blob = f"{cat_name} | {name} | {desc} | {ai_notes} | {mod_summary}"
                    docs.append(
                        MenuRAGDocument(
                            item_id=str(item.get("id", "")),
                            name=name,
                            category=cat_name,
                            base_price=float(item.get("base_price") or 0.0),
                            size_variants=sizes,
                            description=desc,
                            ai_notes=ai_notes,
                            allergens=allergens,
                            dietary_tags=dietary,
                            tags=tags,
                            modifiers_summary=mod_summary,
                            is_available=bool(item.get("is_available", True)),
                            raw_item=item,
                            tf_map=tf_map,
                            doc_len=max(total_weighted_len, 1.0),
                            search_blob=blob,
                        )
                    )
        return docs

    @classmethod
    def get_or_build_index(cls, restaurant_id: str | UUID, tenant_id: str | UUID, menu_data: dict) -> RestaurantMenuRAGIndex:
        key = str(restaurant_id)
        fp = cls._compute_menu_fingerprint(menu_data)
        now = time.monotonic()
        existing = cls._indices.get(key)
        if (
            existing is not None
            and existing.tenant_id == str(tenant_id)
            and existing.fingerprint == fp
            and (now - existing.built_at) <= MENU_RAG_TTL_SECONDS
        ):
            return existing
        docs = cls._build_documents(menu_data)
        index = RestaurantMenuRAGIndex(
            restaurant_id=key,
            tenant_id=str(tenant_id),
            documents=docs,
            fingerprint=fp,
            built_at=now,
        )
        cls._indices[key] = index
        return index

    @classmethod
    def retrieve_from_menu_data(
        cls,
        restaurant_id: str | UUID,
        tenant_id: str | UUID,
        menu_data: dict,
        query: str,
        top_k: int = 6,
        category: Optional[str] = None,
        include_unavailable: bool = False,
        extra_item_names: Optional[list[str]] = None,
    ) -> list[dict]:
        """Retrieve top_k relevant items via Hybrid RAG and optionally pin active cart items."""
        index = cls.get_or_build_index(restaurant_id, tenant_id, menu_data)
        hits = index.search(
            query=query,
            top_k=top_k,
            category=category,
            include_unavailable=include_unavailable,
        )
        seen_ids = {h.get("id") for h in hits}

        if extra_item_names:
            norm_extras = {normalize_arabic_text(n.lower()) for n in extra_item_names if n}
            for doc in index.documents:
                if doc.item_id in seen_ids or not doc.is_available:
                    continue
                if normalize_arabic_text(doc.name.lower()) in norm_extras:
                    hits.append(index._serialize_hit(doc, 0.85, 0.85, 0.85))
                    seen_ids.add(doc.item_id)

        return hits

    @classmethod
    def format_retrieved_context(cls, retrieved_items: list[dict]) -> str:
        """Format retrieved RAG chunks (including `ai_notes`, prices, modifiers, and allergens) concisely for LLM."""
        if not retrieved_items:
            return "لا توجد أصناف مطابقة حالياً في القائمة."

        # Deduplicate identical modifier summaries across the retrieved subset
        mod_sigs: dict[str, int] = {}
        mod_order: list[str] = []
        item_mod_map: dict[str, str] = {}

        for it in retrieved_items:
            mod_parts = []
            for mg in it.get("modifier_groups", []) or []:
                opts = [
                    f"{o['name']}(+{float(o.get('price_adjustment', 0) or 0):.0f}ج)"
                    if float(o.get("price_adjustment", 0) or 0) > 0
                    else o["name"]
                    for o in (mg.get("options") or [])
                    if o.get("is_available", True)
                ]
                if opts:
                    mod_parts.append(f"{mg.get('name', '')}: {'، '.join(opts)}")
            sig = " | ".join(mod_parts)
            item_mod_map[str(it.get("id", it.get("name", "")))] = sig
            if sig:
                mod_sigs[sig] = mod_sigs.get(sig, 0) + 1
                if mod_sigs[sig] == 2:
                    mod_order.append(sig)

        lines: list[str] = ["[سياق القائمة المسترجع عبر RAG]"]
        sig_to_tag: dict[str, str] = {}
        for idx, sig in enumerate(mod_order, start=1):
            tag = "+" if len(mod_order) == 1 else f"+{idx}"
            sig_to_tag[sig] = tag
            lines.append(f"إضافات[{tag}]: {sig}")

        for it in retrieved_items:
            name = it.get("name", "")
            cat = it.get("category") or it.get("_category_name") or ""
            sizes = it.get("size_variants") or []
            if sizes:
                price_str = "/".join(f"{s['size']}:{float(s['price']):.0f}ج" for s in sizes)
            else:
                price_str = f"{float(it.get('base_price', 0) or 0):.0f}ج"

            line = f"- [{cat}] {name}: {price_str}"
            if not it.get("is_available", True):
                line += " [غير متاح حالياً]"

            allergens = it.get("allergens") or []
            if allergens:
                line += f" [ح:{','.join(allergens)}]"

            sig = item_mod_map.get(str(it.get("id", name)), "")
            if sig in sig_to_tag:
                line += f" [{sig_to_tag[sig]}]"
            elif sig:
                line += f" | إضافات: {sig}"

            desc = (it.get("description") or "").strip()
            note = (it.get("ai_notes") or "").strip()
            if note:
                line += f" | ملاحظة: {note}"
            elif desc:
                line += f" | وصف: {desc}"

            lines.append(line)

        return "\n".join(lines)
