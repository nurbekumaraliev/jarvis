"""Qo'shimcha bepul AI xizmatlari (zaxira miya). Hammasi OpenAI uslubidagi API bilan ishlaydi.

Bitta jadval — undan llm.CATALOG, settings.DEFAULTS, Integratsiyalar kartalari, tekshiruv tugmalari va
saqlashga ruxsat ro'yxati avtomatik yasaladi. Yangi xizmat qo'shish uchun faqat shu jadvalga qator qo'shing.

Maydonlar:
  base_url   — standart manzil. Bo'sh bo'lsa, egasi saytdagi hujjatdan «Base URL» ni kartaga yozadi.
  keyless    — kalit shart emas, kartada faqat «Yoqish» bosiladi.
  models     — boshlang'ich modellar. discover=True bo'lsa, Jarvis xizmatning /models ro'yxatidan
               o'zi eng mosini tanlaydi (model nomlari tez-tez o'zgaradi).
  prefer     — /models ro'yxatidan tanlashda nomida shu bo'laklar bor modellar birinchi
               (masalan ":free" — faqat bepul modellar, pul/kredit yemasin).
  only_prefer — True bo'lsa, faqat prefer'ga mos modellar olinadi (pullik modelga tasodifan o'tmaslik uchun).
  production — False: mijozlar suhbati (AI sotuvchi) bu xizmatga yuborilmaydi (bepul reja so'rovlardan
               AI o'rgatishda foydalanadi, sinov kaliti yoki shartlari noma'lum).
"""
from __future__ import annotations

from typing import Any

GROUP = "Qo'shimcha bepul AI (zaxira miya)"

