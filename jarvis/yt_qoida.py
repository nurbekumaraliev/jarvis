"""Eng yirik YouTuberlar va strateglar tajribasi — yozuvchi agentlar uchun qoida.

Egasi so'radi: «eng katta youtuberlarning tajribasini Jarvisga o'rgat, shu asosda ishlasin».

Bu yerga FAQAT ikki shartdan birini bajargan qoida tushdi:
  1. bir nechta mustaqil manba bir xil aytgan, yoki
  2. bizning O'Z raqamimiz uni tasdiqlagan.
Bitta sotuvchi blogi aytgan, lekin boshqa joyda tasdiqlanmagan raqamlar (masalan «yuzli muqova CTR ni
30% oshiradi», «41% kanallar AI ovoz ishlatadi») ATAYLAB OLINMADI — ular manbasiz takrorlangan raqamlar.

Nega bu kerak edi: ilgari ssenariy «sun'iy tomoshabinlar paneli»ga ko'rsatilardi — AI 100 ta xayoliy
amerikalik yaratib, ularning fikriga qarab ssenariyni qayta yozardi. Panel Hyatt videosiga «83% bosadi,
39% obuna bo'ladi» degan edi; haqiqatda 17 ko'rish bo'ldi. Panel hech qachon haqiqiy raqamga
solishtirilmagan (kalibrlash fayli umuman yaratilmagan). U o'chirildi va o'rniga shu qoidalar qo'yildi.

Manbalar: Paddy Galloway (Creator Science suhbati, LinkedIn yozuvlari) · MrBeast ichki memo haqidagi
xabarlar (hujjatning haqiqiyligi tasdiqlanmagan, shuning uchun faqat bir necha joyda takrorlangani olindi) ·
vidIQ 2026 muqova tadqiqoti · YouTube Shorts algoritmi bo'yicha 2026 sharhlari.
"""
from __future__ import annotations

# ---------------------------------------------------------------- paketlash (sarlavha + muqova)
PAKET = """PACKAGING — the single biggest lever (Paddy Galloway, the most-hired YouTube strategist):
- Title and thumbnail are ONE decision, never two. Write them together. If an idea cannot be packaged into
  a clickable title + thumbnail, it is not an idea yet - change the angle before writing a single scene.
- The glance test: WHAT IS SHOWN matters far more than how it is designed. A viewer sees the thumbnail at
  phone size for a fraction of a second. If the subject is not identifiable at that size, it has failed.
- Title and thumbnail together must open ONE loop the viewer needs closed - a question, a contradiction,
  a number that should not be possible. They must not answer it. The video answers it.
- The thumbnail must NOT repeat the title in words. It adds the thing the title cannot say.
- Thumbnail text: 3 to 5 words maximum, high contrast, big enough to read at 100 pixels wide.
  Keep the key words away from the edges - feeds crop the sides and the bottom-right corner shows the length.
- Never promise something the video does not deliver. A viewer who feels tricked leaves immediately, and
  that single signal costs more than the click was worth."""

# ---------------------------------------------------------------- Shorts
SHORTS = """SHORTS - how distribution actually works (consistent across 2026 analyses of the Shorts feed):
- The first SECOND decides everything. The viewer's thumb is already moving. No channel name, no logo,
  no "in this video", no slow build. The first frame must be the most arresting image you have and the
  first sentence must be the most arresting fact you have.
- The metric that spreads a Short is the share of viewers who do NOT swipe away and who keep watching.
  Aim for a Short that most viewers finish: under 60 seconds, nothing in the middle that invites a swipe.
- Build it to LOOP. The last line should make the first line land harder, so the replay feels deliberate.
  A clean loop is counted as extra watch time.
- Captions burned into the picture, present from the very first frame. Most Shorts are watched muted.
- One idea per Short. A second idea is a second Short."""

# ---------------------------------------------------------------- uzun video
UZUN = """LONG VIDEO - retention (reported consistently from MrBeast's internal production memo):
- The first MINUTE is where retention is won or lost. Treat it as the most important part of the video.
- Hook, then straight into the story. Do not explain what the video will cover - show the thing itself.
- No dull moments. If a passage does not advance the story, raise a question or deliver a fact, cut it.
- Re-engage early: around the 3-minute mark give the viewer a new reason to stay - a fresh question,
  a turn in the story, a number that changes what they thought.
- End on a satisfying payoff. The loop you opened in the title must close, clearly, before the video ends.
- The numbers that matter are click-through rate, average view duration and average percentage viewed -
  in that order."""

# ---------------------------------------------------------------- Shorts -> uzun video ko'prigi
KO_PRIK = """SHORTS TO LONG VIDEO - the bridge (the measured reality, not the hope):
- Only about 0.5% to 5% of Shorts viewers ever reach the long video, even when the bridge is done well.
  Plan for that. The Short has to earn the click on its own.
- A subscriber who arrived from a Short watches long videos far less often than one who arrived from a
  long video. More Shorts views alone will not move watch hours.
- The bridge only works when the Short and the long video are the SAME subject. A Short about one thing
  pointing at a long video about another converts close to zero.
- Do not end a Short with "full story on the channel". Name the exact question the long video answers,
  the one this Short deliberately left open."""


def paket_bloki() -> str:
    return PAKET


def shorts_bloki() -> str:
    return SHORTS + "\n\n" + KO_PRIK + "\n\n" + PAKET


def uzun_bloki() -> str:
    return UZUN + "\n\n" + PAKET
