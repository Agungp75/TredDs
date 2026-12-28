import ipaddress
import json
import socket
import time
from typing import Optional
from urllib.parse import urlparse
import httpx
from app.core.config import settings

# Supported AI Providers & recommended models
AI_PROVIDERS = {
    "gemini": {
        "name": "Google Gemini",
        "default_model": "gemini-2.5-flash",
        "models": [
            {"id": "gemini-2.5-flash", "label": "Gemini 2.5 Flash (Rekomendasi - Cepat, Akurat & Multimodal)", "category": "terkini"},
            {"id": "gemini-2.5-pro", "label": "Gemini 2.5 Pro (Flagship Reasoning & Analisis Kuantitatif)", "category": "terkini"},
            {"id": "gemini-2.0-flash", "label": "Gemini 2.0 Flash (Stabil & Cepat)", "category": "stabil"},
            {"id": "gemini-2.0-flash-lite", "label": "Gemini 2.0 Flash Lite (Ultra Ringan)", "category": "cepat"},
            {"id": "gemini-2.0-flash-thinking-exp-01-21", "label": "Gemini 2.0 Flash Thinking Exp (Deep Reasoning)", "category": "reasoning"},
            {"id": "gemini-2.0-pro-exp-02-05", "label": "Gemini 2.0 Pro Experimental", "category": "reasoning"},
            {"id": "gemini-1.5-flash", "label": "Gemini 1.5 Flash (Standar 1.5)", "category": "legacy"},
            {"id": "gemini-1.5-flash-8b", "label": "Gemini 1.5 Flash 8B", "category": "legacy"},
            {"id": "gemini-1.5-pro", "label": "Gemini 1.5 Pro (Long Context)", "category": "legacy"},
            {"id": "gemini-1.0-pro", "label": "Gemini 1.0 Pro", "category": "legacy"},
        ],
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
    },
    "openai": {
        "name": "OpenAI",
        "default_model": "gpt-4o-mini",
        "models": [
            {"id": "gpt-4o", "label": "GPT-4o (Flagship Multimodal Omnichannel)", "category": "flagship"},
            {"id": "gpt-4o-mini", "label": "GPT-4o Mini (Rekomendasi - Ringan & Hemat)", "category": "rekomendasi"},
            {"id": "gpt-4.5-preview", "label": "GPT-4.5 Preview (Next-Gen Flagship OpenAI)", "category": "terkini"},
            {"id": "o3-mini", "label": "o3-mini (High-Speed Reasoning Model)", "category": "reasoning"},
            {"id": "o1", "label": "o1 (Full Reasoning Penalaran Tingkat Tinggi)", "category": "reasoning"},
            {"id": "o1-mini", "label": "o1-mini (Reasoning Ringkas & Cepat)", "category": "reasoning"},
            {"id": "gpt-4-turbo", "label": "GPT-4 Turbo (High Context 128k)", "category": "standar"},
            {"id": "gpt-3.5-turbo", "label": "GPT-3.5 Turbo (Legacy)", "category": "legacy"},
        ],
        "base_url": "https://api.openai.com/v1",
    },
    "deepseek": {
        "name": "DeepSeek",
        "default_model": "deepseek-chat",
        "models": [
            {"id": "deepseek-chat", "label": "DeepSeek-V3 Chat (Cepat, Akurat & Super Hemat)", "category": "rekomendasi"},
            {"id": "deepseek-reasoner", "label": "DeepSeek-R1 (Penalaran Kuantitatif / Reasoning)", "category": "reasoning"},
        ],
        "base_url": "https://api.deepseek.com",
    },
    "groq": {
        "name": "Groq",
        "default_model": "llama-3.3-70b-versatile",
        "models": [
            {"id": "llama-3.3-70b-versatile", "label": "Llama 3.3 70B Versatile (Rekomendasi Groq)", "category": "rekomendasi"},
            {"id": "deepseek-r1-distill-llama-70b", "label": "DeepSeek R1 Distill 70B (LPU Ultra-Fast Reasoning)", "category": "reasoning"},
            {"id": "llama-3.1-70b-versatile", "label": "Llama 3.1 70B Versatile", "category": "standar"},
            {"id": "llama-3.1-8b-instant", "label": "Llama 3.1 8B Instant (Ultra Cepat <150ms)", "category": "cepat"},
            {"id": "mixtral-8x7b-32768", "label": "Mixtral 8x7B (32k Context)", "category": "standar"},
            {"id": "gemma2-9b-it", "label": "Gemma 2 9B IT (Google on Groq)", "category": "standar"},
        ],
        "base_url": "https://api.groq.com/openai/v1",
    },
    "custom": {
        "name": "Custom OpenAI-Compatible",
        "default_model": "custom-model",
        "models": [
            {"id": "custom-model", "label": "Custom Model (Ollama / vLLM / Local)", "category": "custom"}
        ],
        "base_url": "http://localhost:11434/v1",
    },
}

# Strict Official Provider Domain Allowlist (Anti-SSRF & Anti-Key-Exfiltration)
_OFFICIAL_PROVIDER_HOSTS: dict[str, set[str]] = {
    "gemini": {"generativelanguage.googleapis.com"},
    "openai": {"api.openai.com"},
    "deepseek": {"api.deepseek.com"},
    "groq": {"api.groq.com"},
}

# Local ports explicitly allowed only for local Ollama/vLLM custom mode
_ALLOWED_LOCAL_CUSTOM_PORTS = {11434, 8080, 1234}


def _validate_base_url(provider: str, base_url: str) -> tuple[bool, str]:
    """
    Validasi keamanan Base URL (Fase 4.2 — Anti-SSRF):
      - Provider resmi (gemini/openai/deepseek/groq) wajib HTTPS pada domain allowlist resmi.
      - Provider custom wajib HTTPS ke IP publik (memblokir metadata AWS/GCP 169.254.169.254,
        jaringan private RFC1918, link-local), kecuali local LLM eksplisit di localhost:11434/1234/8080.
    """
    if not base_url:
        return False, "Base URL kosong."

    parsed = urlparse(base_url.strip())
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    port = parsed.port

    if not host:
        return False, "Hostname Base URL tidak valid."

    if provider in _OFFICIAL_PROVIDER_HOSTS:
        if scheme != "https" or host not in _OFFICIAL_PROVIDER_HOSTS[provider]:
            return False, f"Base URL untuk provider '{provider}' wajib menggunakan HTTPS pada domain resmi."
        return True, ""

    # Custom provider
    if host in ("localhost", "127.0.0.1"):
        if scheme in ("http", "https") and (port in _ALLOWED_LOCAL_CUSTOM_PORTS):
            return True, ""
        return False, "Custom localhost hanya diizinkan pada port LLM lokal (11434, 1234, 8080)."

    if scheme != "https":
        return False, "Custom Base URL publik wajib menggunakan protokol HTTPS."

    # Tolak alamat IP private / loopback / link-local / metadata cloud
    try:
        ip_obj = ipaddress.ip_address(host)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved or ip_obj.is_multicast:
            return False, "Akses ke alamat IP internal/private diblokir demi keamanan (SSRF Guard)."
    except ValueError:
        # Host adalah domain — resolusi DNS cepat untuk mencegah DNS rebinding ke IP private/metadata
        try:
            infos = socket.getaddrinfo(host, port or 443, proto=socket.IPPROTO_TCP)
            for info in infos:
                addr_str = info[4][0]
                ip_resolved = ipaddress.ip_address(addr_str)
                if (
                    ip_resolved.is_private
                    or ip_resolved.is_loopback
                    or ip_resolved.is_link_local
                    or ip_resolved.is_reserved
                    or ip_resolved.is_multicast
                ):
                    return False, "Domain mengarah ke alamat IP internal/private (SSRF Guard)."
        except Exception:
            # Jika DNS gagal diresolve saat offline, biarkan httpx yang melaporkan gagal koneksi
            pass

    return True, ""


