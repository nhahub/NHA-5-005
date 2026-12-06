"""Voice API: WebSocket endpoint for AI voice conversations and text simulator."""
import asyncio
import base64
import logging
import time
from datetime import datetime, timezone
from uuid import uuid4, UUID
from typing import Optional
import anyio
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect, Query, Response, status
from openai import AsyncOpenAI
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_db, AsyncSessionLocal
from app.core.redis import check_rate_limit, get_conversation_state
from app.core.security import decode_token, get_current_user, rate_limit
from app.models.call import Call, CallStatus, Conversation
from app.models.order import Order, OrderStatus
from app.models.restaurant import Restaurant, Location
from app.models.tenant import User
from app.ai.orchestrator import AIOrchestrator
from app.services import arabic_speech_normalizer
from app.services.tts_service import (
    MAX_TTS_CHARS,
    TTSUpstreamError,
    TTSValidationError,
    synthesize_speech,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Voice"])

voice_rate_limit = rate_limit(max_requests=20, window_seconds=60, action="voice_caller_lookup")

_EGYPTIAN_STT_VOCAB_PROMPT = (
    "شاورما، ثومية، صاروخ، كايزر، كومبو، دبل، سبايسي، إكسترا صوص، المنصورة، شارع الجمهورية، المشاية، توريل"
)


def _normalize_stt_text(raw_text: str) -> str:
    """Apply Egyptian food/street STT normalization defensively if available."""
    if not raw_text:
        return ""
    norm_fn = getattr(arabic_speech_normalizer, "normalize_stt_transcript", None)
    if callable(norm_fn):
        try:
            return norm_fn(raw_text)
        except Exception:
            return raw_text
    return raw_text


class VoiceChatRequest(BaseModel):
    message: str
    call_id: str | None = None
    restaurant_id: str | None = None
    location_id: str | None = None
    caller_phone: str | None = None
    token: str | None = None



async def _resolve_venue(db: AsyncSession, restaurant_id: str | None, location_id: str | None):
    """Resolve active restaurant, location, and tenant (falls back to default slug if no restaurant_id is passed)."""
    settings = get_settings()
    rest = None
    loc = None

    # 1. Explicit restaurant_id if passed
    if restaurant_id:
        try:
            res = await db.execute(select(Restaurant).where(Restaurant.id == UUID(restaurant_id)))
            rest = res.scalar_one_or_none()
        except Exception:
            pass

    # 2. Configured default restaurant slug fallback if no restaurant_id was passed or found
    if not rest and settings.RESTAURANT_SLUG:
        res = await db.execute(
            select(Restaurant).where(Restaurant.slug == settings.RESTAURANT_SLUG).limit(1)
        )
        rest = res.scalar_one_or_none()

    # 3. Latest restaurant fallback
    if not rest:
        res = await db.execute(select(Restaurant).order_by(Restaurant.created_at.desc()).limit(1))
        rest = res.scalar_one_or_none()

    if rest:
        if location_id:
            try:
                lres = await db.execute(
                    select(Location).where(
                        Location.id == UUID(location_id),
                        Location.restaurant_id == rest.id,
                    )
                )
                loc = lres.scalar_one_or_none()
            except Exception:
                pass
        if not loc:
            lres = await db.execute(select(Location).where(Location.restaurant_id == rest.id).limit(1))
            loc = lres.scalar_one_or_none()

    return rest, loc


def _evaluate_openai_readiness(settings) -> tuple[bool, bool]:
    """Accurately determine if OpenAI API key is configured (non-empty, non-dummy)
    and model client is ready. Does not disclose key fragments."""
    key = (settings.OPENAI_API_KEY or "").strip()
    dummy_markers = (
        "change",
        "not-needed",
        "dummy",
        "placeholder",
        "your-openai",
        "sk-dummy",
        "test",
        "xxx",
    )

    if not key or any(key.lower().startswith(m) for m in dummy_markers) or len(key) < 20:
        return False, False

    # Groq keys (gsk_...) are not valid OpenAI keys
    if key.startswith("gsk_"):
        return False, False

    # Standard OpenAI API key prefix check
    if not (key.startswith("sk-") or key.startswith("sk-proj-")):
        return False, False

    try:
        from openai import AsyncOpenAI
        _ = AsyncOpenAI(api_key=key)
        return True, True
    except Exception:
        return False, True


@router.get("/voice/ai-status")
async def get_ai_status():
    """Check active LLM system environment status without leaking secrets."""
    settings = get_settings()
    is_ready, has_key = _evaluate_openai_readiness(settings)
    model = getattr(settings, "OPENAI_REALTIME_MODEL", "gpt-4o-realtime-preview")

    return {
        "is_ready": is_ready,
        "provider": "openai",
        "model": model,
        "has_api_key": has_key,
        "engine_label": f"{model} Live Engine" if is_ready else "VoiceDine Realtime Voice Engine (Offline / Key Required)",
        "tts_voice": settings.TTS_VOICE_AR or settings.TTS_VOICE,
        "tts_voice_ar": settings.TTS_VOICE_AR or settings.TTS_VOICE,
        "tts_rate": settings.TTS_AR_RATE or settings.TTS_RATE,
        "tts_pitch": settings.TTS_AR_PITCH or settings.TTS_PITCH,
    }



class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_TTS_CHARS * 2)
    voice: str | None = Field(default=None, max_length=64)


