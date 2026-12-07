"""Face ID davomat tizimi vositasi — faqat o'qish."""
from __future__ import annotations

from ..integrations import faceid
from . import P, params, tool


@tool(
    "faceid_stats", "Face ID hisoboti",
    "Live READ-ONLY numbers from the owner's Face ID attendance SaaS: client companies (active / trial / expired / "
    "blocked), new sign-ups this week, subscriptions ending within 3 days, employees, revenue this month and total, "
    "failed logins in 24 h, and a per-company table. Jarvis can NOT change anything there (extend/block are done by "
    "the owner in the Ega kabineti). Project docs: (Face ID loyiha papkasi).",
    params([], refresh=P("boolean", "Force fresh data instead of 1-minute cache")),
    available=faceid.connected, timeout=60,
)
async def faceid_stats(refresh: bool = False, ctx=None) -> str:
    d = await faceid.stats(force=bool(refresh))
    s = d["summary"]
    lines = [
        f"Mijoz kompaniyalar: {s['total']} (faol {s['active']}, sinovda {s['trial']}, muddati o'tgan {s['expired']}, "
        f"bloklangan {s['blocked']}); 7 kunda yangi: {s['new_7d']}; 3 kunda muddati tugaydi: {s['expiring_3d']}",
        f"Xodimlar jami: {s['employees']}; shu oy tushum: ${d['paid_month']:,.2f}; jami tushum: ${d['paid_total']:,.2f}; "
        f"oylik narx: ${d['price_usd']}; kurs: {d['usd_rate']} so'm",
        f"So'nggi 24 soatda muvaffaqiyatsiz kirishlar: {d['failed_logins_24h']}",
        "Kompaniyalar:",
    ]
    for c in d["companies"]:
        left = "—" if c["days_left"] is None else f"{c['days_left']} kun"
        lines.append(f"- {c['name']} ({c['code']}): {c['status']}, muddati {c['paid_until']} ({left}), "
                     f"xodimlar {c['emps']}, to'lagan ${c['paid_sum']}, oxirgi kirish {c['last_seen'] or '—'}")
    lines.append("Ega kabineti: https://faceid-davomad.vercel.app/?ega")
    return "\n".join(lines)