def resolve_api_credentials(
    provider: str = None,
    api_key: str = None,
    model: str = None,
    base_url: str = None,
):
    """
    Menyelesaikan kredensial API secara aman:
      - Memprioritaskan parameter pengguna.
      - JANGAN PERNAH mengirimkan server `.env` API key ke custom `base_url` yang berbeda
        dari domain resmi provider!
    """
    prov = (provider or settings.DEFAULT_AI_PROVIDER or "openai").lower().strip()
    official_base = AI_PROVIDERS.get(prov, {}).get("base_url", "")
    target_base_url = (base_url.strip().rstrip("/") if base_url and base_url.strip() else official_base)

    is_custom_url = bool(base_url and base_url.strip() and target_base_url != official_base) or (prov == "custom")

    key = (api_key or "").strip()
    # Hanya ambil fallback .env server key bila memakai provider & URL resmi (anti-exfiltration!)
    if not key and not is_custom_url:
        if prov == "openai":
            key = settings.OPENAI_API_KEY
        elif prov == "gemini":
            key = settings.GEMINI_API_KEY
        elif prov == "deepseek":
            key = settings.DEEPSEEK_API_KEY
        elif prov == "groq":
            key = settings.GROQ_API_KEY

    target_model = model or AI_PROVIDERS.get(prov, {}).get("default_model", "gpt-4o-mini")
    return prov, key, target_model, target_base_url


async def verify_ai_connection(provider: str, api_key: str, model: str = None, base_url: str = None) -> dict:
    """
    Menguji koneksi ke endpoint AI API dengan SSRF guard & pengiriman Gemini key via header x-goog-api-key.
    """
    if not api_key or len(api_key.strip()) < 5:
        return {
            "success": False,
            "message": "API key tidak boleh kosong atau terlalu pendek.",
            "latency_ms": 0,
            "provider": provider,
            "model": model,
        }

    prov, key, target_model, target_base_url = resolve_api_credentials(provider, api_key, model, base_url)
    url_ok, url_err = _validate_base_url(prov, target_base_url)
    if not url_ok:
        return {
            "success": False,
            "message": f"URL ditolak: {url_err}",
            "latency_ms": 0,
            "provider": prov,
            "model": target_model,
        }

    start_time = time.time()
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            if prov == "gemini":
                clean_model = (target_model or "gemini-2.5-flash").replace("models/", "").strip()
                url = f"{target_base_url}/models/{clean_model}:generateContent"
                headers = {
                    "x-goog-api-key": key,
                    "Content-Type": "application/json",
                }
                body = {"contents": [{"parts": [{"text": "Hello, ping test. Reply with 'OK'."}]}]}
                res = await client.post(url, headers=headers, json=body)
                latency = int((time.time() - start_time) * 1000)
                if res.status_code == 200:
                    return {
                        "success": True,
                        "message": f"Koneksi Google Gemini ({clean_model}) berhasil diverifikasi!",
                        "latency_ms": latency,
                        "provider": prov,
                        "model": clean_model,
                    }
                err_msg = res.json().get("error", {}).get("message", res.text)
                return {
                    "success": False,
                    "message": f"Gagal ({res.status_code}): {err_msg}",
                    "latency_ms": latency,
                    "provider": prov,
                    "model": clean_model,
                }

            elif prov in ["openai", "deepseek", "groq", "custom"]:
                endpoint = f"{target_base_url}/chat/completions" if not target_base_url.endswith("/chat/completions") else target_base_url
                headers = {
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                }
                body = {
                    "model": target_model,
                    "messages": [{"role": "user", "content": "Ping test. Reply with OK."}],
                    "max_tokens": 10,
                }
                res = await client.post(endpoint, headers=headers, json=body)
                latency = int((time.time() - start_time) * 1000)
                if res.status_code == 200:
                    return {
                        "success": True,
                        "message": f"Koneksi {AI_PROVIDERS.get(prov, {}).get('name', prov)} ({target_model}) aktif & valid!",
                        "latency_ms": latency,
                        "provider": prov,
                        "model": target_model,
                    }
                err_data = res.json() if "application/json" in res.headers.get("content-type", "") else {"error": res.text}
                err_msg = err_data.get("error", {}).get("message", res.text) if isinstance(err_data.get("error"), dict) else str(err_data.get("error", res.text))
                return {
                    "success": False,
                    "message": f"Gagal ({res.status_code}): {err_msg[:200]}",
                    "latency_ms": latency,
                    "provider": prov,
                    "model": target_model,
                }
            else:
                return {
                    "success": False,
                    "message": f"Provider '{prov}' belum didukung.",
                    "latency_ms": 0,
                    "provider": prov,
                    "model": target_model,
                }
    except Exception as e:
        latency = int((time.time() - start_time) * 1000)
        return {
            "success": False,
            "message": f"Kesalahan koneksi: {str(e)}",
            "latency_ms": latency,
            "provider": prov,
            "model": target_model,
        }