# (id, nom, kalit olinadigan sahifa, qisqa izoh, sozlamalar)
EXTRA: list[dict[str, Any]] = [
    # ---- Bepul, karta so'ramaydi ----
    {"id": "cohere", "title": "Cohere", "key_url": "https://dashboard.cohere.com/api-keys",
     "base_url": "https://api.cohere.ai/compatibility/v1",
     "models": ["command-a-03-2025", "command-r-plus-08-2024", "command-r7b-12-2024"],
     "fast_models": ["command-r7b-12-2024", "command-a-03-2025"], "discover": True, "prefer": ["command-a", "command-r"],
     "only_prefer": True, "production": False, "desc": "Bepul sinov kaliti (oyiga ~1000 so'rov)."},
    {"id": "github_models", "title": "GitHub Models", "key_url": "https://github.com/settings/personal-access-tokens",
     "base_url": "https://models.github.ai/inference",
     "models": ["openai/gpt-4.1", "openai/gpt-4.1-mini", "deepseek/deepseek-v3-0324"],
     "fast_models": ["openai/gpt-4.1-mini", "openai/gpt-4.1-nano"], "discover": False, "production": False,
     "desc": "GitHub tokeni bilan GPT-4.1 va boshqalar bepul (kunlik limit kichik).",
     "steps_extra": ["Token yaratishda «Permissions» → «Models» → «Read-only» ni tanlang."]},
    {"id": "sambanova", "title": "SambaNova", "key_url": "https://cloud.sambanova.ai/apis",
     "base_url": "https://api.sambanova.ai/v1",
     "models": ["DeepSeek-V3.1", "Meta-Llama-3.3-70B-Instruct", "Llama-4-Maverick-17B-128E-Instruct"],
     "fast_models": ["Meta-Llama-3.1-8B-Instruct", "Meta-Llama-3.3-70B-Instruct"], "discover": True,
     "prefer": ["deepseek-v3", "gpt-oss", "llama-4", "llama-3.3-70b", "qwen3"], "production": False,
     "desc": "Juda tez javob beradi."},
    {"id": "zai", "title": "Z.AI (GLM)", "key_url": "https://z.ai/manage-apikey/apikey-list",
     "base_url": "https://api.z.ai/api/paas/v4",
     "models": ["glm-4.5-flash", "glm-4.7-flash"], "fast_models": ["glm-4.5-flash"], "discover": True,
     "prefer": ["flash"], "only_prefer": True, "production": False, "desc": "GLM «flash» modellari bepul."},
    {"id": "opencode_zen", "title": "OpenCode Zen", "key_url": "https://opencode.ai/auth",
     "base_url": "https://opencode.ai/zen/v1", "models": [], "fast_models": [], "discover": True,
     "prefer": ["free"], "only_prefer": True, "production": False, "desc": "Bepul modellari bor."},
    {"id": "ollama_cloud", "title": "Ollama Cloud", "key_url": "https://ollama.com/settings/keys",
     "base_url": "https://ollama.com/v1",
     "models": ["gpt-oss:120b", "deepseek-v3.1:671b", "qwen3-coder:480b"], "fast_models": ["gpt-oss:20b"],
     "discover": True, "prefer": ["gpt-oss:120b", "deepseek", "qwen3", "kimi", "glm"], "production": False,
     "desc": "Katta modellar internet orqali (kompyuterni qiynamaydi)."},
    {"id": "huggingface", "title": "Hugging Face", "key_url": "https://huggingface.co/settings/tokens",
     "base_url": "https://router.huggingface.co/v1",
     "models": ["openai/gpt-oss-120b", "Qwen/Qwen3-235B-A22B-Instruct-2507", "deepseek-ai/DeepSeek-V3.1"],
     "fast_models": ["openai/gpt-oss-20b"], "discover": False, "production": False,
     "desc": "Oyiga kichik bepul kredit."},
    {"id": "agnes", "title": "Agnes AI", "key_url": "https://platform.agnes-ai.com/settings/apiKeys",
     "base_url": "", "models": [], "fast_models": [], "discover": True, "production": False, "desc": ""},
    {"id": "chutes", "title": "Chutes", "key_url": "https://chutes.ai/", "base_url": "https://llm.chutes.ai/v1",
     "models": ["deepseek-ai/DeepSeek-V3.1", "Qwen/Qwen3-235B-A22B-Instruct-2507"], "fast_models": [],
     "discover": True, "prefer": ["deepseek-v3", "qwen3", "glm", "kimi", "gpt-oss"], "production": False, "desc": ""},
    {"id": "pollinations", "title": "Pollinations", "key_url": "https://pollinations.ai/",
     "base_url": "https://text.pollinations.ai/openai", "keyless": True,
     "models": ["openai", "mistral"], "fast_models": ["openai"], "discover": False, "production": False,
     "desc": "Kalitsiz ishlaydi (kalit bo'lsa limit kattaroq)."},
    {"id": "requesty", "title": "Requesty", "key_url": "https://app.requesty.ai/",
     "base_url": "https://router.requesty.ai/v1", "models": [], "fast_models": [], "discover": True,
     "prefer": ["free"], "only_prefer": True, "production": False, "desc": ""},
    {"id": "routeway", "title": "Routeway", "key_url": "https://routeway.ai/",
     "base_url": "https://api.routeway.ai/v1", "models": [], "fast_models": [], "discover": True,
     "prefer": [":free", "free"], "only_prefer": True, "production": False, "desc": ""},
    {"id": "aihubmix", "title": "AIHubMix", "key_url": "https://aihubmix.com/",
     "base_url": "https://aihubmix.com/v1", "models": [], "fast_models": [], "discover": True,
     "prefer": ["free"], "only_prefer": True, "production": False, "desc": ""},
    {"id": "meganova", "title": "MegaNova AI", "key_url": "https://meganova.ai/",
     "base_url": "https://api.meganova.ai/v1", "models": [], "fast_models": [], "discover": True,
     "prefer": ["free", "deepseek", "qwen3", "llama"], "production": False, "desc": ""},
    {"id": "xai", "title": "xAI (Grok)", "key_url": "https://console.x.ai/", "base_url": "https://api.x.ai/v1",
     "models": ["grok-4-fast", "grok-3-mini"], "fast_models": ["grok-3-mini"], "discover": True,
     "prefer": ["fast", "mini"], "production": False, "desc": "Bepul kredit bo'lsa ishlaydi."},
    {"id": "axforge", "title": "AxForge", "key_url": "https://console.axforge.ai/", "base_url": "",
     "models": [], "fast_models": [], "discover": True, "production": False, "desc": ""},
    {"id": "gonka", "title": "Gonka Broker", "key_url": "https://app.gonkabroker.com/signup", "base_url": "",
     "models": [], "fast_models": [], "discover": True, "production": False, "desc": ""},
    {"id": "runcrate", "title": "Runcrate", "key_url": "https://www.runcrate.ai/dashboard/api-keys", "base_url": "",
     "models": [], "fast_models": [], "discover": True, "production": False, "desc": ""},
    {"id": "aionlabs", "title": "Aion Labs", "key_url": "https://www.aionlabs.ai/app/api-keys/",
     "base_url": "https://api.aionlabs.ai/v1", "models": ["aion-labs/aion-1.0-mini"], "fast_models": [],
     "discover": True, "production": False, "desc": "Kuniga ~20 ming token — oxirgi zaxira."},
    # ---- Bepul, lekin karta so'raydi ----
    {"id": "cerebras", "title": "Cerebras", "key_url": "https://cloud.cerebras.ai",
     "base_url": "https://api.cerebras.ai/v1",
     "models": ["gpt-oss-120b", "qwen-3-235b-a22b-instruct-2507", "llama-3.3-70b"],
     "fast_models": ["llama3.1-8b", "gpt-oss-120b"], "discover": True,
     "prefer": ["gpt-oss-120b", "qwen-3-235b", "glm", "llama-3.3-70b"], "production": False,
     "desc": "Dunyodagi eng tez javoblardan biri."},
    {"id": "nous", "title": "Nous Portal", "key_url": "https://portal.nousresearch.com/",
     "base_url": "https://inference-api.nousresearch.com/v1", "models": ["Hermes-4-405B", "Hermes-4-70B"],
     "fast_models": ["Hermes-4-70B"], "discover": True, "production": False, "desc": ""},
    {"id": "hetzner", "title": "Hetzner Inference", "key_url": "https://console.hetzner.com/", "base_url": "",
     "models": [], "fast_models": [], "discover": True, "production": False, "desc": ""},
    # ---- Bepul kredit (tugasa to'xtaydi) ----
    {"id": "vercel", "title": "Vercel AI Gateway", "key_url": "https://vercel.com/ai-gateway",
     "base_url": "https://ai-gateway.vercel.sh/v1", "models": ["openai/gpt-oss-120b", "google/gemini-2.5-flash"],
     "fast_models": ["openai/gpt-oss-20b"], "discover": False, "production": False, "desc": "Oyiga ~5$ bepul kredit."},
    {"id": "inferbase", "title": "Inferbase", "key_url": "https://inferbase.ai/", "base_url": "",
     "models": [], "fast_models": [], "discover": True, "production": False, "desc": ""},
    {"id": "bytez", "title": "Bytez", "key_url": "https://bytez.com/", "base_url": "https://api.bytez.com/models/v2/openai/v1",
     "models": [], "fast_models": [], "discover": True, "prefer": ["qwen3", "llama", "gpt-oss"], "production": False,
     "desc": ""},
    {"id": "fireworks", "title": "Fireworks AI", "key_url": "https://fireworks.ai/account/api-keys",
     "base_url": "https://api.fireworks.ai/inference/v1",
     "models": ["accounts/fireworks/models/gpt-oss-120b", "accounts/fireworks/models/deepseek-v3p1"],
     "fast_models": ["accounts/fireworks/models/gpt-oss-20b"], "discover": True,
     "prefer": ["gpt-oss-120b", "deepseek-v3", "qwen3", "kimi"], "production": False, "desc": ""},
    {"id": "hyperbolic", "title": "Hyperbolic", "key_url": "https://app.hyperbolic.ai/",
     "base_url": "https://api.hyperbolic.xyz/v1", "models": ["openai/gpt-oss-120b", "deepseek-ai/DeepSeek-V3"],
     "fast_models": [], "discover": True, "prefer": ["gpt-oss-120b", "deepseek-v3", "qwen3", "llama-3.3-70b"],
     "production": False, "desc": ""},
    {"id": "scaleway", "title": "Scaleway", "key_url": "https://console.scaleway.com/generative-api/models",
     "base_url": "https://api.scaleway.ai/v1",
     "models": ["gpt-oss-120b", "llama-3.3-70b-instruct", "qwen3-235b-a22b-instruct-2507"],
     "fast_models": ["mistral-small-3.2-24b-instruct-2506"], "discover": True,
     "prefer": ["gpt-oss-120b", "qwen3", "llama-3.3-70b", "mistral"], "production": True,
     "desc": "Yevropa xizmati, ma'lumotni AI o'rgatishga ishlatmaydi."},
    {"id": "alibaba", "title": "Alibaba Qwen", "key_url": "https://modelstudio.console.alibabacloud.com/",
     "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
     "models": ["qwen-plus", "qwen-max", "qwen-turbo"], "fast_models": ["qwen-turbo", "qwen-flash"],
     "discover": False, "production": False, "desc": "Yangi akkauntga bepul token beriladi."},
    {"id": "upstage", "title": "Upstage", "key_url": "https://console.upstage.ai/api-keys",
     "base_url": "https://api.upstage.ai/v1", "models": ["solar-pro2", "solar-mini"], "fast_models": ["solar-mini"],
     "discover": False, "production": False, "desc": ""},
    {"id": "regolo", "title": "Regolo.ai", "key_url": "https://dashboard.regolo.ai/", "base_url": "https://api.regolo.ai/v1",
     "models": [], "fast_models": [], "discover": True, "prefer": ["gpt-oss", "llama-3.3-70b", "qwen3"],
     "production": False, "desc": ""},
    {"id": "inception", "title": "Inception Labs", "key_url": "https://platform.inceptionlabs.ai/",
     "base_url": "https://api.inceptionlabs.ai/v1", "models": ["mercury"], "fast_models": ["mercury"],
     "discover": False, "production": False, "desc": ""},
    # ---- Xitoy xizmatlari ----
    {"id": "zhipu", "title": "Zhipu BigModel", "key_url": "https://open.bigmodel.cn/usercenter/apikeys",
     "base_url": "https://open.bigmodel.cn/api/paas/v4", "models": ["glm-4.5-flash", "glm-4-flash-250414"],
     "fast_models": ["glm-4-flash-250414"], "discover": False, "production": False, "desc": "GLM «flash» bepul."},
    {"id": "siliconflow", "title": "SiliconFlow", "key_url": "https://cloud.siliconflow.cn/account/ak",
     "base_url": "https://api.siliconflow.cn/v1", "models": ["Qwen/Qwen3-8B", "THUDM/GLM-4-9B-0414"],
     "fast_models": ["Qwen/Qwen3-8B"], "discover": False, "production": False, "desc": "Kichik modellar bepul."},
    {"id": "modelscope", "title": "ModelScope", "key_url": "https://modelscope.cn/my/myaccesstoken",
     "base_url": "https://api-inference.modelscope.cn/v1",
     "models": ["Qwen/Qwen3-235B-A22B-Instruct-2507", "deepseek-ai/DeepSeek-V3.1"], "fast_models": [],
     "discover": False, "production": False, "desc": "Kuniga ~2000 bepul so'rov."},
    {"id": "moark", "title": "Moark", "key_url": "https://moark.com/", "base_url": "",
     "models": [], "fast_models": [], "discover": True, "production": False, "desc": ""},
    # ---- Kalit kerak emas ----
    {"id": "kilo", "title": "Kilo Code", "key_url": "https://kilo.ai/", "base_url": "", "keyless": True,
     "models": [], "fast_models": [], "discover": True, "prefer": ["free"], "only_prefer": True,
     "production": False, "desc": ""},
    {"id": "ovh", "title": "OVHcloud AI Endpoints", "key_url": "https://endpoints.ai.cloud.ovh.net/",
     "base_url": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1", "keyless": True,
     "models": ["gpt-oss-120b", "Meta-Llama-3_3-70B-Instruct", "Qwen3-32B"], "fast_models": ["gpt-oss-20b"],
     "discover": True, "prefer": ["gpt-oss-120b", "llama-3_3-70b", "qwen3"], "production": False,
     "desc": "Kalitsiz (daqiqasiga 2 so'rov), kalit bilan ko'proq."},
    {"id": "llm7", "title": "LLM7.io", "key_url": "https://token.llm7.io/", "base_url": "https://api.llm7.io/v1",
     "keyless": True, "models": [], "fast_models": [], "discover": True,
     "prefer": ["gpt-oss", "deepseek", "qwen", "mistral", "gpt"], "production": False, "desc": "Kalitsiz ishlaydi."},
    # ---- 2026-12-04 qo'shilgan (awesome-free-llm-apis ro'yxatlaridan; karta so'ramaydi) ----
    {"id": "anyapi", "title": "AnyAPI", "key_url": "https://anyapi.ai", "base_url": "https://api.anyapi.ai/v1",
     "models": ["meta-llama/llama-3.3-70b-instruct"], "fast_models": [], "discover": True,
     "prefer": ["free", "llama-3.3-70b", "qwen3", "qwq"], "production": False,
     "desc": "Bepul: daqiqasiga 20, kuniga 200 so'rov. Karta kerak emas."},
    {"id": "airforce", "title": "Api.Airforce", "key_url": "https://api.airforce", "base_url": "https://api.airforce/v1",
     "models": ["gpt-oss-120b"], "fast_models": ["gpt-oss-20b"], "discover": True,
     "prefer": ["gpt-oss-120b", "glm", "gemma"], "production": False, "desc": "Doimiy bepul, kichik limit."},
    {"id": "unorouter", "title": "UnoRouter", "key_url": "https://unorouter.com/token",
     "base_url": "https://api.unorouter.com/v1", "models": [], "fast_models": [], "discover": True,
     "prefer": [":free", "free"], "only_prefer": True, "production": False,
     "desc": "«:free» modellar bepul (har modelga daqiqasiga ~1 so'rov)."},
    {"id": "novai", "title": "NovAI", "key_url": "https://aiapi-pro.com/free", "base_url": "https://aiapi-pro.com/v1",
     "models": ["glm-4.7-flash"], "fast_models": ["glm-4.7-flash"], "discover": True, "prefer": ["flash"],
     "only_prefer": True, "production": False, "desc": "GLM flash modellari bepul (kuniga ~10 so'rov)."},
    {"id": "munito", "title": "Munito AI", "key_url": "https://munito.ai",
     "base_url": "https://api.munito.ai/inference/v1", "models": ["deepseek-ai/deepseek-v4-flash"],
     "fast_models": ["zai-org/glm-5.3-flash"], "discover": True, "prefer": ["deepseek", "glm", "qwen"],
     "production": False, "desc": "Kuniga 2 mln token bepul. Ro'yxatda telefon tasdig'i so'raladi (egasi o'zi)."},
    {"id": "kado", "title": "Kado", "key_url": "https://kado.so", "base_url": "https://api.kado.so/v1",
     "models": ["kado"], "fast_models": ["kado"], "discover": False, "production": False,
     "desc": "Kuniga 1000 so'rov bepul (reklama hisobidan)."},
    {"id": "merkium", "title": "Merkium", "key_url": "https://www.merkium.nl",
     "base_url": "https://chat.merkium.nl/api/v1", "models": ["pluto-1.2-flash"], "fast_models": ["pluto-1.2-flash"],
     "discover": True, "prefer": ["pluto", "ganymede"], "production": False, "desc": "Daqiqasiga 30 so'rov bepul."},
    {"id": "crowllm", "title": "CrowLLM", "key_url": "https://crowllm.com/sign-up", "base_url": "https://crowllm.com/v1",
     "models": [], "fast_models": [], "discover": True, "prefer": [":free"], "only_prefer": True,
     "production": False, "desc": "30+ «:free» model bepul."},
    {"id": "synap", "title": "Synap", "key_url": "https://synap402.com/login", "base_url": "https://synap402.com/v1",
     "models": ["qwen3-coder-30b"], "fast_models": ["qwen3-coder-30b"], "discover": False, "production": False,
     "desc": "Kuniga 50 ming token bepul."},
    {"id": "typhoon", "title": "Typhoon (SCB 10X)", "key_url": "https://playground.opentyphoon.ai/api-key",
     "base_url": "https://api.opentyphoon.ai/v1", "models": [], "fast_models": [], "discover": True,
     "prefer": ["typhoon"], "production": False, "desc": "Typhoon modellari bepul (tadqiqot API)."},
    {"id": "sealion", "title": "SEA-LION", "key_url": "https://playground.sea-lion.ai/",
     "base_url": "https://api.sea-lion.ai/v1", "models": [], "fast_models": [], "discover": True,
     "prefer": ["instruct"], "production": False, "desc": "Bepul kalit, daqiqasiga 10 so'rov."},
    {"id": "nscale", "title": "Nscale", "key_url": "https://console.nscale.com/",
     "base_url": "https://inference.api.nscale.com/v1", "models": [], "fast_models": [], "discover": True,
     "prefer": ["llama-3.3-70b", "qwen3", "deepseek", "gpt-oss"], "production": False,
     "desc": "Yangi akkauntga $5 bepul kredit."},
    {"id": "byteplus", "title": "BytePlus ModelArk", "key_url": "https://console.byteplus.com/ark",
     "base_url": "https://ark.ap-southeast.bytepluses.com/api/v3", "models": [], "fast_models": [], "discover": True,
     "prefer": ["seed", "deepseek", "kimi"], "production": False,
     "desc": "Har modelga bir martalik 500 ming token bepul."},
]

