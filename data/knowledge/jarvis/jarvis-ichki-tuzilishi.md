# Jarvis — ichki tuzilish (IT jamoasi uchun qo'llanma)

Jarvis — Windows kompyuterda ishlaydigan shaxsiy AI yordamchi. Kod: `D:\jarius\jarvis` (Python 3.12, FastAPI).
Ishga tushirish: `.venv\Scripts\python.exe -m jarvis` (supervisor .py fayl o'zgarsa serverni o'zi qayta ishga tushiradi).
Panel: http://127.0.0.1:8765 (telefondan Tailscale orqali). Ma'lumotlar: `D:\jarius\data`, ish fayllari: `D:\jarius\workspace`.

## Asosiy qoidalar (buzilmasin)
- Jarvis BEPUL bo'lishi shart: faqat bepul API'lar (Gemini, Groq, Cloudflare, OpenRouter), karta talab qiladigan xizmat qo'shilmaydi.
- Kompyuter: i9-10900K, 16 GB RAM, GTX 750 Ti (2 GB, eski — yangi AI GPU kutubxonalari ishlamaydi). Og'ir server dasturlar (Docker, Postgres, katta modellar) qo'yilmaydi.
- API kalit, token, parollar hech qachon chatga, logga yoki hisobotga yozilmaydi. Kalitlarni foydalanuvchi o'zi «Integratsiyalar»ga qo'yadi.
- Face ID tizimi faqat O'QISH uchun: Face ID saytiga/bazasiga hech narsa yozilmaydi, xodimlar va davomat o'zgartirilmaydi.
- Ommaviy joyga (YouTube, Instagram, mijozlarga) egasining ruxsatisiz post/xabar yuborilmaydi (AI sotuvchi va ruxsat berilgan avto-izohlar bundan mustasno).
- Fayllarni butunlay o'chirishdan oldin egasidan so'raladi.

