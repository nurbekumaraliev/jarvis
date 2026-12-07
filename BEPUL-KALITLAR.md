# Bepul kalitlar — qayerdan olinadi

Bu repoda hech kimning kaliti yo'q. Har kim **o'z kalitini** oladi. Kalitni Jarvis oynasida **Integratsiyalar**
bo'limidagi kartaga o'zingiz qo'yasiz, «Saqlash» → «Tekshirish». Kalitni hech kimga (chatga ham) yubormang.

## 1. Eng kerakli (shundan boshlang)

| Xizmat | Kalit olinadigan sahifa | Nima uchun | Izoh |
|---|---|---|---|
| **Google Gemini** | https://aistudio.google.com/apikey | Asosiy miya | **Shu bittasi yetadi.** Google akkaunt bilan kirib «Create API key» |
| Groq | https://console.groq.com/keys | Zaxira miya, ovozli xabarni matnga o'girish | Google bilan kirish mumkin |
| OpenRouter | https://openrouter.ai/keys | Ikkinchi zaxira | «Create Key» |
| Mistral | https://console.mistral.ai/api-keys | Katta bepul limit | Karta shart emas |
| Cloudflare Workers AI | https://dash.cloudflare.com | Maxfiylik uchun yaxshi zaxira | Account ID + API Token (Workers AI ruxsati bilan) |
| NVIDIA NIM | https://build.nvidia.com | Kuchli modellar | SMS tasdiq so'ralishi mumkin |
| Ollama (internetsiz) | https://ollama.com/download | Internet bo'lmasa ham ishlaydi | Kalit kerak emas, kompyuterga o'rnatiladi |

## 2. Ulanishlar (ixtiyoriy)

| Xizmat | Qayerdan | Izoh |
|---|---|---|
| Telegram bot | Telegramda **@BotFather** → `/newbot` | Bot tokeni beriladi |
| Telegram shaxsiy akkaunt (api_id, api_hash) | https://my.telegram.org/apps | Telefon raqamingiz bilan kirasiz |
| Notion | https://www.notion.so/profile/integrations | «New integration» → Internal → token |
| Google Sheets, YouTube | https://console.cloud.google.com | Yangi loyiha → kerakli API ni yoqing → OAuth / service account |
| WhatsApp Business, Instagram | https://developers.facebook.com | «Create App» → Business. Meta tasdig'i kerak |
| Pexels (video uchun kadrlar) | https://www.pexels.com/api/ | «Your API Key» |
| Bitrix24 | Bitrix24 → Dasturchilar uchun → Kiruvchi webhook | Pullik tarif kerak |

## 3. Qo'shimcha bepul AI xizmatlari (zaxira miya)

Shart emas. Asosiy miya band bo'lsa yoki limiti tugasa, Jarvis navbatdagi bepul xizmatga o'zi o'tadi.
Qancha ko'p qo'shsangiz, shuncha kam to'xtaydi. Integratsiyalar → «Qo'shimcha bepul AI» bo'limida.
Bepul shartlar tez-tez o'zgaradi: ro'yxatdan o'tishdan oldin saytda tekshiring.


### Bepul, karta so'ramaydi

| Xizmat | Kalit olinadigan sahifa | Izoh |
|---|---|---|
| Cohere | https://dashboard.cohere.com/api-keys | Bepul sinov kaliti (oyiga ~1000 so'rov). |
| GitHub Models | https://github.com/settings/personal-access-tokens | GitHub tokeni bilan GPT-4.1 va boshqalar bepul (kunlik limit kichik). |
| SambaNova | https://cloud.sambanova.ai/apis | Juda tez javob beradi. |
| Z.AI (GLM) | https://z.ai/manage-apikey/apikey-list | GLM «flash» modellari bepul. |
| OpenCode Zen | https://opencode.ai/auth | Bepul modellari bor. |
| Ollama Cloud | https://ollama.com/settings/keys | Katta modellar internet orqali (kompyuterni qiynamaydi). |
| Hugging Face | https://huggingface.co/settings/tokens | Oyiga kichik bepul kredit. |
| Agnes AI | https://platform.agnes-ai.com/settings/apiKeys |  |
| Chutes | https://chutes.ai/ |  |
| Pollinations | https://pollinations.ai/ | Kalit shart emas. Kalitsiz ishlaydi (kalit bo'lsa limit kattaroq). |
| Requesty | https://app.requesty.ai/ |  |
| Routeway | https://routeway.ai/ |  |
| AIHubMix | https://aihubmix.com/ |  |
| MegaNova AI | https://meganova.ai/ |  |
| xAI (Grok) | https://console.x.ai/ | Bepul kredit bo'lsa ishlaydi. |
| AxForge | https://console.axforge.ai/ |  |
| Gonka Broker | https://app.gonkabroker.com/signup |  |
| Runcrate | https://www.runcrate.ai/dashboard/api-keys |  |
| Aion Labs | https://www.aionlabs.ai/app/api-keys/ | Kuniga ~20 ming token — oxirgi zaxira. |