async def fetch_remote_models(provider: str, api_key: str = None, base_url: str = None) -> dict:
    """
    Mengambil daftar model secara dinamis dengan SSRF guard & Gemini header x-goog-api-key.
    """
    prov, key, _, target_base_url = resolve_api_credentials(provider, api_key, None, base_url)
    default_list = AI_PROVIDERS.get(prov, {}).get("models", [])

    if not key or len(key.strip()) < 5:
        return {
            "success": True,
            "is_live": False,
            "models": default_list,
            "default_model": AI_PROVIDERS.get(prov, {}).get("default_model", ""),
        }

    url_ok, _ = _validate_base_url(prov, target_base_url)
    if not url_ok:
        return {
            "success": False,
            "is_live": False,
            "models": default_list,
            "default_model": AI_PROVIDERS.get(prov, {}).get("default_model", ""),
        }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            if prov == "gemini":
                url = f"{target_base_url}/models"
                res = await client.get(url, headers={"x-goog-api-key": key})
                if res.status_code == 200:
                    data = res.json()
                    models_list = []
                    for m in data.get("models", []):
                        methods = m.get("supportedGenerationMethods", [])
                        if "generateContent" in methods:
                            model_id = m.get("name", "").replace("models/", "")
                            display_name = m.get("displayName", model_id)
                            models_list.append({
                                "id": model_id,
                                "label": f"{display_name} ({model_id})",
                                "description": m.get("description", ""),
                            })
                    if models_list:
                        return {
                            "success": True,
                            "is_live": True,
                            "models": models_list,
                            "default_model": "gemini-2.5-flash" if any(x["id"] == "gemini-2.5-flash" for x in models_list) else models_list[0]["id"],
                        }
            elif prov in ["openai", "deepseek", "groq", "custom"]:
                endpoint = f"{target_base_url}/models"
                headers = {"Authorization": f"Bearer {key}"}
                res = await client.get(endpoint, headers=headers)
                if res.status_code == 200:
                    data = res.json()
                    raw_models = data.get("data", [])
                    models_list = []
                    for m in raw_models:
                        model_id = m.get("id", "")
                        if prov == "openai" and not any(model_id.startswith(p) for p in ["gpt", "o1", "o3", "chat"]):
                            continue
                        models_list.append({"id": model_id, "label": model_id, "description": ""})
                    models_list.sort(key=lambda x: x["id"])
                    if models_list:
                        return {
                            "success": True,
                            "is_live": True,
                            "models": models_list,
                            "default_model": AI_PROVIDERS.get(prov, {}).get("default_model", ""),
                        }
    except Exception:
        pass

    return {
        "success": True,
        "is_live": False,
        "models": default_list,
        "default_model": AI_PROVIDERS.get(prov, {}).get("default_model", ""),
    }


async def _call_llm(
    provider: str,
    api_key: str,
    model: str,
    base_url: str,
    prompt: str,
    system_prompt: str = "Anda adalah Chief Quantitative Market Analyst & Algorithmic Trading Strategist profesional.",
    json_format: bool = True,
) -> dict:
    """
    Eksekutor pemanggilan LLM multi-provider asinkron:
      - Validasi Base URL (SSRF Guard).
      - Gemini API key dikirim via HTTP header `x-goog-api-key` (BUKAN query URL).
    """
    url_ok, url_err = _validate_base_url(provider, base_url)
    if not url_ok:
        raise ValueError(f"Base URL tidak aman: {url_err}")

    async with httpx.AsyncClient(timeout=18.0) as client:
        if provider == "gemini":
            clean_model = (model or "gemini-2.5-flash").replace("models/", "").strip()
            url = f"{base_url}/models/{clean_model}:generateContent"
            headers = {
                "x-goog-api-key": api_key,
                "Content-Type": "application/json",
            }
            payload = {
                "contents": [
                    {"role": "user", "parts": [{"text": f"SYSTEM INSTRUCTION: {system_prompt}\n\nUSER PROMPT: {prompt}"}]}
                ],
                "generationConfig": (
                    {"responseMimeType": "application/json", "temperature": 0.2}
                    if json_format
                    else {"temperature": 0.4}
                ),
            }

            res = await client.post(url, headers=headers, json=payload)
            if res.status_code == 200:
                data = res.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                if json_format:
                    clean_text = text.strip()
                    if clean_text.startswith("```json"):
                        clean_text = clean_text[7:]
                    if clean_text.endswith("```"):
                        clean_text = clean_text[:-3]
                    return json.loads(clean_text.strip())
                return {"text": text}
            raise Exception(f"Gemini API error ({res.status_code}): {res.text[:250]}")

        else:
            endpoint = f"{base_url}/chat/completions" if not base_url.endswith("/chat/completions") else base_url
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }
            body = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.3,
            }
            if json_format and provider in ["openai", "deepseek", "groq"]:
                body["response_format"] = {"type": "json_object"}

            res = await client.post(endpoint, headers=headers, json=body)
            if res.status_code == 200:
                content = res.json()["choices"][0]["message"]["content"]
                if json_format:
                    clean_text = content.strip()
                    if clean_text.startswith("```json"):
                        clean_text = clean_text[7:]
                    if clean_text.endswith("```"):
                        clean_text = clean_text[:-3]
                    return json.loads(clean_text.strip())
                return {"text": content}
            raise Exception(f"{provider} API error ({res.status_code}): {res.text[:250]}")


def _price_dec(price: float) -> int:
    p = abs(float(price or 0.0))
    if p < 0.0001:
        return 8
    if p < 0.01:
        return 6
    if p < 10.0:
        return 4
    return 2


