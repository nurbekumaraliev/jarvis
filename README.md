# Jarvis — shaxsiy AI yordamchingiz va AI sotuvchingiz

> **Claude orqali o'rnatish (eng oson yo'l).** Kompyuterda Claude ilovasini oching (Code bo'limi) va
> shu sahifa havolasini yuborib, yoniga «o'rnat» deb yozing. Claude hammasini o'zi qiladi. Siz faqat
> parol o'ylab topasiz va bepul AI kalitini qo'yasiz.
>
> **Bepul kalitlar va ularni qayerdan olish:** [BEPUL-KALITLAR.md](BEPUL-KALITLAR.md)
>
> *Claude uchun: foydalanuvchi o'rnatishni so'rasa, avval shu repodagi `CLAUDE_ORNAT.md` faylini o'qi va
> unga qadamma-qadam amal qil.*

Kompyuteringizda ishlaydi. **Bepul** AI modellar bilan ishlaydi: Google Gemini, zaxirada Groq va OpenRouter.
Bitta model band bo'lsa yoki uning bepul limiti tugasa, Jarvis o'zi keyingisiga o'tadi. Javob kelmay qolsa,
uzoq kutib qotib qolmaydi.

## Yangi kompyuterga o'rnatish

Bu nusxada hech kimning shaxsiy ma'lumoti yo'q: kalitlar, parol, suhbatlar va ulanishlar bo'sh.
Hammasini o'zingiz ulaysiz.

1. **Python 3.12** o'rnating: python.org → Downloads. O'rnatishda «Add python.exe to PATH» belgisini qo'ying.
2. Shu papkani kompyuterga oling: GitHub'da **Code → Download ZIP**, keyin ochib (Extract) oling.
   Yoki `git clone` bilan ko'chiring.
3. **install.bat** ni ikki marta bosing. Kutubxonalar o'rnatiladi (10–20 daqiqa), ish stolida «Jarvis» yorlig'i paydo bo'ladi.
4. **start.bat** ni (yoki yorliqni) bosing. Birinchi ochilishda Jarvis uchun **o'z parolingizni** o'ylab topasiz.
5. **Integratsiyalar** bo'limida bepul AI kalitini qo'ying (Google Gemini — aistudio.google.com/apikey).
   Qolgan ulanishlar (Telegram, Bitrix24, Notion, YouTube…) ixtiyoriy, har birida yo'riqnoma bor.

YouTube video zavodi `jarvis/yt_channels.py` dagi kanal profillari bilan ishlaydi. Undan foydalanmoqchi bo'lsangiz,
u yerdagi «My Engineering Channel» / «My Automation Channel» namunalarini o'z kanalingizga moslang.

## Ishga tushirish (5 daqiqa)

1. Ish stolidagi **Jarvis** yorlig'ini (yoki `start.bat` ni) ikki marta bosing. Jarvis oynasi ochiladi.
   Eski nusxa ishlab turgan bo'lsa, u avtomatik yangisiga almashtiriladi.
   Yorliq yo'qolsa: `.venv\Scripts\python.exe -m jarvis.shortcut`
2. **Integratsiyalar** bo'limi → **Google Gemini** → aistudio.google.com/apikey dan bepul kalit olib qo'ying →
   «Saqlash» → «Tekshirish».
3. Tayyor. **Jarvis** bo'limida yozing yoki mikrofonni bosib gapiring.

Jarvis yangilangandan keyin ish stolidagi yorliqni qayta bossangiz kifoya.

## Bo'limlar

| Bo'lim | Nima qiladi |
|---|---|
| **Jarvis** | Chat va ovoz. Dastur yozadi va tuzatadi, video yasaydi, YouTube/TikTok/Instagram ni tahlil qiladi, Bitrix24, Google Sheets va Notion bilan ishlaydi, internetdan qidiradi, eslatma qo'yadi, kompyuterni boshqaradi |
| **Sotuvchi** | AI sotuvchining Telegram, WhatsApp va Instagram dagi barcha suhbatlari. Istalgan suhbatni o'zingiz davom ettira olasiz («o'zim javob beraman»). «Sinov suhbati» da o'zingiz mijoz bo'lib sinab ko'rasiz |
| **Dashbord** | Bitrix24 sotuvlari: tushum, konversiya, voronka, menejerlar reytingi, manbalar, AI sotuvchi natijalari. Har daqiqada yangilanadi |
| **Integratsiyalar** | Barcha ulanishlar. Har birida qadam-baqadam yo'riqnoma, «Saqlash» va «Tekshirish» tugmalari bor |