## Fayllar xaritasi
| Fayl | Vazifasi |
|---|---|
| `server.py` | FastAPI: panel, `/api/*` endpointlar, WebSocket, fon vazifalari |
| `agent.py` | Bepul Jarvis miyasi — o'z agent sikli (MAX_STEPS=30), vositalarni chaqiradi |
| `llm.py` | LLM router: gemini → groq → cloudflare → openrouter … limit tugasa keyingisiga o'tadi; `chat`, `race`, `transcribe`, `vision` |
| `prompts.py` | Jarvisning tizim prompti (vositalar ro'yxati va qoidalar) |
| `tools/*.py` | Vositalar (`@tool` dekoratori bilan). `tools/__init__.py: load_all()` hammasini yuklaydi |
| `office.py` | «Ofis»: agentlar, jamoalar, `team_task`, `TOOL_AGENT`, `TEAM_TOOLS` |
| `org.py` | Direktor, hisobotlar, avtonomiya (09:00 reja, 18:30 hisobot), agent yo'riqnomalari (`agents/source/<id>.md`) |
| `seller.py` | AI sotuvchi (Telegram/WhatsApp/Instagram mijozlari) |
| `channels.py` | Kanallarni sotuvchiga ulash: Telegram polling, WhatsApp/Instagram webhook |
| `dashboard.py` | Sotuv dashbordi: Bitrix24 bitimlari + AI sotuvchi statistikasi |
| `integrations/*.py` | Tashqi xizmatlar: bitrix24, notion_api, gsheets, meta, telegram, youtube, faceid (read-only) … |
| `integrations/__init__.py` | «Integratsiyalar» sahifasidagi kartalar (maydonlar, qadamlar) |
| `settings.py` | `data/settings.json` sozlamalari; `settings.get(...)`, `settings.update(path, values)`; maxfiy maydonlar niqoblanadi |
| `static/` | Panel: `index.html`, `app.js`, `style.css`, `office.js` (2D), `office3d.js` (3D/4D) |

## Panel bo'limlari (static/index.html)
Jarvis (chat) · Ofis (agentlar) · Sotuvchi (AI sotuvchi suhbatlari + dashbord) · Face ID · Integratsiyalar.
Statik fayllar `?v=` versiya bilan keshdan chiqariladi — JS/CSS o'zgarsa `index.html`dagi versiyani oshiring.

## Yangi vosita qo'shish (namuna)
```python
# jarvis/tools/mening.py
from . import P, ToolError, params, tool

@tool("my_tool", "O'zbekcha nomi", "English description: what it does and when to use it.",
      params(["arg"], arg=P("string", "tavsif")), timeout=60)
async def my_tool(arg: str, ctx=None) -> str:
    if ctx:
        await ctx.progress("Ishlayapman…")
    return "natija matni"
```
Keyin: `tools/__init__.py → load_all()` ga import qo'shing; `office.py → TOOL_AGENT` (qaysi agent animatsiyada ishlaydi) va
`TEAM_TOOLS` (qaysi jamoa ishlata oladi) ga yozing; `prompts.py` ga bir qator tavsif qo'shing.
Xavfli vositalar uchun `risk="ask"` yoki `risk_fn` — egadan tasdiq so'raladi; avtonom rejimda bunday vositalar o'tkazib yuboriladi.

## Dashbord (dashboard.py + /api/dashboard)
- `compute(days, category)` — Bitrix24'dan bitimlar (`crm.deal.list`), bosqichlar (`crm.status.list` / `crm.dealcategory.stage.list`),
  foydalanuvchilar (`user.get`), manbalar (`crm.status.list` SOURCE) ni olib, KPI hisoblaydi: yangi, sotilgan (won), rad (lost),
  jarayondagi summa, konversiya %, o'rtacha chek, voronka, menejerlar reytingi, manbalar.
- Bitrix ulanmagan bo'lsa `demo()` namunaviy ma'lumot beradi (panelda «demo» belgisi).
- `bitrix_sales_report` vositasi shu hisobotni matn qilib beradi.
- Yangi grafik qo'shish: `compute()` natijasiga maydon qo'shing → `app.js` dagi dashbord chizish funksiyasiga ko'rsating.
  Grafiklar oddiy HTML/SVG/Canvas bilan chiziladi (og'ir kutubxonalarsiz).

## AI sotuvchi (seller.py)
- Mijoz xabari → `channels.py` → `seller.Seller` → LLM (faqat `production=True` provayderlar; NVIDIA va Mistral `production=False` —
  ularga mijoz ma'lumoti YUBORILMAYDI) → javob kanalga qaytadi.
- Bilim: Notion «Jarvis — Bilim bazasi» (mahsulotlar, narxlar, savol-javoblar, qoidalar) — `integrations/notion_api.py`, 5 daqiqalik kesh.
- Vositalari: `create_lead` (Bitrix24'da lid yaratadi: ism, telefon, mahsulot, summa, manzil), `handoff_to_human` (operatorga o'tkazadi).
- Ma'lumotlar: `data/seller.db` (SQLite: customers, messages). Rejimlar: `bot` (AI javob beradi) / `human` (operator o'zi yozadi).
- Ovozli xabar → `router.transcribe`; rasm → `router.vision`.
- Prompt: `seller_prompt(kb, customer)`; egasining shaxsiy Telegram'i uchun `personal_prompt`.

## Bitrix24 (integrations/bitrix24.py)
- Ulanish: kiruvchi webhook URL (`https://<portal>.bitrix24.<zona>/rest/<user_id>/<kod>/`) — «Integratsiyalar → Bitrix24».
- `call(method, params)` — bitta so'rov (2 so'rov/soniya limitiga moslab kutadi); `list_all` / `fetch_all` — sahifalab hammasini oladi
  (har sahifa 50 ta, `start` bilan); `batch(cmds)` — 50 tagacha buyruq bitta so'rovda; `cached(key, ttl, fn)` — kesh.
- Vosita `bitrix_call(method, params)`: o'qish metodlari (`.list .get .fields .search`) xavfsiz; yozish (`.add .update .delete`) — egadan tasdiq.
- Metodning aniq parametrlarini taxmin qilmang — `knowledge_search("crm.deal.add", area="bitrix24")` bilan rasmiy hujjatni o'qing.

## Bilim bazasi (data/knowledge)
- `bitrix24/` — Bitrix24 REST API rasmiy hujjatlari (bitrix24/b24restdocs, MIT): 3 000+ sahifa, CRM, vazifalar, telefoniya, BI, botlar…
- `1c/` — 1C:Enterprise bo'yicha spetsifikatsiya va qo'llanmalar (cc-1c-skills, MIT) + AI'ni 1C/Bitrix24 ga xavfsiz ulash (1c-ai-guide, MIT).
- `engineering/` — professional dasturchi yo'riqnomalari (agency-agents, MIT) va `engineering/ecc/` — ECC (affaan-m/ECC, MIT): 72 agent, 328 ko'nikma, qoidalar (TDD, xavfsizlik va kod tekshiruvi, FastAPI/React patternlari, migratsiyalar, testlar).
- `jarvis/` — shu qo'llanma va Jarvisga xos yo'riqnomalar.
- Qidirish: `knowledge_search(query, area)`, o'qish: `knowledge_read(path)`.