async def generate_ai_analysis(
    mode: str = "overview",
    asset_data: dict = None,
    technical_data: dict = None,
    dev_data: dict = None,
    macro_data: dict = None,
    custom_prompt: str = None,
    provider: str = None,
    api_key: str = None,
    model: str = None,
    base_url: str = None,
) -> dict:
    """
    Engine Analisa Kuantitatif Multi-Opsi v3.1:
      - Memisahkan variabel derivatif (funding_summary, oi_regime_summary, obi_summary, cvd_summary)
        dari teks makro Fed/CPI.
      - Template prompt scalping adaptif terhadap arah LONG / SHORT / NEUTRAL.
      - Menghormati status NEUTRAL / WAIT dan probabilitas terkalibrasi.
    """
    asset_data = asset_data or {}
    technical_data = technical_data or {}
    dev_data = dev_data or {}
    deriv_data = macro_data or {}

    symbol = asset_data.get("symbol", "ASSET")
    price = float(asset_data.get("price", 0.0) or 0.0)
    change_pct = float(asset_data.get("change_pct", 0.0) or 0.0)
    dec = _price_dec(price)

    pattern = technical_data.get("pattern", "Channel / Range")
    pattern_type = technical_data.get("type", "Neutral")
    tp_sl_obj = technical_data.get("tp_sl", {}) or {}
    direction = str(technical_data.get("direction") or tp_sl_obj.get("direction") or "NEUTRAL").upper()
    is_neutral = (direction == "NEUTRAL")
    is_bearish = (direction == "SHORT")
    trade_validity = str(tp_sl_obj.get("trade_validity") or ("WAIT_FOR_SETUP" if is_neutral else "EXECUTABLE_HIGH_EDGE"))
    signal_strength = int(technical_data.get("signal_strength", technical_data.get("confidence", 50)) or 0)
    calibrated_prob_pct = float(tp_sl_obj.get("calibrated_win_prob_pct", 50.0) or 50.0)

    rsi = float(technical_data.get("rsi", 50.0) or 50.0)
    atr = float(technical_data.get("atr", max(0.0001, price * 0.01)) or max(0.0001, price * 0.01))
    macd = technical_data.get("macd", {}) or {}
    bb = technical_data.get("bollinger_bands", {}) or {}
    vol_anomaly = bool(technical_data.get("volume_anomaly", False))

    maker_entry = float(tp_sl_obj.get("maker_limit_entry") or price)
    tp1 = float(tp_sl_obj.get("tp1") or (price * (0.97 if is_bearish else 1.03)))
    tp2 = float(tp_sl_obj.get("tp2") or tp_sl_obj.get("tp") or (price * (0.95 if is_bearish else 1.05)))
    sl = float(tp_sl_obj.get("sl") or (price * (1.03 if is_bearish else 0.97)))
    rr = float(tp_sl_obj.get("net_rr_after_mexc_fees") or tp_sl_obj.get("risk_reward") or 0.0)
    ev_net_pct = float(tp_sl_obj.get("net_expected_value_pct", 0.0) or 0.0)
    swing_high = float(technical_data.get("swing_high", price * 1.04) or price * 1.04)
    swing_low = float(technical_data.get("swing_low", price * 0.96) or price * 0.96)
    htf_tf = technical_data.get("htf_override_timeframe")
    mtf_ctx = technical_data.get("mtf_context") or {}
    mtf_bias = str(mtf_ctx.get("mtf_bias", "NEUTRAL"))

    # Variabel Derivatif & Orderflow TERPISAH (tidak lagi dicampur ke variabel fed_rate/cpi!)
    funding_pct = float(deriv_data.get("funding_rate_pct", 0.0) or 0.0)
    oi_regime = str(deriv_data.get("oi_regime", "OI_UNAVAILABLE"))
    oi_chg = float(deriv_data.get("oi_change_4h_pct", 0.0) or 0.0)
    obi_val = float(deriv_data.get("obi_20_level", 0.0) or 0.0)
    obi_status = str(deriv_data.get("obi_status", "BALANCED_BOOK"))
    cvd_trend = str(deriv_data.get("cvd_trend", "NEUTRAL"))
    cvd_method = str(deriv_data.get("cvd_method", "TRUE_TAKER_DELTA"))

    funding_summary = f"Funding 8h: {funding_pct:+.4f}% ({deriv_data.get('funding_regime', 'NEUTRAL')})"
    oi_regime_summary = f"OI Regime: {oi_regime} (Delta 4h: {oi_chg:+.2f}%)"
    obi_summary = f"OBI 20L: {obi_val:+.2f} ({obi_status})"
    cvd_summary = f"CVD ({cvd_method}): {cvd_trend} | Net EV: {ev_net_pct:+.2f}%"

    dev_score = int(dev_data.get("dev_score", 0)) if dev_data else 0

    prov, key, target_model, target_base_url = resolve_api_credentials(provider, api_key, model, base_url)
    has_api_key = bool(key and len(key.strip()) > 8)

    if has_api_key:
        try:
            start_ts = time.time()
            prompt = _build_prompt_for_mode(
                mode=mode,
                symbol=symbol,
                price=price,
                change_pct=change_pct,
                dec=dec,
                pattern=pattern,
                pattern_type=pattern_type,
                direction=direction,
                is_bearish=is_bearish,
                is_neutral=is_neutral,
                trade_validity=trade_validity,
                signal_strength=signal_strength,
                calibrated_prob_pct=calibrated_prob_pct,
                rsi=rsi,
                atr=atr,
                macd=macd,
                bb=bb,
                vol_anomaly=vol_anomaly,
                entry=maker_entry,
                tp1=tp1,
                tp2=tp2,
                sl=sl,
                rr=rr,
                ev_net_pct=ev_net_pct,
                swing_high=swing_high,
                swing_low=swing_low,
                dev_score=dev_score,
                funding_summary=funding_summary,
                oi_regime_summary=oi_regime_summary,
                obi_summary=obi_summary,
                cvd_summary=cvd_summary,
                mtf_bias=mtf_bias,
                htf_tf=htf_tf,
                custom_prompt=custom_prompt,
            )

            is_chat = (mode == "chat")
            ai_res = await _call_llm(
                provider=prov,
                api_key=key,
                model=target_model,
                base_url=target_base_url,
                prompt=prompt,
                json_format=not is_chat,
            )
            latency = int((time.time() - start_ts) * 1000)

            if is_chat:
                return {
                    "mode": "chat",
                    "answer": ai_res.get("text", ""),
                    "provider": prov,
                    "model": target_model,
                    "is_live_ai": True,
                    "latency_ms": latency,
                }

            ai_res["provider"] = prov
            ai_res["model"] = target_model
            ai_res["is_live_ai"] = True
            ai_res["latency_ms"] = latency
            ai_res["mode"] = mode
            return ai_res
        except Exception as e:
            print(f"Peringatan: Panggilan AI ({prov}/{target_model}) gagal: {e}. Menggunakan Quantitative Fallback.")

    return _generate_heuristic_fallback(
        mode=mode,
        symbol=symbol,
        price=price,
        change_pct=change_pct,
        dec=dec,
        pattern=pattern,
        pattern_type=pattern_type,
        direction=direction,
        is_bearish=is_bearish,
        is_neutral=is_neutral,
        trade_validity=trade_validity,
        signal_strength=signal_strength,
        calibrated_prob_pct=calibrated_prob_pct,
        rsi=rsi,
        atr=atr,
        macd=macd,
        bb=bb,
        vol_anomaly=vol_anomaly,
        entry=maker_entry,
        tp1=tp1,
        tp2=tp2,
        sl=sl,
        rr=rr,
        ev_net_pct=ev_net_pct,
        swing_high=swing_high,
        swing_low=swing_low,
        dev_score=dev_score,
        funding_summary=funding_summary,
        oi_regime_summary=oi_regime_summary,
        obi_summary=obi_summary,
        cvd_summary=cvd_summary,
        mtf_bias=mtf_bias,
        htf_tf=htf_tf,
        custom_prompt=custom_prompt,
        prov=prov,
        target_model=target_model,
    )