IDS: list[str] = [p["id"] for p in EXTRA]
BY_ID: dict[str, dict[str, Any]] = {p["id"]: p for p in EXTRA}

# /models ro'yxatidan tanlaganda — bular suhbat modeli emas
SKIP_WORDS = ("embed", "whisper", "tts", "speech", "audio", "transcri", "image", "flux", "sdxl", "diffusion",
              "rerank", "guard", "moderation", "ocr", "vision-only", "dall-e", "sora", "veo", "video", "clip",
              "bge-", "e5-", "search", "realtime", "-vl-", "omni-moderation")


def catalog() -> dict[str, dict[str, Any]]:
    """llm.CATALOG formatidagi yozuvlar."""
    out: dict[str, dict[str, Any]] = {}
    for p in EXTRA:
        out[p["id"]] = {
            "title": p["title"], "base_url": p["base_url"], "models": list(p["models"]),
            "fast_models": list(p["fast_models"] or p["models"]), "vision_model": "", "audio_model": "",
            "extra": {}, "fast_extra": {}, "production": p.get("production", False),
            "keyless": p.get("keyless", False), "discover": p.get("discover", False),
            "prefer": list(p.get("prefer") or []), "only_prefer": p.get("only_prefer", False),
        }
    return out


def defaults() -> dict[str, dict[str, Any]]:
    """settings.DEFAULTS['llm'] uchun bo'sh bloklar."""
    out: dict[str, dict[str, Any]] = {}
    for p in EXTRA:
        block: dict[str, Any] = {"api_key": "", "base_url": p["base_url"], "model": "", "fast_model": ""}
        if p.get("keyless"):
            block["enabled"] = False
        out[p["id"]] = block
    return out