@router.post("/voice/tts", response_class=Response)
async def text_to_speech(req: TTSRequest, request: Request = None):
    """Synthesize an agent reply with the Egyptian Arabic customer-service neural voice (MP3).

    All voice responses use TTS_VOICE_AR (Egyptian Salma/Shakir Neural).
    """
    client_key = request.client.host if (request and request.client) else "anonymous"
    if not await check_rate_limit(f"voice_tts:{client_key}", max_requests=60, window_seconds=60):
        raise HTTPException(status_code=429, detail="Rate limit exceeded for TTS. Please try again shortly.")

    try:
        audio, profile = await synthesize_speech(req.text, req.voice)
    except TTSValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except TTSUpstreamError as exc:
        logger.warning("TTS upstream failure: %s", exc)
        raise HTTPException(status_code=502, detail="Neural voice service is temporarily unavailable.") from exc

    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={
            "X-TTS-Voice": profile.voice,
            "X-TTS-Provider": profile.provider,
            "Cache-Control": "no-store",
        },
    )


def _serialize_order(order) -> dict | None:
    """Serialize Order SQLAlchemy model into clean frontend JSON dict."""
    if not order:
        return None

    raw_items = []
    if hasattr(order, "__dict__") and "items" in order.__dict__:
        raw_items = order.__dict__["items"] or []
    else:
        try:
            from sqlalchemy.orm.base import NO_VALUE
            from sqlalchemy import inspect as sa_inspect
            insp = sa_inspect(order)
            if "items" in insp.attrs and insp.attrs.items.loaded_value is not NO_VALUE:
                raw_items = insp.attrs.items.loaded_value or []
        except Exception:
            raw_items = []

    serialized_items = []
    for it in raw_items:
        raw_mods = []
        if hasattr(it, "__dict__") and "modifiers" in it.__dict__:
            raw_mods = it.__dict__["modifiers"] or []
        else:
            try:
                from sqlalchemy.orm.base import NO_VALUE
                from sqlalchemy import inspect as sa_inspect
                insp = sa_inspect(it)
                if "modifiers" in insp.attrs and insp.attrs.modifiers.loaded_value is not NO_VALUE:
                    raw_mods = insp.attrs.modifiers.loaded_value or []
            except Exception:
                raw_mods = []

        import re
        from app.services.arabic_speech_normalizer import normalize_arabic_text

        mod_names: list[str] = []
        seen_mods: set[str] = set()
        for m in raw_mods:
            m_raw = m.name if hasattr(m, "name") else (m.get("name") if isinstance(m, dict) else str(m))
            m_clean = str(m_raw or "").strip()
            if not m_clean:
                continue
            m_norm = normalize_arabic_text(m_clean) or m_clean.lower()
            if m_norm not in seen_mods:
                seen_mods.add(m_norm)
                mod_names.append(m_clean)

        spec_str = str(getattr(it, "special_instructions", None) or "").strip()
        if spec_str:
            for raw_note in re.split(r"[،,;؛]+", spec_str):
                note_clean = raw_note.strip()
                if not note_clean:
                    continue
                note_norm = normalize_arabic_text(note_clean) or note_clean.lower()
                if note_norm not in seen_mods:
                    seen_mods.add(note_norm)
                    mod_names.append(note_clean)

        serialized_items.append({
            "id": str(it.id) if hasattr(it, "id") and it.id else None,
            "name": getattr(it, "name", "Item"),
            "quantity": getattr(it, "quantity", 1),
            "size": getattr(it, "size", None),
            "unit_price": float(round(float(getattr(it, "unit_price", 0.0) or 0.0), 2)),
            "price": float(round(float(getattr(it, "item_total", 0.0) or 0.0), 2)),
            "modifiers": mod_names,
            "special_instructions": spec_str,
        })

    return {
        "id": str(order.id),
        "order_number": order.order_number,
        "status": order.status.value if hasattr(order.status, "value") else str(order.status),
        "customer_name": order.customer_name or "Phone Caller",
        "delivery_address": getattr(order, "delivery_address", None) or "",
        "order_type": order.order_type.value if hasattr(order.order_type, "value") else str(order.order_type),
        "payment_method": order.payment_method.value if hasattr(order.payment_method, "value") else str(order.payment_method),
        "subtotal": float(round(float(order.subtotal or 0.0), 2)),
        "tax": float(round(float(order.tax_amount or 0.0), 2)),
        "delivery_fee": float(round(float(getattr(order, "delivery_fee", 0.0) or 0.0), 2)),
        "total": float(round(float(order.total or 0.0), 2)),
        "items": serialized_items,
    }