def _build_prompt_for_mode(
    mode: str,
    symbol: str,
    price: float,
    change_pct: float,
    dec: int,
    pattern: str,
    pattern_type: str,
    direction: str,
    is_bearish: bool,
    is_neutral: bool,
    trade_validity: str,
    signal_strength: int,
    calibrated_prob_pct: float,
    rsi: float,
    atr: float,
    macd: dict,
    bb: dict,
    vol_anomaly: bool,
    entry: float,
    tp1: float,
    tp2: float,
    sl: float,
    rr: float,
    ev_net_pct: float,
    swing_high: float,
    swing_low: float,
    dev_score: int,
    funding_summary: str,
    oi_regime_summary: str,
    obi_summary: str,
    cvd_summary: str,
    mtf_bias: str,
    htf_tf: Optional[str],
    custom_prompt: str = None,
) -> str:
    """Menyusun prompt analitik dinamis sesuai arah (LONG / SHORT / NEUTRAL) & data derivatif bersih."""
    pos_str = "WAIT / NEUTRAL (No Trade)" if is_neutral else ("SHORT / SELL (Jual)" if is_bearish else "LONG / BUY (Beli)")
    tf_note = f" (Konteks HTF {htf_tf})" if htf_tf else ""
    context = f"""
DATA PASAR REAL-TIME{tf_note}:
- Aset: {symbol} | Harga Saat Ini: ${price:,.{dec}f} ({change_pct:+.2f}%)
- Keputusan Mesin Kuantitatif: {direction} ({pos_str}) | Validitas: {trade_validity}
- Kekuatan Sinyal: {signal_strength}/100 | Probabilitas Terkalibrasi: {calibrated_prob_pct:.1f}% | Net EV: {ev_net_pct:+.2f}%
- Bias Pola: {pattern_type} | Pola Geometris: {pattern} | Tren HTF (MTF): {mtf_bias}
- Indikator Momentum: RSI={rsi:.2f}, ATR={atr:.{dec}f}, Volume Anomaly={vol_anomaly}
- MACD: {macd.get('macd', 0)}, Signal: {macd.get('signal', 0)}, Hist: {macd.get('histogram', 0)}
- Bollinger Bands: Upper=${bb.get('upper', 0)}, Mid=${bb.get('middle', 0)}, Lower=${bb.get('lower', 0)}
- Level Kunci: Swing High=${swing_high:,.{dec}f}, Swing Low=${swing_low:,.{dec}f}
- Rencana Eksekusi Struktural: Entry=${entry:,.{dec}f}, TP1=${tp1:,.{dec}f}, TP2=${tp2:,.{dec}f}, SL=${sl:,.{dec}f}, Net R:R=1:{rr}
- Derivatif & Orderflow MEXC: {funding_summary} | {oi_regime_summary} | {obi_summary} | {cvd_summary}
- Skor Ekosistem Developer GitHub: {dev_score}/100
"""

    if mode == "scalping":
        # Contoh JSON dinamis mengikuti arah aktual (menghilangkan anchoring bias LONG!)
        if is_neutral:
            ex_bias = "NEUTRAL"
            ex_tp1 = round(swing_high, dec)
            ex_tp2 = round(swing_low, dec)
            ex_sl = round(sl, dec)
            dir_rule = "Status saat ini NEUTRAL / WAIT: fokus pada level pemicu breakout atas & breakdown bawah sebelum masuk posisi."
        elif is_bearish:
            ex_bias = "SHORT"
            ex_tp1 = round(tp1 if tp1 < entry else (price - atr * 0.9), dec)
            ex_tp2 = round(tp2 if tp2 < ex_tp1 else (price - atr * 1.8), dec)
            ex_sl = round(sl if sl > entry else (price + atr * 0.75), dec)
            dir_rule = "Arah saat ini SHORT: wajib pastikan take_profit_2 < take_profit_1 < entry < stop_loss_tight."
        else:
            ex_bias = "LONG"
            ex_tp1 = round(tp1 if tp1 > entry else (price + atr * 0.9), dec)
            ex_tp2 = round(tp2 if tp2 > ex_tp1 else (price + atr * 1.8), dec)
            ex_sl = round(sl if sl < entry else (price - atr * 0.75), dec)
            dir_rule = "Arah saat ini LONG: wajib pastikan stop_loss_tight < entry < take_profit_1 < take_profit_2."

        return f"""{context}
Tugas: Buat analisis strategi SCALPING (Timeframe 1m - 15m) untuk aset {symbol}.
Aturan arah wajib: {dir_rule}
Jawab dalam Bahasa Indonesia dengan format JSON persis:
{{
  "headline": "Ringkasan setup scalping 1 kalimat",
  "scalp_bias": "{ex_bias}",
  "execution_trigger": "Kondisi pemicu eksekusi order atau kondisi tunggu konfirmasi",
  "entry_zone": {{"min": {round(entry - atr * 0.15, dec)}, "max": {round(entry + atr * 0.15, dec)}}},
  "take_profit_1": {ex_tp1},
  "take_profit_2": {ex_tp2},
  "stop_loss_tight": {ex_sl},
  "volume_verdict": "Penjelasan orderflow CVD, OBI & lonjakan volume",
  "invalidation_condition": "Kondisi yang langsung membatalkan setup scalping",
  "tips": ["Tip 1 manajemen eksekusi", "Tip 2 slippage/spread"]
}}
"""

    elif mode == "swing":
        fib_rng = max(1e-9, swing_high - swing_low)
        return f"""{context}
Tugas: Buat analisis strategi SWING TRADING (berbasis struktur {htf_tf or '4H'}) untuk aset {symbol}.
Jawab dalam Bahasa Indonesia dengan format JSON persis:
{{
  "headline": "Judul rencana swing trade komprehensif",
  "swing_bias": "{'NEUTRAL' if is_neutral else ('BEARISH' if is_bearish else 'BULLISH')}",
  "key_support_zone": {{"level1": {round(swing_low, dec)}, "level2": {round(swing_low - atr, dec)}}},
  "key_resistance_zone": {{"level1": {round(swing_high, dec)}, "level2": {round(swing_high + atr, dec)}}},
  "fibonacci_levels": {{
    "fib_0382": {round(swing_low + fib_rng * 0.382, dec)},
    "fib_0500": {round(swing_low + fib_rng * 0.500, dec)},
    "fib_0618": {round(swing_low + fib_rng * 0.618, dec)}
  }},
  "entry_strategy": "Penjelasan di mana dan bagaimana melakukan entry bertahap atau menunggu konfirmasi",
  "trailing_stop_rule": "Aturan menggeser stop loss untuk mengamankan profit",
  "target_swing_tp": {round(tp2, dec)},
  "risk_reward": "1:{rr}",
  "catalyst_watchlist": ["Katalis derivatif/OI/funding", "Katalis struktur HTF"]
}}
"""

    elif mode == "investing":
        return f"""{context}
Tugas: Buat analisis fundamental, likuiditas derivatif & alokasi INVESTASI JANGKA PANJANG (berbasis struktur {htf_tf or '1D'}) untuk aset {symbol}.
Jawab dalam Bahasa Indonesia dengan format JSON persis:
{{
  "headline": "Thesis investasi jangka panjang",
  "verdict": "{'HOLD' if is_neutral else ('REDUCE' if is_bearish else 'ACCUMULATE')}",
  "macro_impact_analysis": "Analisis objektif struktur likuiditas, posisi derivatif (Funding/OI), dan tren harian {htf_tf or '1D'}",
  "dev_ecosystem_health": "Interpretasi skor aktivitas developer GitHub ({dev_score}/100)",
  "dca_accumulation_tiers": [
    {{"tier": "Tier 1 (Current Entry)", "price_target": {round(price * 0.97, dec)}, "allocation_pct": 30}},
    {{"tier": "Tier 2 (Strong Support)", "price_target": {round(swing_low, dec)}, "allocation_pct": 40}},
    {{"tier": "Tier 3 (Deep Value Panic)", "price_target": {round(swing_low * 0.90, dec)}, "allocation_pct": 30}}
  ],
  "target_12m_valuation": {round(price * 1.25, dec)},
  "primary_risks": ["Risiko likuiditas & deleveraging derivatif", "Risiko korelasi BTC & volatilitas kripto"]
}}
"""

    elif mode == "scenarios":
        return f"""{context}
Tugas: Buat simulasi MULTI-SKENARIO KUANTITATIF (Bullish, Base, Bearish) untuk aset {symbol}.
Jawab dalam Bahasa Indonesia dengan format JSON persis:
{{
  "headline": "Simulasi Probabilitas 3 Skenario Pasar",
  "bull_case": {{
    "probability_pct": {35 if is_neutral else (20 if is_bearish else 55)},
    "target_price": {round(swing_high + atr * 1.5, dec)},
    "catalyst": "Katalis pemicu reli penguatan",
    "action": "Tindakan trading yang disarankan jika terjadi"
  }},
  "base_case": {{
    "probability_pct": {40 if is_neutral else 30},
    "target_range": "{round(price * 0.985, dec)} - {round(price * 1.015, dec)}",
    "catalyst": "Katalis konsolidasi / pergerakan sideways",
    "action": "Strategi wait & see / range-bound"
  }},
  "bear_case": {{
    "probability_pct": {25 if is_neutral else (50 if is_bearish else 15)},
    "target_price": {round(swing_low - atr * 1.5, dec)},
    "catalyst": "Katalis pemicu breakdown & koreksi",
    "invalidation_level": {round(swing_low, dec)},
    "action": "Rencana cut loss & proteksi modal"
  }},
  "recommended_overall_posture": "Postur portofolio keseluruhan (Defensif / Terukur / Selektif)"
}}
"""

    elif mode == "chat":
        user_query = custom_prompt or "Bagaimana pandangan analitik Anda terhadap kondisi aset ini saat ini?"
        return f"""{context}
Pertanyaan Trader: "{user_query}"

Jawab pertanyaan di atas secara tajam, objektif, profesional, dan berbasis data kuantitatif yang tercantum di atas dalam Bahasa Indonesia.
Jika status adalah NEUTRAL / WAIT, katakan jujur bahwa trader disarankan menunggu konfirmasi daripada memaksa masuk pasar.
"""

    else:
        return f"""{context}
Tugas: Buat ringkasan eksekutif 3-layer (Teknikal + MTF, Orderflow MEXC, dan Manajemen Risiko) untuk aset {symbol}.
Jawab dalam Bahasa Indonesia dengan format JSON persis:
{{
  "headline": "Ringkasan singkat setup",
  "verdict": "{'NEUTRAL' if is_neutral else ('BEARISH' if is_bearish else 'BULLISH')}",
  "confidence": {signal_strength},
  "key_points": ["Poin 1", "Poin 2", "Poin 3"],
  "summary_text": "Deskripsi naratif 2 paragraf yang padat dan jujur",
  "parameters": {{
    "entry": {round(entry, dec)},
    "tp": {round(tp2, dec)},
    "sl": {round(sl, dec)},
    "risk_reward": "1:{rr}",
    "rsi": {rsi},
    "funding_summary": "{funding_summary}"
  }}
}}
"""