def pick_models(names: list[str], prefer: list[str], only_prefer: bool, limit: int = 3) -> list[str]:
    """/models ro'yxatidan suhbat uchun eng mos modellarni tanlaydi."""
    chat = [n for n in names if n and not any(w in n.lower() for w in SKIP_WORDS)]
    ranked: list[str] = []
    for want in prefer:
        for n in chat:
            if want.lower() in n.lower() and n not in ranked:
                ranked.append(n)
    if not only_prefer or not prefer:
        ranked += [n for n in chat if n not in ranked]
    return ranked[:limit]


def card(p: dict[str, Any], field) -> dict[str, Any]:  # noqa: ANN001 — field = integrations.F
    """Integratsiyalar sahifasi kartasi."""
    keyless = p.get("keyless", False)
    steps = [f"{p['key_url']} saytiga kiring va ro'yxatdan o'ting."]
    if keyless:
        steps.append("Kalit shart emas — pastdagi «Yoqish» ni bosing va «Saqlash».")
    else:
        steps.append("API kalit (token) yarating va nusxalang.")
        steps += p.get("steps_extra", [])
        steps.append("Kalitni pastga qo'yib, «Saqlash» va «Tekshirish» ni bosing.")
    if not p["base_url"]:
        steps.insert(1, "Saytdagi API hujjatidan «Base URL» (…/v1 bilan tugaydigan manzil) ni nusxalab, "
                        "pastdagi «API manzili» ga yozing.")
    fields = []
    if keyless:
        fields.append(field("enabled", "Yoqish", "toggle"))
        fields.append(field("api_key", "API kalit (ixtiyoriy)", "secret"))
    else:
        fields.append(field("api_key", "API kalit", "secret"))
    fields.append(field("base_url", "API manzili (bo'sh = standart)", placeholder=p["base_url"] or "https://…/v1"))
    fields.append(field("model", "Model (bo'sh = Jarvis o'zi tanlaydi)"))
    desc = (p.get("desc") or "Zaxira miya: asosiy xizmatlar limiti tugasa ishlaydi.")
    if not p.get("production", False):
        desc += " Faqat Jarvis uchun — AI sotuvchi mijozlar suhbatini bunga yubormaydi."
    return {"id": p["id"], "group": GROUP, "section": ["llm", p["id"]],
            "title": f"{p['title']} — zaxira", "badge": "Kalitsiz" if keyless else "Bepul",
            "desc": desc, "steps": steps, "fields": fields, "testable": True}