## Misollar (Jarvis bo'limiga yozing)

- «Sun'iy intellekt haqida 30 soniyalik vertikal reels yasab ber» → o'zbekcha diktor ovozi, subtitr, tayyor mp4
- «youtube.com/@kanal ni tahlil qil» → grafikli HTML hisobot va tavsiyalar
- «Instagram akkauntimni tahlil qil» → reach, views, saqlashlar; Instagram ulangan bo'lishi kerak
- «Bitrix24 dagi shu oylik sotuvlar qanday? Qaysi menejer orqada?»
- «Google Sheets dagi narxlar jadvalini o'qib, 10% ga oshirib yangi varaqqa yoz»
- «Do'konim uchun ombor hisobi dasturini yozib ber» → loyihalar\ papkasida yaratadi va ishga tushirib tekshiradi
- «Ertaga 9:00 da yetkazib beruvchiga qo'ng'iroq qilishni eslat» → eslatma Telegramingizga ham keladi
- **Telefondan:** Telegram botga o'zingiz yozsangiz, kompyuterdagi Jarvis bajarib, javobni Telegramga qaytaradi

## Dastur yasash

**Jarvis** bo'limiga nima kerakligini oddiy so'z bilan yozing:

- «Do'konim uchun ombor dasturi yoz: mahsulot qo'shish, kirim-chiqim, qoldiq, Excel'ga eksport»
- «Telegram bot yoz: mijoz buyurtma qoldirsa, menga xabar kelsin»
- «D:\loyiha\app.py dagi xatoni top va tuzat»