@router.post("/voice/chat")
async def voice_chat(req: VoiceChatRequest, request: Request = None, db: AsyncSession = Depends(get_db)):
    """Direct HTTP REST endpoint for AI phone voice conversations.
    Executes real-time tool calling (15 tools), state machine, and order ticket updates."""
    # Extract authentication token
    token = None
    if request:
        auth_header = request.headers.get("authorization") or request.headers.get("Authorization")
        if auth_header and auth_header.lower().startswith("bearer "):
            token = auth_header.split(" ", 1)[1].strip()
        elif "token" in request.query_params:
            token = request.query_params.get("token")
    if not token and req.token:
        token = req.token

    if not token or token == "demo-token":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed: missing or invalid demo session token",
        )

    try:
        payload = decode_token(token)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed: invalid or expired demo session token",
        )

    token_rest_id = payload.get("restaurant_id")
    if not token_rest_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed: token missing restaurant_id claim",
        )

    if req.restaurant_id:
        if str(req.restaurant_id).lower() != str(token_rest_id).lower():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: forged restaurant_id does not match demo session token",
            )
    else:
        req.restaurant_id = str(token_rest_id)

    client_key = (
        request.client.host
        if (request and request.client)
        else (req.caller_phone or req.call_id or "anonymous")
    )
    if not await check_rate_limit(f"voice_chat:{client_key}", max_requests=30, window_seconds=60):
        raise HTTPException(status_code=429, detail="Rate limit exceeded for voice chat. Please try again shortly.")

    rest, loc = await _resolve_venue(db, req.restaurant_id, req.location_id)
    if not rest or not loc:
        return {"error": "No restaurant configured in database. Please run seed script."}


    # Resolve or create call record
    call_id_val = req.call_id or (request.query_params.get("call_id") if request else None)
    call = None
    if call_id_val:
        try:
            res = await db.execute(select(Call).where(Call.id == UUID(call_id_val)))
            call = res.scalar_one_or_none()
        except Exception:
            pass

    if not call:
        call = Call(
            tenant_id=rest.tenant_id,
            restaurant_id=rest.id,
            location_id=loc.id,
            status=CallStatus.IN_PROGRESS,
            caller_number=req.caller_phone or None,
            call_source="phone_handset",
            duration_seconds=0,
        )
        db.add(call)
        await db.commit()
        await db.refresh(call)

    # Initialize orchestrator with caller_phone
    orchestrator = AIOrchestrator(
        db=db,
        call_id=call.id,
        restaurant_id=rest.id,
        location_id=loc.id,
        tenant_id=rest.tenant_id,
        caller_phone=req.caller_phone,
    )

    # Initialize state if brand new call
    state = await get_conversation_state(str(call.id))
    greeting = ""
    active_order = await orchestrator.order_engine.get_active_order_by_call_id(call.id, rest.tenant_id)
    if not state:
        greeting = await orchestrator.initialize(caller_phone=req.caller_phone)
        await db.commit()
    else:
        orchestrator.caller_context = state.get("caller_context")

    if state and state.get("current_order_id"):
        try:
            orchestrator.current_order_id = UUID(state["current_order_id"])
        except Exception:
            orchestrator.current_order_id = active_order.id if active_order else None
    elif active_order:
        orchestrator.current_order_id = active_order.id

    # Process customer message
    normalized_msg = _normalize_stt_text(req.message)
    response = await orchestrator.process_message(normalized_msg)
    if call.started_at:
        started = call.started_at if call.started_at.tzinfo else call.started_at.replace(tzinfo=timezone.utc)
        call.duration_seconds = max(1, int((datetime.now(timezone.utc) - started).total_seconds()))
    await db.commit()

    # Fetch updated order ticket if one exists
    order_data = None
    if orchestrator.current_order_id:
        try:
            raw_order = await orchestrator.order_engine.get_order(orchestrator.current_order_id, orchestrator.tenant_id)
            order_data = _serialize_order(raw_order)
        except Exception as e:
            logger.warning(f"Error fetching order draft: {e}")

    return {
        "call_id": str(call.id),
        "restaurant_id": str(rest.id),
        "restaurant_name": rest.name,
        "response": response,
        "tool_calls": orchestrator.last_tool_calls,
        "latency_ms": orchestrator.last_latency_ms,
        "order": order_data,
        "greeting": greeting if not state else None,
        "is_gpt": orchestrator.has_real_key,
        "caller_context": orchestrator.caller_context,
    }


class CallerLookupRequest(BaseModel):
    phone: str
    restaurant_id: str | None = None