def _generate_heuristic_fallback(
    mode: str,
    symbol: str,
    price: float,
    change_pct: float,
    dec: int,
    pattern: str,
    pattern_type: str,
    direction: str,
    is_bearish: bool,
    is_neutral: bool,
    trade_validity: str,
    signal_strength: int,
    calibrated_prob_pct: float,
    rsi: float,
    atr: float,
    macd: dict,
    bb: dict,
    vol_anomaly: bool,
    entry: float,
    tp1: float,
    tp2: float,
    sl: float,
    rr: float,
    ev_net_pct: float,
    swing_high: float,
    swing_low: float,
    dev_score: int,
    funding_summary: str,
    oi_regime_summary: str,
    obi_summary: str,
    cvd_summary: str,
    mtf_bias: str,
    htf_tf: Optional[str],
    custom_prompt: str = None,
    prov: str = "gemini",
    target_model: str = "local-heuristic",
) -> dict:
    """
    Fallback Kuantitatif Lokal yang jujur, menghormati mode NEUTRAL / WAIT,
    dan memisahkan narasi derivatif MEXC dari narasi makro Fed/CPI.
    """
    is_bullish = (not is_bearish) and (not is_neutral)
    verdict = "NEUTRAL" if is_neutral else ("BEARISH" if is_bearish else "BULLISH")
    confidence = int(max(0, min(100, signal_strength)))

    base_meta = {
        "provider": prov,
        "model": "Local Quantitative Engine (Calibrated)",
        "is_live_ai": False,
        "latency_ms": 1,
        "mode": mode,
    }

    if mode == "scalping":
        entry_offset = atr * 0.15
        if is_neutral:
            scalp_bias = "NEUTRAL"
            s_tp1 = round(swing_high, dec)
            s_tp2 = round(swing_low, dec)
            s_sl = round(sl, dec)
            exec_trigger = (
                f"MODE WAIT ({trade_validity}): Jangan paksa entry di area chop. "
                f"Tunggu close terkonfirmasi menembus resistance ${swing_high:,.{dec}f} (LONG) atau support ${swing_low:,.{dec}f} (SHORT)."
            )
            inv_cond = "Setup belum aktif; tetap di pinggir pasar hingga skor konfluensi >= 22 dan alignment >= 55%."
        elif is_bearish:
            scalp_bias = "STRONG_SHORT" if vol_anomaly else "SHORT"
            s_tp1 = round(tp1 if tp1 < entry else (price - atr * 0.9), dec)
            s_tp2 = round(tp2 if tp2 < s_tp1 else (price - atr * 1.8), dec)
            s_sl = round(sl if sl > entry else (price + atr * 0.75), dec)
            exec_trigger = f"Eksekusi Limit SHORT di sekitar ${entry:,.{dec}f} saat konfirmasi rejection dengan tekanan jual ({cvd_summary})."
            inv_cond = f"Candle penutupan menembus ke atas Protected SL Fair Price ${s_sl:,.{dec}f}."
        else:
            scalp_bias = "STRONG_LONG" if vol_anomaly else "LONG"
            s_tp1 = round(tp1 if tp1 > entry else (price + atr * 0.9), dec)
            s_tp2 = round(tp2 if tp2 > s_tp1 else (price + atr * 1.8), dec)
            s_sl = round(sl if sl < entry else (price - atr * 0.75), dec)
            exec_trigger = f"Eksekusi Limit LONG di sekitar ${entry:,.{dec}f} saat konfirmasi akumulasi ({cvd_summary})."
            inv_cond = f"Candle penutupan menembus ke bawah Protected SL Fair Price ${s_sl:,.{dec}f}."

        return {
            **base_meta,
            "headline": f"Setup Scalping {scalp_bias} pada {symbol} ({trade_validity})",
            "scalp_bias": scalp_bias,
            "execution_trigger": exec_trigger,
            "entry_zone": {
                "min": round(entry - entry_offset, dec),
                "max": round(entry + entry_offset, dec),
            },
            "take_profit_1": s_tp1,
            "take_profit_2": s_tp2,
            "stop_loss_tight": s_sl,
            "volume_verdict": f"{obi_summary} | {cvd_summary}. " + ("Lonjakan volume >1.5x SMA20 terdeteksi." if vol_anomaly else "Volume bergerak normal."),
            "invalidation_condition": inv_cond,
            "tips": [
                "Gunakan Maker Limit (0% Fee) di zona entry struktural daripada mengejar harga market.",
                "Pindahkan Stop Loss ke Breakeven segera setelah TP1 (50% posisi) tercapai.",
            ],
        }

    elif mode == "swing":
        fib_range = max(1e-9, swing_high - swing_low)
        swing_tf_label = htf_tf or "4H"
        swing_bias = "NEUTRAL" if is_neutral else ("BEARISH" if is_bearish else "BULLISH")
        if is_neutral:
            entry_strategy = (
                f"Struktur {swing_tf_label} berada di fase konsolidasi/transisi ({trade_validity}). "
                f"Tunggu pengujian ulang Support ${swing_low:,.{dec}f} atau Resistance ${swing_high:,.{dec}f} sebelum masuk posisi swing."
            )
            trailing_rule = f"Belum ada posisi aktif. Gunakan SL struktural di luar swing {swing_tf_label} setelah konfirmasi breakout."
        elif is_bearish:
            entry_strategy = (
                f"Berdasarkan struktur {swing_tf_label} (HTF bias: {mtf_bias}), fokus pada Short di area retest resistance "
                f"${swing_high:,.{dec}f} atau Golden Pocket Fib 0.618 (${swing_low + fib_range * 0.618:,.{dec}f})."
            )
            trailing_rule = f"Trailing stop 1.5x ATR {swing_tf_label} (${atr * 1.5:,.{dec}f}) di atas swing high terakhir."
        else:
            entry_strategy = (
                f"Berdasarkan struktur {swing_tf_label} (HTF bias: {mtf_bias}), akumulasi bertahap pada pullback ke "
                f"Golden Pocket Fib 0.618 (${swing_low + fib_range * 0.618:,.{dec}f}) atau support ${swing_low:,.{dec}f}."
            )
            trailing_rule = f"Trailing stop 1.5x ATR {swing_tf_label} (${atr * 1.5:,.{dec}f}) di bawah swing low terakhir."

        return {
            **base_meta,
            "headline": f"Struktur Swing Trade ({swing_tf_label}) {symbol}: {pattern} | Bias {swing_bias}",
            "swing_bias": swing_bias,
            "key_support_zone": {
                "level1": round(swing_low, dec),
                "level2": round(max(0.0, swing_low - atr), dec),
            },
            "key_resistance_zone": {
                "level1": round(swing_high, dec),
                "level2": round(swing_high + atr, dec),
            },
            "fibonacci_levels": {
                "fib_0382": round(swing_low + fib_range * 0.382, dec),
                "fib_0500": round(swing_low + fib_range * 0.500, dec),
                "fib_0618": round(swing_low + fib_range * 0.618, dec),
            },
            "entry_strategy": entry_strategy,
            "trailing_stop_rule": trailing_rule,
            "target_swing_tp": round(tp2, dec),
            "risk_reward": f"1:{rr}",
            "catalyst_watchlist": [
                f"Konvergensi MACD Histogram ({macd.get('histogram', 0):+.4f}) & tren HTF {swing_tf_label} ({mtf_bias}).",
                f"Dinamika derivatif MEXC: {funding_summary} | {oi_regime_summary}.",
            ],
        }

    elif mode == "investing":
        inv_tf_label = htf_tf or "1D"
        inv_verdict = "HOLD" if is_neutral else ("REDUCE" if is_bearish else "ACCUMULATE")
        return {
            **base_meta,
            "headline": f"Thesis Alokasi Jangka Panjang ({inv_tf_label}) & Likuiditas Derivatif {symbol}",
            "verdict": inv_verdict,
            "macro_impact_analysis": (
                f"Pada struktur {inv_tf_label} (tren HTF: {mtf_bias}), kondisi derivatif MEXC mencatat {funding_summary}, "
                f"{oi_regime_summary}, serta kedalaman orderbook {obi_summary}. "
                f"Alokasi investasi sebaiknya dilakukan bertahap (DCA) di dekat support harian ${swing_low:,.{dec}f} sambil memantau rezim BTC."
            ),
            "dev_ecosystem_health": f"Skor aktivitas developer repositori berada pada level {dev_score}/100, mencerminkan konsistensi pemeliharaan protokol inti.",
            "dca_accumulation_tiers": [
                {"tier": "Tier 1 (Pullback Awal)", "price_target": round(price * 0.97, dec), "allocation_pct": 30},
                {"tier": f"Tier 2 (Support {inv_tf_label})", "price_target": round(swing_low, dec), "allocation_pct": 40},
                {"tier": "Tier 3 (Deep Value Zone)", "price_target": round(swing_low * 0.90, dec), "allocation_pct": 30},
            ],
            "target_12m_valuation": round(price * (1.35 if is_bullish else 1.15), dec),
            "primary_risks": [
                "Risiko deleveraging kontrak futures & perubahan ekstrem Funding Rate.",
                "Risiko korelasi kuat terhadap pergerakan makro Bitcoin (BTC_USDT).",
            ],
        }

    elif mode == "scenarios":
        bull_prob = 35 if is_neutral else (20 if is_bearish else 55)
        bear_prob = 25 if is_neutral else (55 if is_bearish else 15)
        base_prob = 100 - bull_prob - bear_prob

        return {
            **base_meta,
            "headline": f"Simulasi Multi-Skenario Kuantitatif {symbol} ({trade_validity})",
            "bull_case": {
                "probability_pct": bull_prob,
                "target_price": round(swing_high + atr * 1.8, dec),
                "catalyst": f"Breakout terkonfirmasi di atas ${swing_high:,.{dec}f} searah MTF ({mtf_bias}) dengan dukungan {cvd_summary}.",
                "action": "Aktifkan posisi LONG terukur dengan Maker Limit setelah retest level breakout.",
            },
            "base_case": {
                "probability_pct": base_prob,
                "target_range": f"${swing_low:,.{dec}f} - ${swing_high:,.{dec}f}",
                "catalyst": "Konsolidasi tanpa keunggulan statistik di tengah rentang harga.",
                "action": "Pertahankan mode WAIT (0% risiko) hingga harga menyentuh batas kuartil luar range.",
            },
            "bear_case": {
                "probability_pct": bear_prob,
                "target_price": round(max(0.0, swing_low - atr * 1.8), dec),
                "catalyst": f"Breakdown di bawah support ${swing_low:,.{dec}f} disertai distribusi volume jual.",
                "invalidation_level": round(swing_low, dec),
                "action": "Aktifkan proteksi SL Fair Price atau tunggu pullback ke resistance yang baru jebol untuk SHORT.",
            },
            "recommended_overall_posture": (
                "Defensif / WAIT (Hindari masuk sebelum keunggulan EV positif terkonfirmasi)"
                if is_neutral or ev_net_pct <= 0
                else "Terukur & Berdisiplin (Ikuti ukuran Half-Kelly terkalibrasi & Fair Price SL)."
            ),
        }

    elif mode == "chat":
        q = custom_prompt or "Bagaimana setup terbaik?"
        pos_label = "WAIT / NEUTRAL (Belum Layak Entry)" if is_neutral else ("SHORT / SELL" if is_bearish else "LONG / BUY")
        answer = (
            f"**Analisis Kuantitatif Terkalibrasi untuk {symbol}:**\n\n"
            f"Pada harga **${price:,.{dec}f}** ({change_pct:+.2f}%):\n\n"
            f"1. **Keputusan Mesin Sinyal:** Status **{pos_label}** (`{trade_validity}`), kekuatan sinyal **{signal_strength}/100**, "
            f"probabilitas terkalibrasi **{calibrated_prob_pct:.1f}%**, Net EV **{ev_net_pct:+.2f}%**, MTF Bias **{mtf_bias}**.\n"
            f"2. **Mikrostruktur MEXC:** {funding_summary} | {oi_regime_summary} | {obi_summary} | {cvd_summary}.\n"
            f"3. **Level Referensi Struktural:** Entry **${entry:,.{dec}f}**, TP1 **${tp1:,.{dec}f}**, TP2 **${tp2:,.{dec}f}**, "
            f"Protected SL **${sl:,.{dec}f}** (Net R:R 1:{rr}).\n"
            f"4. **Jawaban Pertanyaan:** Menanggapi *\"{q}\"*, rekomendasi objektif saat ini adalah "
            f"**{'Menunggu konfirmasi arah (WAIT) karena belum ada edge statistik yang cukup' if is_neutral else ('Fokus eksekusi Short terukur pada zona limit' if is_bearish else 'Fokus eksekusi Long terukur pada zona limit')}**."
        )
        return {**base_meta, "answer": answer}

    else:
        vol_text = "Tercatat lonjakan volume signifikan (>1.5x SMA-20)" if vol_anomaly else "Volume transaksi bergerak stabil"
        rsi_text = "oversold" if rsi < 35 else ("overbought" if rsi > 68 else "netral")

        pos_text = f"WAIT / NEUTRAL ({trade_validity})" if is_neutral else f"Posisi Direkomendasikan: {direction} ({trade_validity})"
        key_points = [
            f"Layer 1 & MTF: Pola **{pattern}** ({pattern_type}) | {pos_text} | Tren HTF **{mtf_bias}**. RSI {rsi:.1f} ({rsi_text}).",
            f"Layer 2 (Orderflow MEXC): `{funding_summary}` | `{oi_regime_summary}` | `{obi_summary}` | `{cvd_summary}`.",
            f"Eksekusi & Kalibrasi: Probabilitas terkalibrasi **{calibrated_prob_pct:.1f}%**, Net EV **{ev_net_pct:+.2f}%**, TP1 **${tp1:,.{dec}f}** / TP2 **${tp2:,.{dec}f}**, Protected SL **${sl:,.{dec}f}** (Net R:R 1:{rr}).",
        ]
        if dev_score > 0:
            key_points.append(f"Aktivitas developer ekosistem GitHub mencatat skor {dev_score}/100.")

        headline = (
            f"Mode WAIT ({trade_validity}) pada {symbol} — {pattern}"
            if is_neutral
            else f"Setup {verdict} ({direction}) Tervalidasi pada {symbol} — {pattern}"
        )
        summary_text = (
            f"{symbol} diperdagangkan pada ${price:,.{dec}f} ({change_pct:+.2f}%). "
            f"Orkestrator kuantitatif mencatat pola {pattern} dengan keputusan {pos_text} (kekuatan sinyal {signal_strength}/100, tren HTF {mtf_bias}). {vol_text}. "
            f"Data mikrostruktur MEXC ({funding_summary}, {obi_summary}, {cvd_summary}) bersama kalibrasi Bayesian menghasilkan probabilitas menang {calibrated_prob_pct:.1f}% "
            f"dengan estimasi Net EV {ev_net_pct:+.2f}% (Net R:R 1:{rr})."
        )

        return {
            **base_meta,
            "headline": headline,
            "verdict": verdict,
            "confidence": confidence,
            "key_points": key_points,
            "summary_text": summary_text,
            "parameters": {
                "entry": round(entry, dec),
                "tp": round(tp2, dec),
                "tp1": round(tp1, dec),
                "tp2": round(tp2, dec),
                "sl": round(sl, dec),
                "sl_trigger_type": "FAIR_PRICE",
                "risk_reward": f"1:{rr}",
                "rsi": rsi,
                "funding_summary": funding_summary,
                "oi_regime_summary": oi_regime_summary,
                "obi_summary": obi_summary,
                "mexc_derivatives": f"{funding_summary} | {obi_summary}",
                "direction": direction,
                "trade_validity": trade_validity,
            },
        }


async def generate_ai_narrative(
    asset_data: dict,
    technical_data: dict,
    dev_data: dict = None,
    macro_data: dict = None,
) -> dict:
    return await generate_ai_analysis(
        mode="overview",
        asset_data=asset_data,
        technical_data=technical_data,
        dev_data=dev_data,
        macro_data=macro_data,
    )