Jarvis dasturni `workspace\loyihalar\<nom>\` papkasida yaratadi, ishga tushirib tekshiradi va qanday ochishni aytadi.
Kichik va o'rta dasturlarni bepul rejim yaxshi uddalaydi. Katta va murakkab loyihalar uchun Integratsiyalar →
«Jarvisning miyasi» → **Claude** ni yoqing (pullik, lekin dasturlashda ancha kuchli).

## Video yasash

- «Kofe do'koni haqida 30 soniyalik vertikal reels yasa, o'zbekcha, ayol ovozida»
- «D:\rasmlar papkasidagi suratlardan slayd-shou video yasa, musiqa: D:\musiqa\fon.mp3»
- «videolar\reel.mp4 ni 15 soniyaga qisqartir», «Telegram uchun sikib ber», «gorizontal videoni vertikal qil»

Jarvis ssenariy yozadi, diktor ovozi (Sardor/Madina), so'zlarga mos subtitr va fon qo'shadi. Tayyor video
`workspace\videolar\` papkasiga tushadi va havolasi chatda chiqadi. Fonda mavzuga mos professional kadrlar bo'lishi
uchun **Pexels** kalitini ulang (bepul). Kalit bo'lmasa, chiroyli rangli fon ishlatiladi.

## AI sotuvchi qanday ishlaydi

1. Mijoz Telegram, WhatsApp yoki Instagram orqali yozadi. U ovozli xabar yoki rasm ham yuborishi mumkin.
2. AI sotuvchi **Notion bilim bazasi** asosida javob beradi. Narx va shartlarni o'zidan o'ylab topmaydi.
3. Mijoz rozi bo'lsa, ism va telefonini oladi. Buyurtma **Bitrix24** ga lid bo'lib tushadi, xohlasangiz
   **Google Sheets** ga ham yoziladi va sizning **Telegramingizga** xabar keladi.
4. Mijoz menejer so'rasa yoki norozi bo'lsa, suhbatni sizga o'tkazadi va Telegramga xabar beradi.

**Bilim bazasi:** Notion'dagi «Jarvis — Bilim bazasi» sahifasi. U siz uchun yaratilgan, shaxsiy qoralama.
Undagi «Mahsulotlar» va «Savol-javoblar» jadvallaridagi NAMUNA qatorlarni o'z ma'lumotlaringiz bilan almashtiring.
Keyin Integratsiyalar → Notion dagi qadamlarni bajaring.

## Nima bepul, nima emas — ochiq gap

| Xizmat | Narxi |
|---|---|
| Gemini, Groq, OpenRouter | Bepul (kunlik limitlar bor; Jarvis ular orasida avtomatik almashadi). Bepul rejimda Google so'rovlardan o'z xizmatlarini yaxshilash uchun foydalanadi |
| Cloudflare Workers AI | Bepul, kuniga ~100–150 ming so'z. So'rovlardan AI o'rgatishda foydalanmaydi — mijozlar uchun eng xavfsiz bepul variant |
| NVIDIA NIM | Bepul, faqat sinov uchun; so'rovlardan foydalanadi. Shuning uchun faqat Jarvis chatida ishlatiladi, AI sotuvchida emas |
| Ovoz (o'zbekcha Sardor/Madina), ovozni tanish, video, YouTube tahlili, qidiruv, valyuta, ob-havo | Bepul |
| Telegram bot, Telegram shaxsiy akkaunt, Notion API, Google Sheets API, Pexels | Bepul |
| WhatsApp Business | Oyiga 1000 ta javobgacha bepul, undan ortig'i pullik (Meta to'lovi) |
| Instagram Direct | Bepul, lekin Meta ilovani tekshirib tasdiqlashi kerak bo'lishi mumkin |
| TikTok Direct | Ochiq API yo'q — profil bio'siga Telegram botingiz havolasini qo'ying |
| Bitrix24 REST API | Faqat Bitrix24 ning **pullik** tariflarida ishlaydi |
| «Claude» rejimi | Ixtiyoriy va pullik: eng kuchli miya. `.env` dagi `ANTHROPIC_API_KEY` |

WhatsApp va Instagram uchun kompyuteringizga internetdan kirish manzili kerak. Integratsiyalar →
«Ommaviy manzil» kartasida bepul Cloudflare yoki ngrok tunnelini sozlash yo'riqnomasi bor.

## Papkalar

```
D:\jarius\
├─ start.bat              ← ishga tushirish
├─ jarvis\                ← Jarvisning kodi
├─ data\                  ← sozlamalar va kalitlar (settings.json), suhbatlar, mijozlar bazasi, jurnal
└─ workspace\             ← Jarvisning ish stoli
   ├─ CLAUDE.md           ← doimiy xotira (o'zingiz ham tahrirlay olasiz)
   ├─ loyihalar\          ← yozgan dasturlari
   ├─ videolar\           ← yasagan videolari
   ├─ hisobotlar\         ← tahlil hisobotlari
   └─ yuklamalar\         ← yuklangan fayllar, skrinshotlar
```

`data\` papkasida kalitlaringiz saqlanadi. Uni hech kimga bermang.

## Xavfsizlik

- Fayl o'chirish, dastur o'rnatish, ma'lumotni ustidan yozish kabi xavfli amallardan oldin Jarvis ruxsat so'raydi.
  Bu yerda uchta tugma bor: «Ruxsat beraman», «Bu suhbatda doim», «Rad etaman».
- Telefondan kelgan buyruqda xavfli amallar bajarilmaydi. Ular faqat kompyuterda tasdiqlanadi.
- Parol, karta raqami va kalitlar xotiraga yozilmaydi.

## Muammo bo'lsa

- **«Bepul modellar javob bermadi»** — barcha bepul limitlar vaqtincha tugagan. Bir daqiqadan keyin qayta yozing
  yoki Groq va OpenRouter kalitlarini ham qo'shing.
- **Mikrofon ishlamayapti** — oyna Edge yoki Chrome'da ochilgan bo'lsin, mikrofonga ruxsat bering.
- **YouTube tahlili xato beradi** — PowerShell'da `winget upgrade yt-dlp.yt-dlp` buyrug'ini bajaring.
- Batafsil xatolar `data\jarvis.log` faylida.