@router.post("/voice/caller-lookup", dependencies=[Depends(voice_rate_limit)])
async def lookup_caller(
    req: CallerLookupRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Lookup returning customer CRM memory (Caller ID) before call answers."""
    rest = None
    loc = None
    if req.restaurant_id:
        try:
            r_res = await db.execute(select(Restaurant).where(Restaurant.id == UUID(req.restaurant_id)))
            rest = r_res.scalar_one_or_none()
        except Exception:
            rest = None
        if not rest or rest.tenant_id != current_user.tenant_id:
            return {"recognized": False}
        l_res = await db.execute(select(Location).where(Location.restaurant_id == rest.id).limit(1))
        loc = l_res.scalar_one_or_none()
    else:
        target_rest_id = str(current_user.restaurant_id) if getattr(current_user, "restaurant_id", None) else None
        if target_rest_id:
            rest, loc = await _resolve_venue(db, target_rest_id, None)
        if not rest or rest.tenant_id != current_user.tenant_id:
            r_res = await db.execute(
                select(Restaurant).where(Restaurant.tenant_id == current_user.tenant_id).limit(1)
            )
            rest = r_res.scalar_one_or_none()
            if rest:
                l_res = await db.execute(select(Location).where(Location.restaurant_id == rest.id).limit(1))
                loc = l_res.scalar_one_or_none()

    if not rest or rest.tenant_id != current_user.tenant_id:
        return {"recognized": False}

    dummy_id = uuid4()
    orchestrator = AIOrchestrator(
        db=db,
        call_id=dummy_id,
        restaurant_id=rest.id,
        location_id=loc.id if loc else dummy_id,
        tenant_id=rest.tenant_id,
        caller_phone=req.phone,
    )
    profile = await orchestrator._lookup_caller_crm(req.phone)
    return {
        "phone": req.phone,
        "profile": profile,
        "is_returning": bool(profile),
        "recognized": bool(profile),
    }



@router.websocket("/voice/ws")
async def voice_websocket(
    websocket: WebSocket,
    token: str = Query(default=None),
    restaurant_id: str = Query(default=None),
    location_id: str = Query(default=None),
    call_id: Optional[str] = Query(default=None),
    caller_phone: Optional[str] = Query(default=None),
):
    """Sub-700ms Streaming Voice WebSocket: per-turn isolated DB sessions, chunked neural TTS, and barge-in."""
    # Authenticate and validate demo session or user JWT token
    auth_failed = False
    payload = None
    if not token or token == "demo-token":
        auth_failed = True
    else:
        try:
            payload = decode_token(token)
            token_rest_id = payload.get("restaurant_id")
            sub = payload.get("sub")
            token_tenant_id = payload.get("tenant_id")
            is_demo_token = (
                sub == "demo-session"
                or payload.get("role") in ("DEMO_USER", "demo_guest", "DEMO_GUEST")
                or payload.get("is_demo") is True
                or payload.get("type") == "demo_session"
            )
            if token_rest_id:
                if restaurant_id and str(restaurant_id).lower() != str(token_rest_id).lower():
                    auth_failed = True
                else:
                    restaurant_id = str(token_rest_id)
            elif not is_demo_token and sub and token_tenant_id:
                async with AsyncSessionLocal() as auth_db:
                    if restaurant_id:
                        rest_uuid = UUID(str(restaurant_id))
                        r_res = await auth_db.execute(select(Restaurant).where(Restaurant.id == rest_uuid))
                        rest_chk = r_res.scalar_one_or_none()
                        if rest_chk is None or str(rest_chk.tenant_id).lower() != str(token_tenant_id).lower():
                            auth_failed = True
                        else:
                            restaurant_id = str(rest_chk.id)
                    else:
                        tenant_uuid = UUID(str(token_tenant_id))
                        r_res = await auth_db.execute(
                            select(Restaurant)
                            .where(Restaurant.tenant_id == tenant_uuid, Restaurant.is_active == True)
                            .order_by(Restaurant.created_at.desc())
                            .limit(1)
                        )
                        rest_chk = r_res.scalar_one_or_none()
                        if rest_chk is None:
                            auth_failed = True
                        else:
                            restaurant_id = str(rest_chk.id)
            else:
                auth_failed = True
        except Exception:
            auth_failed = True

    if auth_failed or not payload:
        await websocket.accept()
        await websocket.send_json({
            "type": "error",
            "message": "Authentication failed: invalid or forged demo session token",
        })
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()

    settings = get_settings()
    active_turn_task: Optional[asyncio.Task] = None
    barge_in_event = asyncio.Event()

    call_id_uuid: Optional[UUID] = None
    call_started_at: Optional[datetime] = None
    rest_id: Optional[UUID] = None
    loc_id: Optional[UUID] = None
    tenant_id: Optional[UUID] = None
    has_real_key: bool = False
    explicit_end: bool = False
    clean_caller_phone: Optional[str] = caller_phone.strip() if caller_phone and caller_phone.strip() else None

    try:
        init_greeting_payload: Optional[dict] = None
        greeting_text_to_speak: Optional[str] = None

        # Short-lived session ONLY for resolving venue, creating/resuming Call, and initializing state
        async with AsyncSessionLocal() as init_db:
            try:
                if payload.get("tenant_id"):
                    tenant_id = UUID(str(payload.get("tenant_id")))
            except Exception:
                tenant_id = None

            rest, loc = await _resolve_venue(init_db, restaurant_id, location_id)
            if not rest or not loc:
                await websocket.send_json({"type": "error", "content": "Restaurant venue not found"})
                await websocket.close()
                return

            rest_id = rest.id
            loc_id = loc.id
            if not tenant_id:
                tenant_id = rest.tenant_id

            call = None
            is_resumed = False
            if call_id:
                try:
                    c_res = await init_db.execute(select(Call).where(Call.id == UUID(call_id)))
                    existing_call = c_res.scalar_one_or_none()
                    if existing_call:
                        call = existing_call
                        is_resumed = True
                        if call.status != CallStatus.COMPLETED:
                            call.status = CallStatus.IN_PROGRESS
                        if clean_caller_phone and not call.caller_number:
                            call.caller_number = clean_caller_phone
                        elif call.caller_number and not clean_caller_phone:
                            clean_caller_phone = call.caller_number
                except Exception:
                    pass

            if not call:
                call = Call(
                    tenant_id=tenant_id,
                    restaurant_id=rest_id,
                    location_id=loc_id,
                    status=CallStatus.IN_PROGRESS,
                    caller_number=clean_caller_phone,
                    call_source="phone_handset_ws",
                    duration_seconds=0,
                )
                init_db.add(call)
                await init_db.commit()
                await init_db.refresh(call)
            else:
                await init_db.commit()
                await init_db.refresh(call)

            call_id_uuid = call.id
            call_started_at = call.started_at or datetime.now(timezone.utc)

            init_orchestrator = AIOrchestrator(
                db=init_db,
                call_id=call_id_uuid,
                restaurant_id=rest_id,
                location_id=loc_id,
                tenant_id=tenant_id,
                caller_phone=clean_caller_phone,
            )
            has_real_key = init_orchestrator.has_real_key

            if is_resumed:
                active_order = await init_orchestrator.order_engine.get_active_order_by_call_id(call_id_uuid, tenant_id)
                resumed_msg = "أهلاً بكم مجدداً! نواصل طلبكم الآن، تفضلوا."
                init_greeting_payload = {
                    "type": "greeting",
                    "content": resumed_msg,
                    "call_id": str(call_id_uuid),
                    "is_gpt": has_real_key,
                    "resumed": True,
                }
                if active_order:
                    init_greeting_payload["order"] = _serialize_order(active_order)
                await init_db.commit()
            else:
                greeting = await init_orchestrator.initialize(caller_phone=clean_caller_phone)
                if init_orchestrator.caller_context and init_orchestrator.caller_context.get("name") and not call.caller_name:
                    call.caller_name = init_orchestrator.caller_context.get("name")
                await init_db.commit()
                greeting_text_to_speak = greeting
                init_greeting_payload = {
                    "type": "greeting",
                    "content": greeting,
                    "call_id": str(call_id_uuid),
                    "is_gpt": has_real_key,
                }

        # Synthesize greeting audio outside init_db so no DB connection is held during TTS I/O
        if greeting_text_to_speak is not None and init_greeting_payload is not None:
            greeting_b64 = ""
            try:
                g_audio, _ = await synthesize_speech(greeting_text_to_speak)
                greeting_b64 = base64.b64encode(g_audio).decode("ascii")
            except Exception as e:
                logger.warning(f"Failed to synthesize greeting TTS: {e}")
            init_greeting_payload["audio"] = greeting_b64

        if init_greeting_payload is not None:
            await websocket.send_json(init_greeting_payload)

        resolved_api_key = settings.active_api_key()
        stt_client = (
            AsyncOpenAI(
                api_key=resolved_api_key or "not-needed",
                base_url=settings.active_base_url(),
                timeout=httpx.Timeout(10.0, connect=3.0),
                max_retries=0,
            )
            if has_real_key
            else None
        )

        turn_counter = 0

        async def _process_turn_streaming(user_text: str, turn_id: int):
            """Worker with an isolated per-turn AsyncSession to stream tokens, tools, and ordered TTS chunks."""
            tts_queue: asyncio.Queue[tuple[str, asyncio.Task] | None] = asyncio.Queue()
            pending_synth_tasks: list[asyncio.Task] = []
            turn_t0 = time.perf_counter()
            tts_first_audio_ms: Optional[int] = None

            async def _drain_tts_queue():
                nonlocal tts_first_audio_ms
                while True:
                    item = await tts_queue.get()
                    if item is None:
                        tts_queue.task_done()
                        break
                    clause_text, synth_task = item
                    try:
                        if barge_in_event.is_set():
                            synth_task.cancel()
                            continue
                        audio_bytes, profile = await synth_task
                        if not barge_in_event.is_set():
                            if tts_first_audio_ms is None:
                                tts_first_audio_ms = int((time.perf_counter() - turn_t0) * 1000)
                            await websocket.send_json({
                                "type": "audio_chunk",
                                "turn_id": turn_id,
                                "data": base64.b64encode(audio_bytes).decode("ascii"),
                                "text": clause_text,
                                "voice": profile.voice,
                                "format": "mp3",
                            })
                    except asyncio.CancelledError:
                        raise
                    except Exception as tts_err:
                        logger.warning(f"Chunked TTS error for '{clause_text[:20]}...': {tts_err}")
                    finally:
                        tts_queue.task_done()

            tts_sender_task = asyncio.create_task(_drain_tts_queue())

            try:
                done_event: Optional[dict] = None
                interrupted = False
                async with AsyncSessionLocal() as turn_db:
                    turn_orchestrator = AIOrchestrator(
                        db=turn_db,
                        call_id=call_id_uuid,
                        restaurant_id=rest_id,
                        location_id=loc_id,
                        tenant_id=tenant_id,
                        caller_phone=clean_caller_phone,
                    )
                    try:
                        async for event in turn_orchestrator.stream_message(user_text):
                            if barge_in_event.is_set():
                                logger.info("Utterance interrupted by barge-in signal; cancelling stream.")
                                interrupted = True
                                break

                            ev_type = event.get("type")

                            if ev_type == "text_delta":
                                await websocket.send_json({
                                    "type": "text_delta",
                                    "turn_id": turn_id,
                                    "content": event.get("delta", ""),
                                })

                            elif ev_type == "clause":
                                clause_text = event.get("text", "").strip()
                                if clause_text and not barge_in_event.is_set():
                                    synth_task = asyncio.create_task(synthesize_speech(clause_text))
                                    pending_synth_tasks.append(synth_task)
                                    await tts_queue.put((clause_text, synth_task))

                            elif ev_type == "tool_start":
                                await websocket.send_json({
                                    "type": "tool_start",
                                    "turn_id": turn_id,
                                    "name": event.get("name"),
                                    "args": event.get("args"),
                                })

                            elif ev_type == "tool_result":
                                await websocket.send_json({
                                    "type": "tool_result",
                                    "turn_id": turn_id,
                                    "name": event.get("name"),
                                    "args": event.get("args"),
                                    "result": event.get("result"),
                                })

                            elif ev_type == "order_update":
                                await websocket.send_json({
                                    "type": "order_update",
                                    "turn_id": turn_id,
                                    "order": event.get("order"),
                                })

                            elif ev_type == "done":
                                done_event = event

                        if interrupted or barge_in_event.is_set():
                            await turn_db.rollback()
                        else:
                            c_res = await turn_db.execute(select(Call).where(Call.id == call_id_uuid))
                            turn_call = c_res.scalar_one_or_none()
                            if turn_call:
                                started = turn_call.started_at or call_started_at
                                if started:
                                    started_tz = started if started.tzinfo else started.replace(tzinfo=timezone.utc)
                                    turn_call.duration_seconds = max(
                                        1, int((datetime.now(timezone.utc) - started_tz).total_seconds())
                                    )
                                if turn_orchestrator.last_tool_calls:
                                    turn_call.total_tool_calls = int(turn_call.total_tool_calls or 0) + len(
                                        turn_orchestrator.last_tool_calls
                                    )
                            await turn_db.commit()
                    except asyncio.CancelledError:
                        await turn_db.rollback()
                        raise
                    except Exception:
                        await turn_db.rollback()
                        raise

                if done_event is not None and not interrupted and not barge_in_event.is_set():
                    await tts_queue.put(None)
                    await tts_sender_task
                    if not barge_in_event.is_set():
                        total_ws_ms = int((time.perf_counter() - turn_t0) * 1000)
                        logger.info(
                            "voice_ws_turn_metrics",
                            extra={
                                "call_id": str(call_id_uuid),
                                "turn_id": turn_id,
                                "turn_ms": done_event.get("latency_ms", 0),
                                "tts_first_audio_ms": tts_first_audio_ms,
                                "e2e_ws_ms": total_ws_ms,
                            },
                        )
                        await websocket.send_json({
                            "type": "text_done",
                            "turn_id": turn_id,
                            "audio_done": True,
                            "content": done_event.get("response", ""),
                            "latency_ms": done_event.get("latency_ms", 0),
                            "order": done_event.get("order"),
                            "tool_calls": done_event.get("tool_calls", []),
                        })

            except asyncio.CancelledError:
                logger.debug("Turn streaming task cancelled")
                raise
            except Exception as err:
                logger.error(f"Error in turn streaming: {err}")
                try:
                    await websocket.send_json({"type": "error", "turn_id": turn_id, "content": str(err)})
                except Exception:
                    pass
            finally:
                for t in pending_synth_tasks:
                    if not t.done():
                        t.cancel()
                if not tts_sender_task.done():
                    tts_sender_task.cancel()
                    try:
                        await tts_sender_task
                    except (asyncio.CancelledError, Exception):
                        pass

        # Conversation loop with 22s silence / dead-air watchdog
        silence_strikes = 0
        while True:
            try:
                data = await asyncio.wait_for(websocket.receive_json(), timeout=22.0)
                silence_strikes = 0
            except asyncio.TimeoutError:
                if active_turn_task and not active_turn_task.done():
                    continue
                silence_strikes += 1
                if silence_strikes == 1:
                    reprompt = "هل ما زلتم معي؟ يمكنكم متابعة طلبكم أو قول تأكيد لإرساله إلى المطبخ."
                    turn_counter += 1
                    try:
                        r_audio, r_prof = await synthesize_speech(reprompt)
                        await websocket.send_json({
                            "type": "audio_chunk",
                            "turn_id": turn_counter,
                            "data": base64.b64encode(r_audio).decode("ascii"),
                            "text": reprompt,
                            "voice": r_prof.voice,
                            "format": "mp3",
                        })
                    except Exception as reprompt_err:
                        logger.warning(f"Silence reprompt TTS error: {reprompt_err}")
                    await websocket.send_json({
                        "type": "text_done",
                        "turn_id": turn_counter,
                        "audio_done": True,
                        "content": reprompt,
                        "latency_ms": 0,
                        "order": None,
                        "tool_calls": [],
                    })
                    continue
                logger.info(f"Closing silent WebSocket call {call_id_uuid} after {silence_strikes} idle timeouts")
                try:
                    await websocket.send_json({
                        "type": "call_ended",
                        "reason": "silence_timeout",
                        "content": "انتهت المكالمة لعدم وجود استجابة.",
                    })
                except Exception:
                    pass
                break
            except WebSocketDisconnect:
                break

            msg_type = data.get("type", "text")
            content = data.get("content") or data.get("text") or ""

            if msg_type == "barge_in":
                logger.info("Received barge-in signal from client")
                barge_in_event.set()
                if active_turn_task and not active_turn_task.done():
                    active_turn_task.cancel()
                    try:
                        await active_turn_task
                    except (asyncio.CancelledError, Exception):
                        pass
                await websocket.send_json({
                    "type": "barge_in_ack",
                    "turn_id": turn_counter,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })

            elif msg_type == "audio":
                # Support audio messages (either client-transcribed or base64 audio data)
                user_text = content or data.get("transcript") or ""
                audio_b64 = data.get("data") or data.get("audio") or ""

                if not user_text and audio_b64:
                    try:
                        audio_bytes = base64.b64decode(audio_b64)
                        if has_real_key and stt_client is not None:
                            stt_model = (
                                "whisper-large-v3-turbo"
                                if settings.active_provider() == "groq"
                                else (getattr(settings, "WHISPER_MODEL", None) or "whisper-1")
                            )
                            mime_type = (data.get("mime_type") or "audio/webm").strip()
                            mime_lower = mime_type.lower()
                            if "webm" in mime_lower:
                                ext = "webm"
                            elif "wav" in mime_lower:
                                ext = "wav"
                            elif "ogg" in mime_lower or "opus" in mime_lower:
                                ext = "ogg"
                            else:
                                ext = "mp3"
                            clean_mime = mime_type.split(";")[0].strip() or f"audio/{ext}"
                            transcript_resp = await stt_client.audio.transcriptions.create(
                                model=stt_model,
                                file=(f"utterance.{ext}", audio_bytes, clean_mime),
                                language="ar",
                                prompt=_EGYPTIAN_STT_VOCAB_PROMPT,
                            )
                            user_text = getattr(transcript_resp, "text", "") or ""
                        else:
                            user_text = "طلب وجبة"
                    except Exception as stt_err:
                        logger.warning(f"Audio transcription error: {stt_err}")
                        user_text = ""

                user_text = _normalize_stt_text(user_text).strip()
                if user_text:
                    await websocket.send_json({"type": "transcription", "text": user_text})
                    if active_turn_task and not active_turn_task.done():
                        barge_in_event.set()
                        active_turn_task.cancel()
                        try:
                            await active_turn_task
                        except (asyncio.CancelledError, Exception):
                            pass
                    barge_in_event.clear()
                    turn_counter += 1
                    active_turn_task = asyncio.create_task(_process_turn_streaming(user_text, turn_counter))

            elif msg_type == "text" and content:
                clean_content = _normalize_stt_text(content).strip()
                if not clean_content:
                    continue
                if active_turn_task and not active_turn_task.done():
                    barge_in_event.set()
                    active_turn_task.cancel()
                    try:
                        await active_turn_task
                    except (asyncio.CancelledError, Exception):
                        pass

                barge_in_event.clear()
                turn_counter += 1
                active_turn_task = asyncio.create_task(_process_turn_streaming(clean_content, turn_counter))

            elif msg_type == "end_call":
                explicit_end = True
                if active_turn_task and not active_turn_task.done():
                    barge_in_event.set()
                    active_turn_task.cancel()
                    try:
                        await active_turn_task
                    except (asyncio.CancelledError, Exception):
                        pass
                try:
                    await websocket.send_json({"type": "call_ended", "content": "Call ended. Thank you!"})
                except Exception:
                    pass
                break

    except WebSocketDisconnect:
        logger.info("Voice WebSocket disconnected")
    except Exception as e:
        logger.error(f"Voice WebSocket error: {e}")
        try:
            await websocket.send_json({"type": "error", "content": str(e)})
        except Exception:
            pass
    finally:
        with anyio.CancelScope(shield=True):
            if active_turn_task and not active_turn_task.done():
                barge_in_event.set()
                active_turn_task.cancel()
                try:
                    await active_turn_task
                except (asyncio.CancelledError, Exception):
                    pass

            if call_id_uuid:
                async def _finalize_call_on_exit() -> None:
                    async with AsyncSessionLocal() as end_db:
                        c_res = await end_db.execute(select(Call).where(Call.id == call_id_uuid))
                        end_call = c_res.scalar_one_or_none()
                        if end_call and end_call.status == CallStatus.IN_PROGRESS:
                            resolved_order_statuses = (
                                OrderStatus.CONFIRMED,
                                OrderStatus.SENT_TO_POS,
                                OrderStatus.ACCEPTED,
                                OrderStatus.PREPARING,
                                OrderStatus.READY,
                                OrderStatus.COMPLETED,
                            )
                            ord_res = await end_db.execute(
                                select(Order)
                                .where(
                                    Order.call_id == call_id_uuid,
                                    Order.status.in_(resolved_order_statuses),
                                )
                                .limit(1)
                            )
                            confirmed_order = ord_res.scalar_one_or_none()

                            now_utc = datetime.now(timezone.utc)
                            end_call.ended_at = now_utc
                            started = end_call.started_at or call_started_at
                            if started:
                                started_tz = started if started.tzinfo else started.replace(tzinfo=timezone.utc)
                                end_call.duration_seconds = max(1, int((now_utc - started_tz).total_seconds()))

                            if confirmed_order is not None or explicit_end:
                                end_call.status = CallStatus.COMPLETED
                                end_call.ai_resolution = True
                            else:
                                end_call.status = CallStatus.ABANDONED
                                end_call.ai_resolution = False

                            if not end_call.transcript:
                                conv_res = await end_db.execute(
                                    select(Conversation)
                                    .where(Conversation.call_id == call_id_uuid)
                                    .order_by(Conversation.turn_index, Conversation.created_at)
                                )
                                conv_turns = conv_res.scalars().all()
                                if conv_turns:
                                    end_call.transcript = [
                                        {
                                            "role": t.role,
                                            "content": t.content,
                                            "tool_name": t.tool_name,
                                            "timestamp": t.created_at.isoformat() if t.created_at else None,
                                        }
                                        for t in conv_turns
                                    ]

                            await end_db.commit()

                finalize_task = asyncio.create_task(_finalize_call_on_exit())
                try:
                    await asyncio.shield(finalize_task)
                except asyncio.CancelledError:
                    try:
                        await finalize_task
                    except Exception as end_err:
                        logger.warning(f"Failed to finalize Call {call_id_uuid} after cancel: {end_err}")
                except Exception as end_err:
                    logger.warning(f"Failed to finalize Call {call_id_uuid} on WebSocket cleanup: {end_err}")

            try:
                await websocket.close()
            except (asyncio.CancelledError, Exception):
                pass


# ── REST endpoints for call management ──

@router.get("/calls")
async def list_calls(
    restaurant_id: UUID = None,
    status: str = None,
    page: int = 1,
    per_page: int = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List calls with optional filtering."""
    from sqlalchemy import func

    stmt = select(Call).where(Call.tenant_id == current_user.tenant_id)
    count_stmt = select(func.count(Call.id)).where(Call.tenant_id == current_user.tenant_id)

    if restaurant_id:
        stmt = stmt.where(Call.restaurant_id == restaurant_id)
        count_stmt = count_stmt.where(Call.restaurant_id == restaurant_id)
    if status:
        stmt = stmt.where(Call.status == CallStatus(status))
        count_stmt = count_stmt.where(Call.status == CallStatus(status))

    total = (await db.execute(count_stmt)).scalar()
    stmt = stmt.order_by(Call.created_at.desc()).offset((page - 1) * per_page).limit(per_page)
    result = await db.execute(stmt)
    calls = result.scalars().all()

    return {
        "calls": [
            {
                "id": str(c.id),
                "restaurant_id": str(c.restaurant_id),
                "location_id": str(c.location_id),
                "caller_number": c.caller_number,
                "caller_name": c.caller_name,
                "status": c.status.value,
                "call_source": c.call_source,
                "duration_seconds": c.duration_seconds,
                "ai_resolution": c.ai_resolution,
                "customer_sentiment": c.customer_sentiment,
                "avg_confidence": c.avg_confidence,
                "created_at": str(c.created_at),
            }
            for c in calls
        ],
        "total": total,
        "page": page,
        "per_page": per_page,
    }


@router.get("/calls/{call_id}/transcript")
async def get_call_transcript(
    call_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get the full conversation transcript for a call."""
    from app.models.call import Conversation
    call_result = await db.execute(
        select(Call).where(Call.id == call_id, Call.tenant_id == current_user.tenant_id)
    )
    if call_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Call not found")
    result = await db.execute(
        select(Conversation)
        .where(Conversation.call_id == call_id)
        .order_by(Conversation.turn_index, Conversation.created_at)
    )
    turns = result.scalars().all()
    return {
        "call_id": str(call_id),
        "turns": [
            {
                "role": t.role,
                "content": t.content,
                "tool_name": t.tool_name,
                "tool_args": t.tool_args,
                "tool_result": t.tool_result,
                "latency_ms": t.latency_ms,
                "created_at": str(t.created_at),
            }
            for t in turns
        ],
    }