### Bepul, lekin karta so'raydi

| Xizmat | Kalit olinadigan sahifa | Izoh |
|---|---|---|
| Cerebras | https://cloud.cerebras.ai | Dunyodagi eng tez javoblardan biri. |
| Nous Portal | https://portal.nousresearch.com/ |  |
| Hetzner Inference | https://console.hetzner.com/ |  |

### Bepul kredit

| Xizmat | Kalit olinadigan sahifa | Izoh |
|---|---|---|
| Vercel AI Gateway | https://vercel.com/ai-gateway | Oyiga ~5$ bepul kredit. |
| Inferbase | https://inferbase.ai/ |  |
| Bytez | https://bytez.com/ |  |
| Fireworks AI | https://fireworks.ai/account/api-keys |  |
| Hyperbolic | https://app.hyperbolic.ai/ |  |
| Scaleway | https://console.scaleway.com/generative-api/models | Yevropa xizmati, ma'lumotni AI o'rgatishga ishlatmaydi. |
| Alibaba Qwen | https://modelstudio.console.alibabacloud.com/ | Yangi akkauntga bepul token beriladi. |
| Upstage | https://console.upstage.ai/api-keys |  |
| Regolo.ai | https://dashboard.regolo.ai/ |  |
| Inception Labs | https://platform.inceptionlabs.ai/ |  |

### Xitoy xizmatlari

| Xizmat | Kalit olinadigan sahifa | Izoh |
|---|---|---|
| Zhipu BigModel | https://open.bigmodel.cn/usercenter/apikeys | GLM «flash» bepul. |
| SiliconFlow | https://cloud.siliconflow.cn/account/ak | Kichik modellar bepul. |
| ModelScope | https://modelscope.cn/my/myaccesstoken | Kuniga ~2000 bepul so'rov. |
| Moark | https://moark.com/ |  |

### Kalit kerak emas

| Xizmat | Kalit olinadigan sahifa | Izoh |
|---|---|---|
| Kilo Code | https://kilo.ai/ | Kalit shart emas. |
| OVHcloud AI Endpoints | https://endpoints.ai.cloud.ovh.net/ | Kalit shart emas. Kalitsiz (daqiqasiga 2 so'rov), kalit bilan ko'proq. |
| LLM7.io | https://token.llm7.io/ | Kalit shart emas. Kalitsiz ishlaydi. |

### Yana bepul xizmatlar

| Xizmat | Kalit olinadigan sahifa | Izoh |
|---|---|---|
| AnyAPI | https://anyapi.ai | Bepul: daqiqasiga 20, kuniga 200 so'rov. Karta kerak emas. |
| Api.Airforce | https://api.airforce | Doimiy bepul, kichik limit. |
| UnoRouter | https://unorouter.com/token | «:free» modellar bepul (har modelga daqiqasiga ~1 so'rov). |
| NovAI | https://aiapi-pro.com/free | GLM flash modellari bepul (kuniga ~10 so'rov). |
| Munito AI | https://munito.ai | Kuniga 2 mln token bepul. Ro'yxatda telefon tasdig'i so'raladi (egasi o'zi). |
| Kado | https://kado.so | Kuniga 1000 so'rov bepul (reklama hisobidan). |
| Merkium | https://www.merkium.nl | Daqiqasiga 30 so'rov bepul. |
| CrowLLM | https://crowllm.com/sign-up | 30+ «:free» model bepul. |
| Synap | https://synap402.com/login | Kuniga 50 ming token bepul. |
| Typhoon (SCB 10X) | https://playground.opentyphoon.ai/api-key | Typhoon modellari bepul (tadqiqot API). |
| SEA-LION | https://playground.sea-lion.ai/ | Bepul kalit, daqiqasiga 10 so'rov. |
| Nscale | https://console.nscale.com/ | Yangi akkauntga $5 bepul kredit. |
| BytePlus ModelArk | https://console.byteplus.com/ark | Har modelga bir martalik 500 ming token bepul. |
