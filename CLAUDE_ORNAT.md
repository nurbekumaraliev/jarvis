# Jarvis'ni o'rnatish — Claude uchun yo'riqnoma

Sen (Claude) bu faylni foydalanuvchi Jarvis'ni o'rnatishni so'ragani uchun o'qiyapsan. Quyidagilarni
tartib bilan bajar. Foydalanuvchiga o'zbek tilida, oddiy so'zlar bilan, qisqa gapir.

## Qat'iy qoidalar
- Parol, API kalit, telefon raqami, SMS kodni **sen yozmaysan va so'ramaysan**. Ularni foydalanuvchi
  Jarvis oynasiga o'zi kiritadi. Chatga yozib yuborsa ham ishlatma, takrorlama.
- Faqat Windows 10/11. Boshqa tizim bo'lsa, buni aytib to'xta.
- Yangi dastur (Python, Git) o'rnatishdan oldin foydalanuvchidan ruxsat so'ra.

## 1. Tekshiruv
- `python --version` yoki `py -3.12 --version`. Python 3.12 kerak (3.11 ham ishlaydi).
  Yo'q bo'lsa, ruxsat so'rab `winget install -e --id Python.Python.3.12` qil. winget bo'lmasa, foydalanuvchiga
  python.org → Downloads → Python 3.12 dan o'rnatishni, o'rnatishda «Add python.exe to PATH» belgisini qo'yishni ayt.
- `git --version`. Yo'q bo'lsa, ruxsat so'rab `winget install -e --id Git.Git` qil.

## 2. Yuklab olish
- Foydalanuvchi bergan GitHub havolasidan repo'ni `git clone` qil. Joy: bo'sh disk bo'lsa `D:\Jarvis`, bo'lmasa
  `%USERPROFILE%\Jarvis`. Repo yopiq (private) bo'lsa, Git GitHub'ga kirishni so'raydi: foydalanuvchi o'z
  akkaunti bilan kiradi. Kirib ham ochilmasa, repo egasidan taklif (invite) so'rashini ayt.

## 3. O'rnatish
`install.bat` oxirida `pause` bor, shuning uchun buyruqlarni o'zing bajar (papka ichida):
```
python -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip install -r requirements-extra.txt
copy .env.example .env
.venv\Scripts\python.exe -m jarvis.shortcut
```
- `requirements.txt` xato bersa, xatoni o'qib tuzat (odatda Python versiyasi yoki internet).
- `requirements-extra.txt` dagi ba'zi paketlar o'rnatilmasa, davom et: Jarvis ularsiz ham ishlaydi.
  Qaysilari o'rnatilmaganini oxirida ayt.
- Uzoq ketadi (10–20 daqiqa). Buyruqlarni fonda ishga tushir, foydalanuvchiga kutishni ayt.

## 4. Ishga tushirish
- 8765 port bandligini tekshir (`netstat -ano | findstr :8765`). Band bo'lsa, `.env` da `JARVIS_PORT=` ni
  bo'sh portga (masalan 8775) o'zgartir.
- `start.bat` ni alohida oynada ishga tushir: `start "" start.bat`. Ish stolida «Jarvis» yorlig'i ham bor.
- `http://127.0.0.1:<port>` javob berayotganini tekshir.

## 5. Foydalanuvchiga aytiladigan oxirgi qadamlar
1. Jarvis oynasi ochiladi. Birinchi marta **o'zingiz parol o'ylab topasiz** (uni hech kimga aytmang).
2. **Integratsiyalar** → **Google Gemini** → aistudio.google.com/apikey dan bepul kalit oling, o'zingiz
   qo'ying → «Saqlash» → «Tekshirish».
3. Tayyor: **Jarvis** bo'limida yozing yoki mikrofonni bosib gapiring.
4. Telegram, YouTube, Bitrix24, Notion ulanishlari ixtiyoriy. Har biri Integratsiyalar bo'limida yo'riqnomasi bilan.
5. Barcha bepul kalitlar va ularni qayerdan olish ro'yxati: `BEPUL-KALITLAR.md`. Qancha ko'p bepul zaxira
   xizmat qo'shilsa, Jarvis shuncha kam to'xtaydi. Foydalanuvchiga shu faylni ko'rsat.

Oxirida qisqa hisobot ber: nima o'rnatildi, qayerda turibdi, nima o'rnatilmadi, endi foydalanuvchi nima qiladi.
