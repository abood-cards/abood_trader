import asyncio
import html
import inspect
import json
import os
import re
import statistics
import sys
from collections import deque
import time
from datetime import datetime, timezone, timedelta
import aiohttp
from aiohttp import web
import websockets

try:
    from telethon import TelegramClient, events
    from telethon.sessions import StringSession
    TELETHON_AVAILABLE = True
except ImportError:
    TELETHON_AVAILABLE = False

if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

# ==========================================
# 1. إعدادات الربط والتوقيت (عدّلها بسهولة من هنا)
# ==========================================
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "ضع_توكن_بوت_تليجرام_هنا")
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "ضع_رقم_الآيدي_الخاص_بك_هنا")
CHANNEL_ID = os.getenv("CHANNEL_ID", "ضع_اي_دي_القناة_هنا")

# إعدادات قنوات الخدمات الجديدة (يمكن تعديلها من لوحة الإعدادات وتُحفظ تلقائيًا)
THUGURAT_CHANNEL_ID = os.getenv("THUGURAT_CHAT_ID", "-1003876033893").strip()
JOCKER1M_CHANNEL_ID = os.getenv("JOCKER1M_CHAT_ID", "-1002645182427").strip()

# متغيرات ربط الحساب الشخصي عبر Telethon لالتقاط إشارات القنوات العامة تلقائياً 24/7
TG_API_ID = os.getenv("TG_API_ID", "").strip()
TG_API_HASH = os.getenv("TG_API_HASH", "").strip()
TG_SESSION_STRING = os.getenv("TG_SESSION_STRING", "").strip()

# المتغير الثابت للفحص والدخول قبل إغلاق الشمعة/الصفقة بأجزاء الثانية
DEFAULT_LEAD_SECONDS = 0.08

# تعويض فارق أجزاء الثانية بين ساعة Render وساعة سيرفر Pocket Option
SERVER_CLOCK_OFFSET = 0.0

# إزاحة تأخير بسيطة بالملي ثانية لدخول إشارات القناة في بداية الشمعة الجديدة تماماً (00.0xx) دون التقدم للثانية 59
SIGNAL_ENTRY_OFFSET = 0.25

# تأخير إضافي بأجزاء الثانية لضبط لحظة التدبيلة بدقة
MARTINGALE_OFFSET = 0.0

# جلسة الديمو الافتراضية (تُقرأ من Render Environment Variables)
DEFAULT_AUTH_FRAME = os.getenv(
    "PO_AUTH_FRAME",
    '42["auth",{"session":"et97hpjdhses78itun3rk2peld","isDemo":1,"uid":142271281,"platform":2,"isFastHistory":true,"isOptimized":true}]'
)

# جلسة الحساب الحقيقي الافتراضية (أضف PO_LIVE_AUTH_FRAME في متغيرات البيئة على Render)
DEFAULT_LIVE_AUTH_FRAME = os.getenv(
    "PO_LIVE_AUTH_FRAME",
    ""
)

ACCOUNTS_FILE = "accounts.json"
STATE_FILE = "bot_state.json"

FALLBACK_CURRENCIES = [
    "EURUSD_otc", "GBPUSD_otc", "USDJPY_otc", "AUDUSD_otc", "USDCAD_otc",
    "USDCHF_otc", "NZDUSD_otc", "EURJPY_otc", "GBPJPY_otc", "EURGBP_otc",
    "AUDCAD_otc", "AUDJPY_otc", "CADJPY_otc", "CHFJPY_otc", "EURAUD_otc",
    "EURCAD_otc", "GBPAUD_otc", "GBPCAD_otc", "USDINR_otc", "USDBRL_otc",
    "USDCOP_otc", "USDMXN_otc", "USDZAR_otc", "USDSGD_otc",
    "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF",
    "NZDUSD", "EURJPY", "GBPJPY", "EURGBP", "AUDCAD", "AUDJPY",
    "CADJPY", "CHFJPY", "EURAUD", "EURCAD", "GBPAUD", "GBPCAD"
]

FALLBACK_CRYPTO = [
    "BTCUSD_otc", "ETHUSD_otc", "LTCUSD_otc", "XRPUSD_otc", "SOLUSD_otc",
    "BNBUSD_otc", "DOGEUSD_otc", "ADAUSD_otc", "DOTUSD_otc", "AVAXUSD_otc",
    "LINKUSD_otc", "MATICUSD_otc", "TONUSD_otc", "TRON_otc"
]

FALLBACK_STOCKS = [
    "#AAPL_otc", "#MSFT_otc", "#TSLA_otc", "#AMZN_otc", "#GOOGL_otc",
    "#META_otc", "#NVDA_otc", "#NFLX_otc", "#INTC_otc", "#AMD_otc",
    "#BA_otc", "#DIS_otc", "#JPM_otc", "#V_otc", "#MCD_otc", "#KO_otc", "#BABA_otc"
]

SCAN_INTERVAL_PER_PAIR = 3
TRADE_DURATION = 60
TZ_UTC3 = timezone(timedelta(hours=3))
TZ_EGYPT = timezone(timedelta(hours=2))

# أسماء الخدمات وترتيبها في الواجهة
SERVICE_ORDER = ["CHESS", "FUTURE", "JOCKER15M", "JOCKER1M", "THUGURAT"]
SERVICE_TITLES = {
    "CHESS": "♟ الشطرنج",
    "FUTURE": "🗓️ المستقبلية",
    "JOCKER15M": "🃏 جوكر 15 دقيقة",
    "JOCKER1M": "🃏 جوكر 1 دقيقة",
    "THUGURAT": "🕳️ الثغرات",
}
# ==========================================


def log(tag: str, msg: str):
    now = datetime.now(tz=TZ_UTC3).strftime("%H:%M:%S.%f")[:-3]
    print(f"[{now}] [{tag}] {msg}", flush=True)


def to_superscript(num: int) -> str:
    sup_map = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
    return str(num).translate(sup_map)


def normalize_ts(raw_ts) -> float:
    ts = float(raw_ts)
    if ts > 10_000_000_000:
        ts /= 1000.0
    return ts


def candle_color(open_price: float, close_price: float) -> str:
    if close_price >= open_price:
        return "GREEN"
    return "RED"


def candle_body_size(candle: dict) -> float:
    return abs(float(candle["close"]) - float(candle["open"]))


def color_label(color: str) -> str:
    if color == "GREEN":
        return "🟢 أخضر"
    elif color == "RED":
        return "🔴 أحمر"
    return "⚪ غير متاح"


def make_progress_bar(count: int, total: int, length: int = 10) -> str:
    if total <= 0 or count <= 0:
        return "░" * length
    filled = max(1, round((count / total) * length)) if count > 0 else 0
    filled = min(length, filled)
    return "█" * filled + "░" * (length - filled)


def format_money(val: float) -> str:
    return f"{int(val):,}" if float(val).is_integer() else f"{val:,.2f}"


def parse_auth_frame(frame: str) -> dict | None:
    try:
        clean = frame.strip()
        if not clean.startswith('42["auth",'):
            return None
        parsed = json.loads(clean[2:])
        if isinstance(parsed, list) and len(parsed) >= 2 and isinstance(parsed[1], dict):
            return parsed[1]
    except Exception:
        pass
    return None


def make_auth_frame(session_str: str, uid_val: str | int, is_demo: bool) -> str:
    try:
        uid_clean = int(uid_val)
    except (ValueError, TypeError):
        uid_clean = str(uid_val)
    payload = {
        "session": str(session_str).strip(),
        "isDemo": 1 if is_demo else 0,
        "uid": uid_clean,
        "platform": 2,
        "isFastHistory": True,
        "isOptimized": True
    }
    return f'42["auth",{json.dumps(payload, separators=(",", ":"))}]'


def build_auth_frame_with_mode(frame: str, is_demo: bool) -> str:
    payload = parse_auth_frame(frame)
    if payload is None:
        return frame
    payload["isDemo"] = 1 if is_demo else 0
    return f'42["auth",{json.dumps(payload, separators=(",", ":"))}]'


# ==========================================
# دوال حساب المؤشرات الفنية (بدون مكتبات خارجية)
# ==========================================
def extract_future_detailed_trades(text: str) -> list[dict]:
    """
    يستخرج كل صفقة بالتفصيل مع نصها الأصلي المنظم وترتيبها حسب الوقت (الساعة:الدقيقة) لكل يوم في يومه.
    """
    if not text:
        return []
    u = text.upper()
    if any(skip_k in u for skip_k in ("فيديو تعليمي", "رسالة مثبتة", "لنفترض", "إعلان", "مسابقة")):
        if not re.search(r'(?:CALL|PUT|WIN|LOSS|✅|❌|✔|✖|✓|✗)', u):
            return []

    trades = []
    pattern = re.compile(
        r'(?:^|\n)\s*(#?[A-Z]{2,6}/?[A-Z]{2,6}(?:[\s\-_]*OTC)?)\s+'
        r'(\d{1,2}:\d{2})(?::\d{2})?\s+'
        r'(?:(\d{1,2})\s*M|M\s*(\d{1,2}))\s*\n?\s*'
        r'(CALL|PUT)\b([^\n]*)',
        re.IGNORECASE | re.MULTILINE
    )
    matches = list(pattern.finditer(u))
    for i_m, m in enumerate(matches):
        pair = m.group(1).upper().strip()
        t_str = m.group(2).strip()
        tf_num = m.group(3) or m.group(4) or "1"
        tf_str = f"{tf_num}M"
        direction = m.group(5).upper().strip()
        same_line_tail = (m.group(6) or "").strip()

        seg_from = m.end()
        seg_to = matches[i_m + 1].start() if (i_m + 1) < len(matches) else len(u)
        block = u[seg_from:seg_to]
        footer_cut = re.search(r'(?:توقيت\s*المنص|انتباه\s*زمن)', block)
        if footer_cut:
            block = block[:footer_cut.start()]

        full_tail = (same_line_tail + " " + block).strip()

        if re.search(r'(?:❌|✖|✗|\bLOSS\b)', full_tail):
            oc = "LOSS"
            badge = "❌ خسارة"
            sym_res = "❌"
        else:
            checks = re.findall(r'(?:✅|✔|☑|✓)', full_tail)
            if len(checks) >= 2:
                oc = "WIN_MTG"
                badge = "✔️✔️ ربح (تدبيلة)"
                sym_res = "✔️✔️"
            elif len(checks) == 1:
                oc = "WIN_DIRECT"
                badge = "✔️ ربح (مباشر)"
                sym_res = "✔️"
            else:
                oc = "PENDING"
                badge = "⏳ بدون نتيجة"
                sym_res = ""

        hh_mm = t_str.split(":")
        sort_mins = int(hh_mm[0]) * 60 + int(hh_mm[1])
        raw_card = f"{pair} {t_str} {tf_str}\n{direction} {sym_res}".strip()
        trades.append({
            "pair": pair,
            "time": t_str,
            "sort_mins": sort_mins,
            "tf": tf_str,
            "dir": direction,
            "outcome": oc,
            "badge": badge,
            "raw_card": raw_card
        })
    return trades


def extract_future_outcomes_list(text: str) -> list[str]:
    """
    يستخرج نتائج الصفقات بدقة عالية من رسائل الإشارات المستقبلية المجمعة أو الفردية:
    - "WIN_DIRECT": صح واحد (✔️ / ✅ / ✔ / ✓) -> ربح من أول دخول
    - "WIN_MTG": صحين (✔️✔️ / ✅✅ / ✔✔ / ✓✓ أو علامة صح مزدوجة) -> ربح مع تدبيلة
    - "LOSS": خطأ (❌ / ✖ / ✗) -> خسارة
    يتجاهل الرسائل التعليمية أو المثبتة أو الإعلانات العامة غير المرتبطة بالصفقات.
    """
    if not text:
        return []
    u = text.upper()
    if any(skip_k in u for skip_k in ("فيديو تعليمي", "رسالة مثبتة", "لنفترض", "إعلان", "مسابقة")):
        if not re.search(r'(?:CALL|PUT|WIN|LOSS|✅|❌|✔|✖|✓|✗)', u):
            return []

    outcomes = []
    trade_headers = list(re.finditer(
        r'(?:^|\n)\s*(?:#?[A-Z]{2,6}/?[A-Z]{2,6}(?:[\s\-_]*OTC)?\s+)?\d{1,2}:\d{2}(?::\d{2})?\s+(?:\d{1,2}\s*M|M\s*\d{1,2})\s*\n?\s*(?:CALL|PUT)\b',
        u,
        re.IGNORECASE | re.MULTILINE
    ))

    if len(trade_headers) >= 2:
        for i_h, h_match in enumerate(trade_headers):
            seg_from = h_match.end()
            seg_to = trade_headers[i_h + 1].start() if (i_h + 1) < len(trade_headers) else len(u)
            block = u[seg_from:seg_to]
            footer_cut = re.search(r'(?:توقيت\s*المنص|انتباه\s*زمن)', block)
            if footer_cut:
                block = block[:footer_cut.start()]

            if re.search(r'(?:❌|✖|✗|\bLOSS\b)', block):
                outcomes.append("LOSS")
            else:
                checks = re.findall(r'(?:✅|✔|☑|✓)', block)
                if len(checks) >= 2:
                    outcomes.append("WIN_MTG")
                elif len(checks) == 1:
                    outcomes.append("WIN_DIRECT")
        if outcomes:
            return outcomes

    if re.search(r'(?:❌|✖|✗|\bLOSS\b|خسارة)', u):
        if not re.search(r'(?:✅|✔|☑|✓|\bWIN\b)', u):
            return ["LOSS"]
        if re.search(r'(?:❌|✖|✗|\bLOSS\b)\s*$', u.strip()):
            return ["LOSS"]

    checks_all = re.findall(r'(?:✅|✔|☑|✓)', u)
    if len(checks_all) >= 2:
        return ["WIN_MTG"]
    if len(checks_all) == 1 or re.search(r'(?:\bWIN\b|ربح)', u):
        return ["WIN_DIRECT"]

    return []


def parse_jocker15m_signal(text: str, now_utc3: datetime) -> dict | None:
    """
    يحلل صيغة قناة جوكر 15 دقيقة:
    》 JOKER 15 M 《
    🇪🇺 EURUSD
    🟢 CALL
    🕟 10:15
    ⌛ 15 minutos
    (سطري «Win: … | Loss: …» و«Esse par: …» إحصائيات وليست إشارة)
    """
    if not text:
        return None
    stripped = text.strip()
    # رسائل النتيجة: ✅ ➔ EURUSD 10:15 ⬆️ / ✅1G ➔ EURUSD 10:15 ⬆️
    if stripped.startswith(("✅", "☑️", "✔️")) or "➔" in text:
        return None

    direction = None
    for line in text.splitlines():
        u = line.upper()
        if "CALL" in u:
            direction = "call"
            break
        if "PUT" in u:
            direction = "put"
            break
    if direction is None:
        return None

    time_m = re.search(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)", text)
    if not time_m:
        return None
    hh = int(time_m.group(1))
    mm = int(time_m.group(2))
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None

    pair = None
    for line in text.splitlines():
        cand = _fx_pair_from_line(line)
        if cand:
            pair = cand
            break
    if not pair:
        return None
    base_code, is_otc = pair

    dur_m = re.search(r"(\d{1,2})\s*(?:MINUTOS?|MINUTES?|MIN)\b", text.upper())
    dur_min = int(dur_m.group(1)) if dur_m else 15
    if not (1 <= dur_min <= 60):
        dur_min = 15

    target_dt = now_utc3.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if (now_utc3 - target_dt).total_seconds() > 43200:
        target_dt += timedelta(days=1)

    return {
        "raw_pair": f"{base_code}-OTC" if is_otc else base_code,
        "base_code": base_code,
        "is_otc": is_otc,
        "direction": direction,
        "duration_sec": dur_min * 60,
        "duration_label": f"{dur_min}M",
        "entry_time_utc3_str": target_dt.strftime("%H:%M:%S"),
        "entry_epoch_utc": target_dt.timestamp(),
    }


def _fx_pair_from_line(line: str) -> tuple[str, bool] | None:
    """يستخرج زوجًا من سطر مثل «🇪🇺 EURUSD» أو «AUDCAD-OTCp» ويتحقق من العملتين."""
    if not line:
        return None
    letters = re.sub(r"[^A-Za-z]", "", line).upper()
    if not letters:
        return None
    return _normalize_channel_pair(letters)


def _normalize_channel_pair(raw: str) -> tuple[str, bool] | None:
    """
    يطبّع اسم الزوج القادم من القنوات إلى (الكود الأساسي, هل_OTC؟).
    يدعم صيغًا مثل: EURUSD-OTCp / EURUSD_OTC / EURUSD / EUR/USD / #EURUSD.
    """
    if not raw:
        return None
    token = raw.upper().replace(" ", "").replace("#", "")
    token = token.replace("-", "_").replace("/", "")
    # إهمال حرف p الأخير الذي تلحقه القنوات بآخر اسم الزوج (EURUSD-OTCp)
    if token.endswith("P") and (token[:-1].endswith("OTC") or (len(token) == 7 and token[:-1].isalpha())):
        token = token[:-1]
    if token.endswith("otc".upper()):
        base = token[:-3]
        base = base.rstrip("_-")
    elif "OTC" in token:
        base = token.replace("OTC", "")
        base = base.rstrip("_-")
    else:
        base = token
    base = base.replace("_", "").replace("-", "")
    if not re.fullmatch(r"[A-Z]{3,8}", base):
        return None
    if len(base) == 6 and (base[:3] not in THUGURAT_CURRENCY_CODES or base[3:] not in THUGURAT_CURRENCY_CODES):
        return None
    return base, ("OTC" in token)


THUGURAT_CURRENCY_CODES = {  # noqa: E305
    "USD", "EUR", "GBP", "JPY", "CHF", "AUD", "CAD", "NZD", "CNY", "INR",
    "BRL", "MXN", "ZAR", "SGD", "TRY", "NOK", "SEK", "PLN", "DKK", "HKD",
    "RUB", "ARS", "CLP", "COP", "PEN", "PHP", "IDR", "MYR", "THB", "AED",
    "SAR", "EGP", "QAR", "KWD", "BHD", "OMR", "JOD", "ILS", "CZK", "HUF",
}


def normalize_thugurat_pair(raw: str) -> dict | None:
    """
    يحلل رسالة «اسم الزوج» داخل جلسة الثغرات: CHFJPY / AUDCHF / EUR/GBP / EURGBP.
    يرفض أي زوج فيه OTC (السوق الحقيقي فقط).
    """
    if not raw:
        return None
    t = raw.strip().upper()
    if not t or len(t) > 24:
        return None
    m = re.fullmatch(r"#?([A-Z]{3})\s*[/\-_ ]\s*([A-Z]{3})(?:\s*[-_/]?\s*(OTC))?", t)
    if m:
        base = f"{m.group(1)}{m.group(2)}"
        is_otc = bool(m.group(3))
    else:
        m2 = re.fullmatch(r"#?([A-Z]{6})(?:\s*[-_/]?\s*(OTC))?", t)
        if not m2:
            return None
        base = m2.group(1)
        is_otc = bool(m2.group(2))
    # التحقق من أن الطرفين عملات حقيقية (يمنع التقاط كلمات دردشة من 6 حروف مثل THANKS)
    if base[:3] not in THUGURAT_CURRENCY_CODES or base[3:] not in THUGURAT_CURRENCY_CODES:
        return None
    return {"base_code": base, "is_otc": is_otc, "raw_pair": base}


def normalize_thugurat_duration(raw: str) -> int | None:
    """يحلل مدة الجلسة: 1M / 2M / 3M / 1 MIN / 2 MINUTES. يرجع الثواني."""
    if not raw:
        return None
    t = raw.strip().upper().replace(" ", "")
    m = re.fullmatch(r"(\d{1,2})(?:M|MIN|MINS|MINUTE|MINUTES)", t)
    if not m:
        return None
    mins = int(m.group(1))
    if 1 <= mins <= 60:
        return mins * 60
    return None


def is_thugurat_warning(text: str) -> bool:
    """رسالة التحذير الأولى التي تبدأ بها جلسة الثغرات."""
    if not text:
        return False
    u = text.upper()
    if ("تحذير المخاطر" in text) or ("إخلاء المسؤولية" in text) or ("اخلال المسؤولية" in text):
        return True
    if ("WARNING" in u) or ("DISCLAIMER" in u):
        return True
    if ("LET" in u and "START" in u) and (("HELLO" in u) or ("السلام" in text) or ("مرحبا" in text)):
        return True
    return False


def is_thugurat_session_start(text: str) -> bool:
    """أول رسالة «بسم الله» بعد التحذير = اعتماد بدء الجلسة."""
    return bool(text) and ("بسم الله" in text)


def is_thugurat_session_end(text: str) -> bool:
    if not text:
        return False
    t = text.strip()
    return t.startswith("انتهت جلسة") or t.startswith("انتهت الجلسة") or ("انتهت جلسة" in t[:25])


GREEN_STICKER_EMOJIS = {"🟢", "🟩", "✅", "☑️", "✔️", "✓", "⬆️", "⬆", "🔼", "📈", "💚"}
RED_STICKER_EMOJIS = {"🔴", "🟥", "❌", "✖️", "✖", "❌", "⬇️", "⬇", "🔽", "📉", "🛑"}


def classify_sticker_emoji(emoji: str) -> str | None:
    """احتياطي عند غياب مُعرّفات الملصقات: تصنيف اتجاه الملصق من إيموجي الملصق."""
    if not emoji:
        return None
    clean = emoji.strip()
    for ch in clean:
        if ch in GREEN_STICKER_EMOJIS:
            return "call"
        if ch in RED_STICKER_EMOJIS:
            return "put"
    up = clean.upper()
    if "CALL" in up or "BUY" in up or "UP" in up:
        return "call"
    if "PUT" in up or "SELL" in up or "DOWN" in up:
        return "put"
    return None


def parse_jocker1m_signal(text: str, now_utc3: datetime) -> dict | None:
    """
    يحلل رسائل خدمة «جوكر 1 دقيقة» (قناة Joker Trading ʙᴏᴛ VIP 🔵):
    📊 EURUSD-OTCp
    ⏰ 12:08 PM
    ⌛ 1 Minutes
    🟢 CALL UP ⬆️
    🚧 Joker Trading 🚧

    - يهمل حرف p الأخير بآخر اسم الزوج (EURUSD-OTCp -> EURUSD_otc).
    - يحوّل وقت PM/AM إلى 24 ساعة بتوقيت UTC+3.
    - المدة ثابتة 60 ثانية.
    - رسائل النتائج (🗓️ ... Profit ✅) ليست إشارات.
    """
    if not text:
        return None
    upper_txt = text.upper()
    if "PROFIT" in upper_txt:
        return None
    if "CALL" not in upper_txt and "PUT" not in upper_txt:
        return None

    time_m = re.search(r"(?:⏰|🕐|ENTRY|TIME)\s*[:：]?\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM)?", upper_txt)
    if not time_m:
        return None
    hh = int(time_m.group(1))
    mm = int(time_m.group(2))
    ss = int(time_m.group(3) or "0")
    ampm = (time_m.group(4) or "").upper()
    if ampm == "PM" and hh < 12:
        hh += 12
    elif ampm == "AM" and hh == 12:
        hh = 0
    if not (0 <= hh <= 23 and 0 <= mm <= 59 and 0 <= ss <= 59):
        return None

    cand = None
    pair_m = re.search(r"📊\s*([^\n]+)", text)
    if pair_m:
        cand = _normalize_channel_pair(pair_m.group(1).strip())
    if not cand:
        # السطر الأول عادةً زوج مع علم دولة (🇨🇦 AUDCAD-OTCp)
        for line in text.splitlines():
            if any(ch in line for ch in ("📊", "🇦", "🇧", "🇨", "🇩", "🇪", "🇫", "🇬", "🇭", "🇮", "🇯", "🇰",
                                          "🇱", "🇲", "🇳", "🇴", "🇵", "🇶", "🇷", "🇸", "🇹", "🇺", "🇻", "🇼",
                                          "🇽", "🇾", "🇿")):
                cand = _fx_pair_from_line(line)
                if cand:
                    break
    if not cand:
        cand = _fx_pair_from_line(text.splitlines()[0]) if text.splitlines() else None
    if not cand:
        log("JOCKER1M_SKIP", "لم أتعرف على الزوج في رسالة جوكر 1 دقيقة")
        return None
    base_code, is_otc = cand
    po_symbol = f"{base_code}_otc" if is_otc else base_code

    direction = "call" if "CALL" in upper_txt else "put"

    dur_m = re.search(r"⌛\s*(\d{1,2})\s*MIN", upper_txt)
    dur_min = int(dur_m.group(1)) if dur_m else 1
    if dur_min != 1:
        dur_min = 1
    duration_sec = 60

    target_dt = now_utc3.replace(hour=hh, minute=mm, second=ss, microsecond=0)
    if (now_utc3 - target_dt).total_seconds() > 43200:
        target_dt += timedelta(days=1)

    return {
        "raw_pair": f"{base_code}-OTC" if is_otc else base_code,
        "base_code": base_code,
        "po_symbol": po_symbol,
        "is_otc": is_otc,
        "direction": direction,
        "duration_sec": duration_sec,
        "duration_label": "1M",
        "entry_time_utc3_str": target_dt.strftime("%H:%M:%S"),
        "entry_epoch_utc": target_dt.timestamp(),
    }


def parse_future_signals_batch(text: str, now_utc3: datetime) -> list[dict]:
    """
    يحلل رسائل الإشارات المستقبلية المجمعة (1M و 15M وغيرها) بتوقيت المنصة +3:
    مثال:
    EURUSD 14:01 1M
    CALL ⬆️
    أو:
    EURGBP-OTC 13:09 1M
    PUT ⬇️
    أو:
    USDJPY 15:00 15M
    PUT ⬇️
    """
    if not text:
        return []

    results = []
    pattern = re.compile(
        r'(#?[A-Z]{2,6}/?[A-Z]{2,6}(?:[\s\-_]*OTC)?)\s+'
        r'(\d{1,2}):(\d{2})(?::(\d{2}))?\s+'
        r'(?:(\d{1,2})\s*M|M\s*(\d{1,2}))\s*'
        r'[^A-Za-z0-9]*(CALL|PUT)',
        re.IGNORECASE
    )

    for m in pattern.finditer(text):
        raw_pair = m.group(1).upper().strip()
        hh = int(m.group(2))
        mm = int(m.group(3))
        ss = int(m.group(4) or "0")
        dur_mins = int(m.group(5) or m.group(6) or "1")
        direction = m.group(7).lower()

        if not (0 <= hh <= 23 and 0 <= mm <= 59 and 0 <= ss <= 59):
            continue
        if dur_mins <= 0 or dur_mins > 60:
            dur_mins = 1

        clean_pair = raw_pair.replace("/", "").replace(" ", "").replace("-", "_")
        is_otc = "OTC" in clean_pair
        base_code = re.sub(r'_?OTC$', '', clean_pair)
        po_symbol = f"{base_code}_otc" if is_otc else base_code

        target_dt = now_utc3.replace(hour=hh, minute=mm, second=ss, microsecond=0)
        if (now_utc3 - target_dt).total_seconds() > 43200:
            target_dt += timedelta(days=1)

        entry_epoch_utc = target_dt.timestamp()
        results.append({
            "raw_pair": raw_pair,
            "base_code": base_code,
            "po_symbol": po_symbol,
            "is_otc": is_otc,
            "direction": direction,
            "duration_sec": dur_mins * 60,
            "duration_label": f"{dur_mins}M",
            "entry_time_utc3_str": target_dt.strftime("%H:%M:%S"),
            "entry_epoch_utc": entry_epoch_utc
        })

    return results


def calc_rsi(closes: list[float], period: int = 14) -> float | None:
    if len(closes) < period + 1:
        return None
    deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gains = [max(d, 0.0) for d in deltas]
    losses = [max(-d, 0.0) for d in deltas]

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period

    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def calc_bollinger(closes: list[float], period: int = 20, mult: float = 2.0) -> tuple[float, float, float] | None:
    if len(closes) < period:
        return None
    window = closes[-period:]
    mid = sum(window) / period
    variance = sum((x - mid) ** 2 for x in window) / period
    std = variance ** 0.5
    return (mid - mult * std), mid, (mid + mult * std)


def calc_stochastic(candles_list: list[dict], k_period: int = 5, smooth: int = 3) -> float | None:
    if len(candles_list) < k_period + smooth - 1:
        return None
    raw_k = []
    for i in range(len(candles_list) - smooth + 1, len(candles_list) + 1):
        window = candles_list[i - k_period:i]
        hh = max(c.get("high", max(c["open"], c["close"])) for c in window)
        ll = min(c.get("low", min(c["open"], c["close"])) for c in window)
        cc = window[-1]["close"]
        if hh == ll:
            raw_k.append(50.0)
        else:
            raw_k.append(((cc - ll) / (hh - ll)) * 100.0)
    return sum(raw_k) / len(raw_k)


def calc_atr(candles_list: list[dict], period: int = 14) -> float | None:
    if len(candles_list) < period + 1:
        return None
    trs = []
    for i in range(-period, 0):
        curr = candles_list[i]
        prev = candles_list[i - 1]
        h = curr.get("high", max(curr["open"], curr["close"]))
        l = curr.get("low", min(curr["open"], curr["close"]))
        pc = prev["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return sum(trs) / period


class AboodControlBot:
    def __init__(self):
        # وضع التشغيل الرئيسي للخدمات:
        # "CHESS" | "FUTURE" | "JOCKER15M" | "JOCKER1M" | "THUGURAT"
        self.bot_engine_mode = "CHESS"

        # ==========================================
        # إعدادات وضع الإشارات المستقبلية (FUTURE MODE — 1M & 15M)
        # ==========================================
        self.future_base_amount = 10.0
        self.future_mtg_steps = 1  # تدبيلة واحدة افتراضيًا كما طلبت
        self.future_mtg_multiplier = 2.0
        self.future_entry_delay = 0.25
        self.future_pending_queue = []
        self.future_stats_date = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        self.future_daily_records = []
        self.future_total_turnover = 0.0
        self.future_channel_id = os.getenv("FUTURE_CHANNEL_ID", "-1003626313353").strip()
        self.future_range_start_str = "01/11/2026"
        self.future_range_end_str = "05/12/2026"
        self.future_auto_watch_enabled = True
        self.future_last_auto_digest_date = ""
        self.future_win_limit_enabled = False
        self.future_win_target_total = 4
        self.future_win_remaining = 4
        self.last_future_analyzed_trades = []
        self.last_future_analyzed_range = ""
        self.jocker_range_start_str = "01/11/2026"
        self.jocker_range_end_str = "05/12/2026"

        # التشغيل المتعدد للخدمات (CHESS / FUTURE / JOCKER15M / JOCKER1M / THUGURAT)
        self.selected_service_view = "CHESS"
        self.svc_enabled = {
            "CHESS": True,
            "FUTURE": False,
            "JOCKER15M": False,
            "JOCKER1M": False,
            "THUGURAT": False,
        }
        self.svc_payout_filter_enabled = {
            "CHESS": True,
            "FUTURE": False,
            "JOCKER15M": False,
            "JOCKER1M": False,
            "THUGURAT": False,
        }
        self.svc_min_payout = {
            "CHESS": 90,
            "FUTURE": 80,
            "JOCKER15M": 80,
            "JOCKER1M": 80,
            "THUGURAT": 80,
        }

        # إعدادات خدمة Jocker15M (مدة ثابتة 15M)
        self.jocker_base_amount = 10.0
        self.jocker_mtg_steps = 1
        self.jocker_mtg_multiplier = 2.0
        self.jocker_entry_delay = 0.25
        self.jocker_chat_id = os.getenv("JOCKER15M_CHAT_ID", "-1003386981622").strip()
        self.jocker_pending_queue = []
        self.jocker_recent_ids = set()
        self.jocker_stats_date = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        self.jocker_daily_records = []
        self.jocker_total_turnover = 0.0
        self.jocker_win_limit_enabled = False
        self.jocker_win_target_total = 4
        self.jocker_win_remaining = 4

        # ==========================================
        # إعدادات خدمة «جوكر 1 دقيقة» (JOCKER1M)
        # ==========================================
        self.jocker1m_chat_id = os.getenv("JOCKER1M_CHAT_ID", JOCKER1M_CHANNEL_ID).strip()
        self.jocker1m_base_amount = 10.0
        self.jocker1m_mtg_steps = 1  # تدبيلة واحدة افتراضيًا (يمكن تعديلها من اللوحة)
        self.jocker1m_mtg_multiplier = 2.0
        self.jocker1m_entry_delay = 0.25
        self.jocker1m_pending_queue = []
        self.jocker1m_recent_ids = set()
        self.jocker1m_stats_date = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        self.jocker1m_daily_records = []
        self.jocker1m_total_turnover = 0.0
        self.jocker1m_win_limit_enabled = False
        self.jocker1m_win_target_total = 4
        self.jocker1m_win_remaining = 4

        # ==========================================
        # إعدادات خدمة «الثغرات» (THUGURAT — جلسات قناة 𝐣𝐨𝐤𝐞𝐫 𝐓𝐫𝐚𝐝𝐢𝐧𝐠 الثغرات)
        # ==========================================
        self.thugurat_chat_id = os.getenv("THUGURAT_CHAT_ID", THUGURAT_CHANNEL_ID).strip()
        self.thugurat_base_amount = 10.0
        self.thugurat_mtg_steps = 0
        self.thugurat_mtg_multiplier = 2.0
        self.thugurat_entry_delay = 0.5
        self.thugurat_pending_queue = []
        self.thugurat_recent_ids = set()
        self.thugurat_stats_date = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        self.thugurat_daily_records = []
        self.thugurat_total_turnover = 0.0
        self.thugurat_win_limit_enabled = False
        self.thugurat_win_target_total = 4
        self.thugurat_win_remaining = 4
        # حالة الجلسة: IDLE (لا جلسة) | WAITING_BASMALA (أُرسل التحذير) | ACTIVE (جلسة معتمدة)
        self.thugurat_session_state = "IDLE"
        self.thugurat_current_pair = None
        self.thugurat_current_duration = None
        self.thugurat_warning_copied = False
        self.thugurat_session_seq = 0
        # مُعرّفات الملصقين (تُسجّل مرة واحدة من لوحة الإعدادات)
        self.thugurat_buy_sticker = {}
        self.thugurat_sell_sticker = {}
        self.thugurat_last_msg_ts = 0.0
        self.thugurat_last_exec = {}
        self.thugurat_last_partial_notice = 0.0
        # تعلّم ملصق جديد بضغطة واحدة (بطاقة للأدمن + مهلة 15 ثانية)
        self.thugurat_pending_learn = None
        self.thugurat_learn_seq = 0
        self.thugurat_learn_timeout = 15.0
        # مرجع عميل Telethon المتصل (يُستخدم في التقاط آخر رسالة عند التشغيل)
        self.telethon_client = None

        # ==========================================
        # تشخيص القنوات (سطر لكل رسالة/قرار) — يظهر في «تحديث الحالة»
        # ==========================================
        self.channel_diag = deque(maxlen=40)
        self.last_channel_msg = {"THUGURAT": 0.0, "JOCKER15M": 0.0, "JOCKER1M": 0.0}
        # فرق ساعة خادم تليجرام عن ساعة الجهاز (يُصحَّح تلقائيًا حتى لا تُرفض الإشارات كمتأخرة)
        self.tg_clock_skew = 0.0

        # ==========================================
        # مسار تنفيذ مستقل لخدمة جوكر 1 دقيقة (مؤقت لكل إشارة)
        # ==========================================
        self.jocker1m_max_concurrent = 5          # عمليات دخول متزامنة (1..10)
        self.j1m_tasks = {}                       # id(item) -> asyncio.Task
        self.j1m_seen_keys = set()                # منع التكرار بمعرّف رسالة القناة فقط
        self.j1m_seen_order = deque(maxlen=1000)
        self.j1m_inflight = 0                     # عمليات دخول جارية الآن
        self.j1m_seq = 0
        self.j1m_max_delay = 0.0                  # أقصى تأخير تنفيذ ملاحظ
        self.j1m_exec_window = 12.0               # نافذة مسموحة بعد وقت الدخول

        # إحصائيات الشفافية لكل خدمة قنوات (تُصفَّر يوميًا)
        self._stats_today = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        self.svc_stats = {
            _c: {"received": 0, "executed": 0, "failed": 0, "last_msg_ts": 0.0,
                 "last_msg_txt": "", "rejects": deque(maxlen=3)}
            for _c in ("JOCKER1M", "JOCKER15M", "THUGURAT")
        }
        self._skew_diag_at = 0.0
        self._last_off_notice = {}

        # ==========================================
        # إعادة المحاولة عند فشل الدخول (سوق مغلق / خطأ المنصة)
        # ==========================================
        self.entry_retry_enabled = True
        self.entry_retry_window = 15.0      # ثواني نافذة إعادة المحاولة بعد وقت الدخول
        self.entry_retry_interval = 1.2     # بين كل محاولة وأخرى
        self.service_not_executed = {"FUTURE": 0, "JOCKER15M": 0, "JOCKER1M": 0, "THUGURAT": 0}
        self._retrying_trades = set()

        # الإعدادات الأساسية المشتركة (الحسابات + الحدود الدقيقة + التعزيز الذكي)
        self.is_running = False
        self.base_amount = 10.0
        self.martingale_enabled = True
        self.global_steps = 6
        self.pair_steps = 4
        self.min_payout = 90
        self.entry_lead_seconds = DEFAULT_LEAD_SECONDS

        # حالة اتصال مستمع Telethon (تُستخدم لخدمتي الثغرات وجوكر 1 دقيقة)
        self.telethon_connected = False

        # الوضع السريع (Turbo Mode)
        self.fast_mode = False

        # الشطرنج الشديد + الشمعة السادسة
        self.strict_chess_enabled = False
        self.strict_body_ratio = 0.25
        self.sixth_candle_enabled = False

        # ميزة المزدوج + عدد الصفقات المتزامنة
        self.max_locked_pairs = 1
        self.max_concurrent_trades = 1
        self.locked_candidates = []

        # ==========================================
        # نظام الحدود الدقيق (يعتمد على الرصيد الفعلي من السيرفر منذ لحظة البدء)
        # ==========================================
        self.limits_enabled = False
        self.profit_limit = 50.0
        self.loss_limit = 50.0
        self.limit_start_balance = None
        self.waiting_initial_balance = False

        # ==========================================
        # نظام المؤشرات والفلاتر (بإعدادات متوسطة ومتوازنة)
        # ==========================================
        self.indicators_enabled = False
        self.ind_bb_enabled = True
        self.ind_bb_zone = 0.70
        self.ind_rsi_enabled = True
        self.ind_rsi_period = 14
        self.ind_rsi_overbought = 62.0
        self.ind_rsi_oversold = 38.0
        self.ind_wick_enabled = True
        self.ind_stoch_enabled = False
        self.ind_stoch_overbought = 75.0
        self.ind_stoch_oversold = 25.0
        self.ind_atr_enabled = False
        self.last_ind_skip_log = {}

        # إدارة الحسابات ووضع التداول (تجريبي / حقيقي)
        self.accounts = []
        self.active_account_idx = 0
        self.is_demo_mode = True
        self.auth_frame = DEFAULT_AUTH_FRAME
        self.temp_new_acc_name = ""
        self.temp_new_acc_demo_frame = ""
        self._load_accounts_storage()

        # ==========================================
        # نظام التعزيز الذكي (يعتمد على الرصيد الفعلي وقمته - مشترك للوضعين)
        # ==========================================
        self.boost_enabled = False
        self.boost_mode = "CAPITAL"
        self.boost_increment = 10.0
        self.boost_target_wins = 5
        self.boost_wins_done = 0
        self.effective_base_amount = 10.0
        self.in_boost_recovery = False
        self.peak_balance = None
        self.current_cycle_spent = 0.0

        # وضع مواصلة النموذج بعد الربح من أول دخول
        self.continuation_enabled = False

        # نطاق المسح
        self.scan_scope = "CURRENCIES"

        self.assets_by_cat = {
            "CURRENCIES": list(FALLBACK_CURRENCIES),
            "CRYPTO": list(FALLBACK_CRYPTO),
            "STOCKS": list(FALLBACK_STOCKS),
        }
        self.asset_display_names = {}
        self.awaiting_input = None

        # بيانات السوق والشموع ونسب الأرباح
        self.candles = {}
        self.latest_prices = {}
        self.payouts = {}
        self.open_assets = set()
        self.subscribed_pairs = set()
        self.last_logged_state = {}
        self.pending_binary_event = None
        self.active_symbol = FALLBACK_CURRENCIES[0]
        self.authenticated = False
        self.ws = None
        self.http_session = None
        self.req_index = 100
        self.account_balance = None
        self.server_hour_shift = 0.0

        # نظام ربط الردود على رسائل القناة لكل صفقة (Reply Threading)
        self.channel_queue = asyncio.Queue()
        self.signal_seq = 0
        self.signal_msg_ids = {}

        # إدارة الصفقات المفتوحة
        self.mode = "SCANNING"
        self.active_trades = []
        self.trade_seq = 0
        self.global_step_index = 0
        self.pending_martingale_steps = []

        # سجل الإحصائيات اليومية للشطرنج + عائد التداول (Turnover)
        self.stats_date = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        self.daily_records = []
        self.total_turnover = 0.0
        self._load_bot_state()

    # ==========================================
    # حفظ واستعادة الإحصائيات والحدود بشكل خفيف
    # ==========================================
    def _load_bot_state(self):
        if not os.path.exists(STATE_FILE):
            return
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                st = json.load(f)
            if not isinstance(st, dict):
                return
            today_str = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")

            # إحصائيات الشطرنج
            if st.get("stats_date") == today_str:
                self.stats_date = today_str
                self.daily_records = list(st.get("daily_records", []))
                self.total_turnover = float(st.get("total_turnover", 0.0))

            # إعدادات المستقبلية
            if st.get("future_stats_date") == today_str:
                self.future_stats_date = today_str
                self.future_daily_records = list(st.get("future_daily_records", []))
                self.future_total_turnover = float(st.get("future_total_turnover", 0.0))
            self.future_base_amount = float(st.get("future_base_amount", 10.0))
            self.future_mtg_steps = int(st.get("future_mtg_steps", 1))
            self.future_mtg_multiplier = float(st.get("future_mtg_multiplier", 2.0))
            self.future_entry_delay = float(st.get("future_entry_delay", 0.25))
            self.future_win_limit_enabled = bool(st.get("future_win_limit_enabled", False))
            self.future_win_target_total = int(st.get("future_win_target_total", 4))
            self.future_win_remaining = int(st.get("future_win_remaining", self.future_win_target_total))
            if st.get("future_channel_id"):
                self.future_channel_id = str(st["future_channel_id"]).strip()
            if st.get("future_range_start_str"):
                self.future_range_start_str = str(st["future_range_start_str"]).strip()
            if st.get("future_range_end_str"):
                self.future_range_end_str = str(st["future_range_end_str"]).strip()

            # الحدود
            self.limits_enabled = bool(st.get("limits_enabled", False))
            self.profit_limit = float(st.get("profit_limit", 50.0))
            self.loss_limit = float(st.get("loss_limit", 50.0))
            self.strict_chess_enabled = bool(st.get("strict_chess_enabled", False))
            self.sixth_candle_enabled = bool(st.get("sixth_candle_enabled", False))

            # حالة الخدمات
            if isinstance(st.get("svc_enabled"), dict):
                for k, v in st["svc_enabled"].items():
                    if k in self.svc_enabled:
                        self.svc_enabled[k] = bool(v)
            if isinstance(st.get("svc_payout_filter_enabled"), dict):
                for k, v in st["svc_payout_filter_enabled"].items():
                    if k in self.svc_payout_filter_enabled:
                        self.svc_payout_filter_enabled[k] = bool(v)
            if isinstance(st.get("svc_min_payout"), dict):
                for k, v in st["svc_min_payout"].items():
                    if k in self.svc_min_payout:
                        self.svc_min_payout[k] = int(v)

            # إعدادات جوكر 15 دقيقة (تبقى كما هي محفوظة)
            self.jocker_base_amount = float(st.get("jocker_base_amount", 10.0))
            self.jocker_mtg_steps = int(st.get("jocker_mtg_steps", 1))
            self.jocker_mtg_multiplier = float(st.get("jocker_mtg_multiplier", 2.0))
            self.jocker_entry_delay = float(st.get("jocker_entry_delay", 0.25))
            if st.get("jocker_chat_id"):
                self.jocker_chat_id = str(st["jocker_chat_id"]).strip()
            if st.get("jocker_stats_date") == today_str:
                self.jocker_stats_date = today_str
                self.jocker_daily_records = list(st.get("jocker_daily_records", []))
                self.jocker_total_turnover = float(st.get("jocker_total_turnover", 0.0))
            self.jocker_win_limit_enabled = bool(st.get("jocker_win_limit_enabled", False))
            self.jocker_win_target_total = int(st.get("jocker_win_target_total", 4))
            self.jocker_win_remaining = int(st.get("jocker_win_remaining", self.jocker_win_target_total))

            # إعدادات جوكر 1 دقيقة
            self.jocker1m_base_amount = float(st.get("jocker1m_base_amount", 10.0))
            self.jocker1m_mtg_steps = int(st.get("jocker1m_mtg_steps", 1))
            self.jocker1m_mtg_multiplier = float(st.get("jocker1m_mtg_multiplier", 2.0))
            self.jocker1m_entry_delay = float(st.get("jocker1m_entry_delay", 0.25))
            if st.get("jocker1m_chat_id"):
                self.jocker1m_chat_id = str(st["jocker1m_chat_id"]).strip()
            if st.get("jocker1m_stats_date") == today_str:
                self.jocker1m_stats_date = today_str
                self.jocker1m_daily_records = list(st.get("jocker1m_daily_records", []))
                self.jocker1m_total_turnover = float(st.get("jocker1m_total_turnover", 0.0))
            self.jocker1m_win_limit_enabled = bool(st.get("jocker1m_win_limit_enabled", False))
            self.jocker1m_win_target_total = int(st.get("jocker1m_win_target_total", 4))
            self.jocker1m_win_remaining = int(st.get("jocker1m_win_remaining", self.jocker1m_win_target_total))

            # إعدادات الثغرات
            self.thugurat_base_amount = float(st.get("thugurat_base_amount", 10.0))
            self.thugurat_mtg_steps = int(st.get("thugurat_mtg_steps", 0))
            self.thugurat_mtg_multiplier = float(st.get("thugurat_mtg_multiplier", 2.0))
            self.thugurat_entry_delay = float(st.get("thugurat_entry_delay", 0.5))
            if st.get("thugurat_chat_id"):
                self.thugurat_chat_id = str(st["thugurat_chat_id"]).strip()
            if st.get("thugurat_stats_date") == today_str:
                self.thugurat_stats_date = today_str
                self.thugurat_daily_records = list(st.get("thugurat_daily_records", []))
                self.thugurat_total_turnover = float(st.get("thugurat_total_turnover", 0.0))
            self.thugurat_win_limit_enabled = bool(st.get("thugurat_win_limit_enabled", False))
            self.thugurat_win_target_total = int(st.get("thugurat_win_target_total", 4))
            self.thugurat_win_remaining = int(st.get("thugurat_win_remaining", self.thugurat_win_target_total))
            if isinstance(st.get("thugurat_buy_sticker"), dict):
                self.thugurat_buy_sticker = dict(st["thugurat_buy_sticker"])
            if isinstance(st.get("thugurat_sell_sticker"), dict):
                self.thugurat_sell_sticker = dict(st["thugurat_sell_sticker"])
            self.entry_retry_enabled = bool(st.get("entry_retry_enabled", True))
            self.jocker1m_max_concurrent = max(1, min(10, int(st.get("jocker1m_max_concurrent", 5))))
            if isinstance(st.get("service_not_executed"), dict):
                for _k, _v in st["service_not_executed"].items():
                    if _k in self.service_not_executed:
                        self.service_not_executed[_k] = int(_v)
            # الجلسة لا تُستأنف بعد إعادة التشغيل (تبدأ نظيفة)
            self.thugurat_session_state = "IDLE"
            self.thugurat_current_pair = None
            self.thugurat_current_duration = None

            saved_engine = str(st.get("bot_engine_mode", "CHESS")).upper()
            self.bot_engine_mode = saved_engine if saved_engine in self.svc_enabled else "CHESS"
            saved_view = str(st.get("selected_service_view", self.bot_engine_mode)).upper()
            if saved_view in self.svc_enabled:
                self.selected_service_view = saved_view
        except Exception as e:
            log("STATE_WARN", f"تعذر قراءة ملف الحالة: {e}")

    def _save_bot_state(self):
        try:
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                json.dump({
                    "bot_engine_mode": self.bot_engine_mode,
                    "selected_service_view": self.selected_service_view,
                    "svc_enabled": self.svc_enabled,
                    "svc_payout_filter_enabled": self.svc_payout_filter_enabled,
                    "svc_min_payout": self.svc_min_payout,
                    "limits_enabled": self.limits_enabled,
                    "profit_limit": self.profit_limit,
                    "loss_limit": self.loss_limit,
                    "strict_chess_enabled": self.strict_chess_enabled,
                    "sixth_candle_enabled": self.sixth_candle_enabled,
                    "stats_date": self.stats_date,
                    "daily_records": self.daily_records,
                    "total_turnover": self.total_turnover,
                    # المستقبلية
                    "future_base_amount": self.future_base_amount,
                    "future_mtg_steps": self.future_mtg_steps,
                    "future_mtg_multiplier": self.future_mtg_multiplier,
                    "future_entry_delay": self.future_entry_delay,
                    "future_win_limit_enabled": self.future_win_limit_enabled,
                    "future_win_target_total": self.future_win_target_total,
                    "future_win_remaining": self.future_win_remaining,
                    "future_channel_id": self.future_channel_id,
                    "future_range_start_str": self.future_range_start_str,
                    "future_range_end_str": self.future_range_end_str,
                    "future_stats_date": self.future_stats_date,
                    "future_daily_records": self.future_daily_records,
                    "future_total_turnover": self.future_total_turnover,
                    # جوكر 15 دقيقة
                    "jocker_base_amount": self.jocker_base_amount,
                    "jocker_mtg_steps": self.jocker_mtg_steps,
                    "jocker_mtg_multiplier": self.jocker_mtg_multiplier,
                    "jocker_entry_delay": self.jocker_entry_delay,
                    "jocker_chat_id": self.jocker_chat_id,
                    "jocker_stats_date": self.jocker_stats_date,
                    "jocker_daily_records": self.jocker_daily_records,
                    "jocker_total_turnover": self.jocker_total_turnover,
                    "jocker_win_limit_enabled": self.jocker_win_limit_enabled,
                    "jocker_win_target_total": self.jocker_win_target_total,
                    "jocker_win_remaining": self.jocker_win_remaining,
                    # جوكر 1 دقيقة
                    "jocker1m_base_amount": self.jocker1m_base_amount,
                    "jocker1m_mtg_steps": self.jocker1m_mtg_steps,
                    "jocker1m_mtg_multiplier": self.jocker1m_mtg_multiplier,
                    "jocker1m_entry_delay": self.jocker1m_entry_delay,
                    "jocker1m_chat_id": self.jocker1m_chat_id,
                    "jocker1m_stats_date": self.jocker1m_stats_date,
                    "jocker1m_daily_records": self.jocker1m_daily_records,
                    "jocker1m_total_turnover": self.jocker1m_total_turnover,
                    "jocker1m_win_limit_enabled": self.jocker1m_win_limit_enabled,
                    "jocker1m_win_target_total": self.jocker1m_win_target_total,
                    "jocker1m_win_remaining": self.jocker1m_win_remaining,
                    # الثغرات
                    "thugurat_base_amount": self.thugurat_base_amount,
                    "thugurat_mtg_steps": self.thugurat_mtg_steps,
                    "thugurat_mtg_multiplier": self.thugurat_mtg_multiplier,
                    "thugurat_entry_delay": self.thugurat_entry_delay,
                    "thugurat_chat_id": self.thugurat_chat_id,
                    "thugurat_stats_date": self.thugurat_stats_date,
                    "thugurat_daily_records": self.thugurat_daily_records,
                    "thugurat_total_turnover": self.thugurat_total_turnover,
                    "thugurat_win_limit_enabled": self.thugurat_win_limit_enabled,
                    "thugurat_win_target_total": self.thugurat_win_target_total,
                    "thugurat_win_remaining": self.thugurat_win_remaining,
                    "thugurat_buy_sticker": self.thugurat_buy_sticker,
                    "thugurat_sell_sticker": self.thugurat_sell_sticker,
                    "entry_retry_enabled": self.entry_retry_enabled,
                    "jocker1m_max_concurrent": self.jocker1m_max_concurrent,
                    "service_not_executed": self.service_not_executed,
                }, f, ensure_ascii=False, indent=2)
        except Exception as e:
            log("STATE_WARN", f"تعذر حفظ ملف الحالة: {e}")

    # ==========================================
    # محرك الحدود فائق الدقة (الرصيد الفعلي الصافي + التقييد الذكي لعدد الصفقات)
    # ==========================================
    def capture_start_balance_on_run(self):
        if self.account_balance is not None and not self.active_trades:
            bal = float(self.account_balance)
            self.limit_start_balance = bal
            self.waiting_initial_balance = False
            if self.peak_balance is None or bal > self.peak_balance:
                self.peak_balance = bal
            log("LIMIT_BASE", f"📍 تم تثبيت رصيد البداية الفعلي: ${format_money(bal)}")
        else:
            self.limit_start_balance = None
            self.waiting_initial_balance = True

    def get_remaining_profit_needed(self) -> float | None:
        if not self.limits_enabled or self.profit_limit <= 0:
            return None
        if self.limit_start_balance is None or self.account_balance is None:
            return None
        current_net_profit = float(self.account_balance) - self.limit_start_balance
        return max(0.0, self.profit_limit - current_net_profit)

    def get_remaining_loss_allowance(self) -> float | None:
        if not self.limits_enabled or self.loss_limit <= 0:
            return None
        if self.limit_start_balance is None or self.account_balance is None:
            return None
        current_net_loss = self.limit_start_balance - float(self.account_balance)
        return max(0.0, self.loss_limit - current_net_loss)

    def update_balance_and_peak(self, new_bal: float) -> bool:
        self.account_balance = float(new_bal)

        if self.is_running and self.limits_enabled and self.limit_start_balance is None and not self.active_trades:
            self.limit_start_balance = float(new_bal)
            self.waiting_initial_balance = False
            log("LIMIT_BASE", f"📍 تم تثبيت رصيد البداية من السيرفر: ${format_money(new_bal)}")

        if self.peak_balance is None:
            self.peak_balance = float(new_bal)
        elif float(new_bal) >= self.peak_balance:
            self.peak_balance = float(new_bal)
            if self.boost_enabled and self.in_boost_recovery and self.boost_mode == "CAPITAL":
                active_orig_base = self.base_amount
                log("BOOST_DONE", f"🎉 عاد الرصيد الفعلي إلى القمة (${format_money(self.peak_balance)})! العودة للأساسي ${active_orig_base:g}")
                asyncio.create_task(self.send_admin(
                    f"🎉 <b>عاد رصيد الحساب الفعلي إلى القمة (${format_money(self.peak_balance)})!</b>\n"
                    f"💵 عاد المبلغ الأساسي تلقائيًا إلى <b>${active_orig_base:g}</b>."
                ))
                self.reset_boost_state(reset_peak=False)

        if not self.active_trades:
            return self.check_and_enforce_limits(float(new_bal))
        return False

    def check_and_enforce_limits(self, current_bal: float | None = None) -> bool:
        if not self.is_running or not self.limits_enabled:
            return False

        if self.active_trades:
            return False

        if current_bal is None:
            current_bal = self.account_balance
        if current_bal is None:
            return False

        if self.limit_start_balance is None:
            self.limit_start_balance = float(current_bal)
            return False

        start_b = self.limit_start_balance
        net_diff = float(current_bal) - start_b

        if self.profit_limit > 0 and net_diff >= (self.profit_limit - 1e-6):
            self.is_running = False
            self.full_reset_to_scanning("الوصول إلى حد الربح الفعلي")
            self.limit_start_balance = None
            log("LIMIT_PROFIT", f"🎯 تم الوصول إلى حد الربح الفعلي! البداية: ${format_money(start_b)} -> الحالي: ${format_money(current_bal)} (+${format_money(net_diff)})")
            asyncio.create_task(self.send_admin(
                f"🎯 <b>تم الوصول إلى حد الربح — تم إيقاف التداول والتدبيل والصفقات فورًا ✅</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"💰 <b>رصيد بدء التداول:</b> <code>${format_money(start_b)}</code>\n"
                f"💵 <b>الرصيد الفعلي الحالي:</b> <code>${format_money(current_bal)}</code>\n"
                f"📈 <b>صافي الربح المحقق:</b> <code>+${format_money(net_diff)}</code> (الحد: <code>+${format_money(self.profit_limit)}</code>)",
                self.build_main_keyboard()
            ))
            return True

        if self.loss_limit > 0 and (-net_diff) >= (self.loss_limit - 1e-6):
            self.is_running = False
            self.full_reset_to_scanning("الوصول إلى حد الخسارة الفعلي")
            self.limit_start_balance = None
            log("LIMIT_LOSS", f"🛑 تم الوصول إلى حد الخسارة الفعلي! البداية: ${format_money(start_b)} -> الحالي: ${format_money(current_bal)} (-${format_money(abs(net_diff))})")
            asyncio.create_task(self.send_admin(
                f"🛑 <b>تم الوصول إلى حد الخسارة — تم إيقاف التداول والتدبيل والصفقات فورًا ⚠️</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"💰 <b>رصيد بدء التداول:</b> <code>${format_money(start_b)}</code>\n"
                f"💵 <b>الرصيد الفعلي الحالي:</b> <code>${format_money(current_bal)}</code>\n"
                f"📉 <b>صافي الخسارة المسجلة:</b> <code>-${format_money(abs(net_diff))}</code> (الحد: <code>-${format_money(self.loss_limit)}</code>)",
                self.build_main_keyboard()
            ))
            return True

        return False

    # ==========================================
    # فحص «الشطرنج الشديد» والمؤشرات
    # ==========================================
    def check_strict_chess_candles(self, asset: str, minutes_tuple: tuple) -> tuple[bool, str]:
        if not self.strict_chess_enabled:
            return True, "عادي"

        pair_candles = self.candles.get(asset, {})
        sorted_mins = sorted(pair_candles.keys())
        if len(sorted_mins) < 8:
            return False, "شموع تاريخية غير كافية للشطرنج الشديد"

        prev_mins = [m for m in sorted_mins if m < minutes_tuple[0]][-20:]
        if not prev_mins:
            prev_mins = sorted_mins[:-len(minutes_tuple)][-15:]

        prev_bodies = [candle_body_size(pair_candles[m]) for m in prev_mins if candle_body_size(pair_candles[m]) > 0]
        if not prev_bodies:
            return False, "لا توجد شموع مرجعية كافية"

        median_body = statistics.median(prev_bodies)
        min_median_threshold = median_body * self.strict_body_ratio

        for idx, m in enumerate(minutes_tuple, start=1):
            c_obj = pair_candles.get(m)
            if not c_obj:
                return False, f"بيانات الشمعة #{idx} مفقودة"

            o_p = float(c_obj["open"])
            c_p = float(c_obj["close"])
            h_p = float(c_obj.get("high", max(o_p, c_p)))
            l_p = float(c_obj.get("low", min(o_p, c_p)))
            b_size = abs(c_p - o_p)
            total_range = max(h_p - l_p, b_size)

            if b_size <= 0:
                return False, f"شمعة #{idx} مسطحة بدون جسم"

            min_price_body = c_p * 0.000015
            if b_size < min_price_body and b_size < min_median_threshold:
                return False, f"شمعة #{idx} هامشية صغيرة جدًا"

            if total_range > 0 and (b_size / total_range) < 0.14:
                return False, f"شمعة #{idx} دوجي غير واضحة اللون"

        return True, "شموع واضحة ومطابقة ✅"

    def check_indicators(self, asset: str, direction: str, is_pre_close: bool = False) -> tuple[bool, str]:
        if not self.indicators_enabled:
            return True, "الشطرنج فقط"

        pair_candles = self.candles.get(asset, {})
        sorted_minutes = sorted(pair_candles.keys())
        if len(sorted_minutes) < 6:
            return True, "بيانات أولية"

        ordered_candles = [pair_candles[m] for m in sorted_minutes[-60:]]
        closes = [c["close"] for c in ordered_candles]
        last_c = ordered_candles[-1]
        o_price = last_c["open"]
        c_price = last_c["close"]
        h_price = last_c.get("high", max(o_price, c_price))
        l_price = last_c.get("low", min(o_price, c_price))

        if self.ind_wick_enabled and is_pre_close:
            body = abs(c_price - o_price)
            total_range = max(h_price - l_price, body)
            if total_range <= 0:
                return False, "شمعة ساكنة بدون حركة"
            if (body / total_range) < 0.20:
                return False, f"جسم الشمعة صغير جدًا ({int((body / total_range) * 100)}%)"
            if direction == "put":
                upper_wick = h_price - max(o_price, c_price)
                if upper_wick > (2.2 * body):
                    return False, "ذيل علوي طويل معاكس للبيع"
            elif direction == "call":
                lower_wick = min(o_price, c_price) - l_price
                if lower_wick > (2.2 * body):
                    return False, "ذيل سفلي طويل معاكس للشراء"

        if self.ind_bb_enabled:
            bb = calc_bollinger(closes, period=20, mult=2.0)
            if bb is not None:
                lower, mid, upper = bb
                half_band = upper - mid
                if half_band > 0:
                    req_zone = self.ind_bb_zone if is_pre_close else max(0.45, self.ind_bb_zone - 0.25)
                    if direction == "put":
                        pos = (c_price - mid) / half_band
                        if pos < req_zone:
                            return False, f"البولينجر ({int(pos * 100)}% < {int(req_zone * 100)}%)"
                    elif direction == "call":
                        pos = (mid - c_price) / half_band
                        if pos < req_zone:
                            return False, f"البولينجر ({int(pos * 100)}% < {int(req_zone * 100)}%)"

        if self.ind_rsi_enabled:
            rsi = calc_rsi(closes, period=self.ind_rsi_period)
            if rsi is not None:
                if direction == "put":
                    req_ob = self.ind_rsi_overbought if is_pre_close else (self.ind_rsi_overbought - 6.0)
                    if rsi < req_ob:
                        return False, f"RSI ({rsi:.1f} < {req_ob:.0f})"
                elif direction == "call":
                    req_os = self.ind_rsi_oversold if is_pre_close else (self.ind_rsi_oversold + 6.0)
                    if rsi > req_os:
                        return False, f"RSI ({rsi:.1f} > {req_os:.0f})"

        if self.ind_stoch_enabled:
            stoch = calc_stochastic(ordered_candles, k_period=5, smooth=3)
            if stoch is not None:
                if direction == "put":
                    req_s_ob = self.ind_stoch_overbought if is_pre_close else (self.ind_stoch_overbought - 7.0)
                    if stoch < req_s_ob:
                        return False, f"Stoch ({stoch:.1f} < {req_s_ob:.0f})"
                elif direction == "call":
                    req_s_os = self.ind_stoch_oversold if is_pre_close else (self.ind_stoch_oversold + 7.0)
                    if stoch > req_s_os:
                        return False, f"Stoch ({stoch:.1f} > {req_s_os:.0f})"

        if self.ind_atr_enabled and is_pre_close:
            atr = calc_atr(ordered_candles, period=14)
            if atr is not None and atr > 0:
                c_range = max(h_price - l_price, abs(c_price - o_price))
                if c_range < (0.25 * atr):
                    return False, "سيولة ضعيفة جدًا (ATR)"
                if c_range > (4.0 * atr):
                    return False, "انفجار سعري مفاجئ (ATR)"

        return True, "مستوفي ✅"

    def get_active_indicators_summary(self) -> str:
        if not self.indicators_enabled:
            return "🔴 متوقف (الاعتماد على الشطرنج فقط)"
        active_list = []
        if self.ind_bb_enabled:
            active_list.append(f"BB({int(self.ind_bb_zone * 100)}%)")
        if self.ind_rsi_enabled:
            active_list.append(f"RSI({int(self.ind_rsi_oversold)}/{int(self.ind_rsi_overbought)})")
        if self.ind_wick_enabled:
            active_list.append("فلتر الذيل")
        if self.ind_stoch_enabled:
            active_list.append("Stoch")
        if self.ind_atr_enabled:
            active_list.append("ATR")
        joined = " + ".join(active_list) if active_list else "لا يوجد مؤشر محدد"
        return f"🟢 مفعّل ({joined})"

    # ==========================================
    # إدارة الحسابات المتعددة والتخزين
    # ==========================================
    def _normalize_account_record(self, acc: dict) -> dict:
        base_frame = acc.get("demo_auth_frame") or acc.get("live_auth_frame") or acc.get("auth_frame") or DEFAULT_AUTH_FRAME
        parsed = parse_auth_frame(base_frame) or {}
        uid = str(acc.get("uid") or parsed.get("uid") or "000000")
        demo_f = acc.get("demo_auth_frame") or build_auth_frame_with_mode(base_frame, True)
        live_f = acc.get("live_auth_frame") or ""
        has_dedicated_live = bool(acc.get("has_dedicated_live", False))
        if live_f and demo_f:
            d_p = parse_auth_frame(demo_f) or {}
            l_p = parse_auth_frame(live_f) or {}
            if l_p.get("session") and l_p.get("session") != d_p.get("session"):
                has_dedicated_live = True
        if not live_f:
            live_f = build_auth_frame_with_mode(demo_f, False)

        return {
            "name": acc.get("name", f"حساب {uid}"),
            "uid": uid,
            "demo_auth_frame": demo_f,
            "live_auth_frame": live_f,
            "has_dedicated_live": has_dedicated_live,
            "auth_frame": demo_f
        }

    def _apply_env_default_frames(self):
        if not self.accounts:
            return
        env_demo = parse_auth_frame(DEFAULT_AUTH_FRAME)
        env_live = parse_auth_frame(DEFAULT_LIVE_AUTH_FRAME) if DEFAULT_LIVE_AUTH_FRAME.strip() else None

        target_uid = str((env_live or env_demo or {}).get("uid") or self.accounts[0]["uid"])
        target_idx = 0
        for idx, acc in enumerate(self.accounts):
            if str(acc.get("uid")) == target_uid:
                target_idx = idx
                break

        if env_demo and env_demo.get("session"):
            self.accounts[target_idx]["demo_auth_frame"] = build_auth_frame_with_mode(DEFAULT_AUTH_FRAME, True)
            self.accounts[target_idx]["uid"] = str(env_demo.get("uid", self.accounts[target_idx]["uid"]))

        if env_live and env_live.get("session"):
            self.accounts[target_idx]["live_auth_frame"] = build_auth_frame_with_mode(DEFAULT_LIVE_AUTH_FRAME, False)
            self.accounts[target_idx]["has_dedicated_live"] = True
            if not env_demo:
                self.accounts[target_idx]["uid"] = str(env_live.get("uid", self.accounts[target_idx]["uid"]))

    def _load_accounts_storage(self):
        loaded = False
        if os.path.exists(ACCOUNTS_FILE):
            try:
                with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict) and data.get("accounts"):
                    self.accounts = [self._normalize_account_record(a) for a in data["accounts"]]
                    self.active_account_idx = min(int(data.get("active_idx", 0)), len(self.accounts) - 1)
                    self.is_demo_mode = bool(data.get("is_demo_mode", True))
                    loaded = True
            except Exception as e:
                log("ACC_WARN", f"تعذر قراءة ملف الحسابات: {e}")

        if not loaded or not self.accounts:
            parsed = parse_auth_frame(DEFAULT_AUTH_FRAME) or {}
            uid = str(parsed.get("uid", "142271281"))
            self.is_demo_mode = True
            self.accounts = [self._normalize_account_record({
                "name": "الحساب الافتراضي",
                "uid": uid,
                "demo_auth_frame": build_auth_frame_with_mode(DEFAULT_AUTH_FRAME, True),
                "live_auth_frame": build_auth_frame_with_mode(DEFAULT_LIVE_AUTH_FRAME, False) if DEFAULT_LIVE_AUTH_FRAME.strip() else "",
                "has_dedicated_live": bool(DEFAULT_LIVE_AUTH_FRAME.strip())
            })]
            self.active_account_idx = 0

        self._apply_env_default_frames()
        self._save_accounts_storage()
        self._sync_active_auth_frame()

    def _save_accounts_storage(self):
        try:
            with open(ACCOUNTS_FILE, "w", encoding="utf-8") as f:
                json.dump({
                    "active_idx": self.active_account_idx,
                    "is_demo_mode": self.is_demo_mode,
                    "accounts": self.accounts
                }, f, ensure_ascii=False, indent=2)
        except Exception as e:
            log("ACC_WARN", f"تعذر حفظ ملف الحسابات: {e}")

    def _sync_active_auth_frame(self):
        if not self.accounts:
            return
        self.active_account_idx = max(0, min(self.active_account_idx, len(self.accounts) - 1))
        acc = self.accounts[self.active_account_idx]
        if self.is_demo_mode:
            self.auth_frame = acc.get("demo_auth_frame") or build_auth_frame_with_mode(acc["auth_frame"], True)
        else:
            self.auth_frame = acc.get("live_auth_frame") or build_auth_frame_with_mode(acc["auth_frame"], False)

    def get_active_account(self) -> dict:
        if not self.accounts:
            return {"name": "غير محدد", "uid": "000000", "auth_frame": self.auth_frame, "has_dedicated_live": False}
        return self.accounts[self.active_account_idx]

    def register_captured_account(self, name: str, uid: str, demo_session: str, live_session: str) -> dict:
        clean_uid = str(uid).strip() or "Unknown"
        clean_name = (name or "").strip()[:30] or f"حساب {clean_uid}"

        s_demo = (demo_session or live_session or "").strip()
        s_live = (live_session or "").strip()
        has_live = bool(s_live)

        demo_frame = make_auth_frame(s_demo, clean_uid, is_demo=True)
        live_frame = make_auth_frame(s_live or s_demo, clean_uid, is_demo=False)

        existing_idx = None
        for idx, acc in enumerate(self.accounts):
            if str(acc.get("uid")) == clean_uid:
                existing_idx = idx
                break

        if existing_idx is not None and not has_live and self.accounts[existing_idx].get("has_dedicated_live"):
            live_frame = self.accounts[existing_idx]["live_auth_frame"]
            has_live = True

        record = {
            "name": clean_name,
            "uid": clean_uid,
            "demo_auth_frame": demo_frame,
            "live_auth_frame": live_frame,
            "has_dedicated_live": has_live,
            "auth_frame": demo_frame
        }

        if existing_idx is not None:
            self.accounts[existing_idx] = record
            self.active_account_idx = existing_idx
        else:
            self.accounts.append(record)
            self.active_account_idx = len(self.accounts) - 1

        self.account_balance = None
        self.limit_start_balance = None
        self.reset_boost_state(reset_peak=True)
        self._sync_active_auth_frame()
        self._save_accounts_storage()
        return record

    def update_active_account_single_mode(self, raw_frame: str, target_is_demo: bool) -> tuple[bool, str]:
        parsed = parse_auth_frame(raw_frame)
        if parsed is None or not parsed.get("session"):
            return False, "صيغة الجلسة غير صحيحة."

        acc = self.accounts[self.active_account_idx]
        uid = str(parsed.get("uid", acc["uid"]))
        acc["uid"] = uid

        if target_is_demo:
            acc["demo_auth_frame"] = build_auth_frame_with_mode(raw_frame, True)
            acc["auth_frame"] = acc["demo_auth_frame"]
        else:
            acc["live_auth_frame"] = build_auth_frame_with_mode(raw_frame, False)
            acc["has_dedicated_live"] = True

        self.account_balance = None
        self.limit_start_balance = None
        self.reset_boost_state(reset_peak=True)
        self._sync_active_auth_frame()
        self._save_accounts_storage()
        return True, uid

    def reset_boost_state(self, reset_peak: bool = False):
        self.in_boost_recovery = False
        self.boost_wins_done = 0
        self.current_cycle_spent = 0.0
        self.effective_base_amount = self.base_amount
        if reset_peak:
            self.peak_balance = float(self.account_balance) if self.account_balance is not None else None

    def reset_daily_stats(self, target_scope: str | None = None):
        sc = (target_scope or self.selected_service_view or self.bot_engine_mode).upper()
        today_s = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        if sc == "ALL":
            self.stats_date = today_s
            self.daily_records.clear()
            self.total_turnover = 0.0
            for src in ("future", "jocker", "jocker1m", "thugurat"):
                setattr(self, f"{src}_stats_date", today_s)
                getattr(self, f"{src}_daily_records").clear()
                setattr(self, f"{src}_total_turnover", 0.0)
        elif sc == "FUTURE":
            self.future_stats_date = today_s
            self.future_daily_records.clear()
            self.future_total_turnover = 0.0
        elif sc == "JOCKER15M":
            self.jocker_stats_date = today_s
            self.jocker_daily_records.clear()
            self.jocker_total_turnover = 0.0
        elif sc == "JOCKER1M":
            self.jocker1m_stats_date = today_s
            self.jocker1m_daily_records.clear()
            self.jocker1m_total_turnover = 0.0
        elif sc == "THUGURAT":
            self.thugurat_stats_date = today_s
            self.thugurat_daily_records.clear()
            self.thugurat_total_turnover = 0.0
        else:
            self.stats_date = today_s
            self.daily_records.clear()
            self.total_turnover = 0.0
        self._save_bot_state()
        log("STATS_RESET", f"تم تصفير إحصائيات [{sc}] 🗑️")

    def record_trade_outcome(self, pair_name: str, is_win: bool, attempt_num: int, trade_source: str = "CHESS"):
        today_str = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        src_map = {
            "FUTURE": "future",
            "JOCKER15M": "jocker",
            "JOCKER1M": "jocker1m",
            "THUGURAT": "thugurat",
        }
        if trade_source in src_map:
            key = src_map[trade_source]
            if today_str != getattr(self, f"{key}_stats_date"):
                setattr(self, f"{key}_stats_date", today_str)
                getattr(self, f"{key}_daily_records").clear()
                setattr(self, f"{key}_total_turnover", 0.0)
            getattr(self, f"{key}_daily_records").append({
                "pair": pair_name,
                "result": "WIN" if is_win else "LOSS",
                "step": attempt_num,
            })
        else:
            if today_str != self.stats_date:
                self.stats_date = today_str
                self.daily_records.clear()
                self.total_turnover = 0.0
            self.daily_records.append({
                "pair": pair_name,
                "result": "WIN" if is_win else "LOSS",
                "step": attempt_num,
            })
        self._save_bot_state()

    def format_daily_stats_report(self, force_source: str | None = None) -> str:
        src = force_source or self.selected_service_view or self.bot_engine_mode
        if src == "ALL":
            records = (
                self.daily_records
                + self.future_daily_records
                + self.jocker_daily_records
                + self.jocker1m_daily_records
                + self.thugurat_daily_records
            )
            turnover_val = (
                self.total_turnover
                + self.future_total_turnover
                + self.jocker_total_turnover
                + self.jocker1m_total_turnover
                + self.thugurat_total_turnover
            )
            title_badge = "🌐 الإحصائيات الشاملة (جميع الخدمات)"
        elif src == "FUTURE":
            records = self.future_daily_records
            turnover_val = self.future_total_turnover
            title_badge = "🗓️ إحصائيات الإشارات المستقبلية (Future)"
        elif src == "JOCKER15M":
            records = self.jocker_daily_records
            turnover_val = self.jocker_total_turnover
            title_badge = "🃏 إحصائيات Jocker15M"
        elif src == "JOCKER1M":
            records = self.jocker1m_daily_records
            turnover_val = self.jocker1m_total_turnover
            title_badge = "🃏 إحصائيات جوكر 1 دقيقة (Jocker1M)"
        elif src == "THUGURAT":
            records = self.thugurat_daily_records
            turnover_val = self.thugurat_total_turnover
            title_badge = "🕳️ إحصائيات الثغرات (Thugurat)"
        else:
            records = self.daily_records
            turnover_val = self.total_turnover
            title_badge = "♟ إحصائيات الشطرنج (Chess)"

        now_dt = datetime.now(tz=TZ_UTC3)
        days_ar = {
            "Monday": "الإثنين", "Tuesday": "الثلاثاء", "Wednesday": "الأربعاء",
            "Thursday": "الخميس", "Friday": "الجمعة", "Saturday": "السبت", "Sunday": "الأحد"
        }
        day_name = days_ar.get(now_dt.strftime("%A"), now_dt.strftime("%A"))
        date_header = f"{now_dt.strftime('%d %b %Y')} • {day_name}"

        total_signals = len(records)
        wins = [r for r in records if r["result"] == "WIN"]
        losses = [r for r in records if r["result"] == "LOSS"]

        win_count = len(wins)
        loss_count = len(losses)
        win_rate = (win_count / total_signals * 100.0) if total_signals > 0 else 0.0

        sure_shot = sum(1 for r in wins if r["step"] == 1)
        mtg1 = sum(1 for r in wins if r["step"] == 2)
        mtg2 = sum(1 for r in wins if r["step"] == 3)
        mtg3_plus = sum(1 for r in wins if r["step"] >= 4)

        def pct(val: int) -> int:
            return round((val / total_signals) * 100) if total_signals > 0 else 0

        best_streak = 0
        curr_streak = 0
        for r in records:
            if r["result"] == "WIN":
                curr_streak += 1
                if curr_streak > best_streak:
                    best_streak = curr_streak
            else:
                curr_streak = 0

        timeline_icons = []
        step_badges = {1: "✅", 2: "1️⃣", 3: "2️⃣", 4: "3️⃣", 5: "4️⃣", 6: "5️⃣"}
        for r in records:
            if r["result"] == "WIN":
                timeline_icons.append(step_badges.get(r["step"], "✅"))
            else:
                timeline_icons.append("❌")

        if timeline_icons:
            rows = [
                " ".join(timeline_icons[i:i + 10])
                for i in range(0, len(timeline_icons), 10)
            ]
            timeline_block = "\n".join(f"┃ {row}" for row in rows)
        else:
            timeline_block = "┃ <i>لا توجد صفقات مسجلة اليوم بعد</i>"

        pair_stats = {}
        for r in records:
            p = r["pair"]
            if p not in pair_stats:
                pair_stats[p] = {"wins": 0, "total": 0}
            pair_stats[p]["total"] += 1
            if r["result"] == "WIN":
                pair_stats[p]["wins"] += 1

        sorted_pairs = sorted(
            pair_stats.items(),
            key=lambda x: (x[1]["wins"], x[1]["wins"] / x[1]["total"]),
            reverse=True
        )[:3]

        if sorted_pairs:
            top_pairs_str = "  |  ".join(
                f"<code>{p}</code> ({d['wins']}/{d['total']})" for p, d in sorted_pairs
            )
        else:
            top_pairs_str = "لا يوجد بعد"

        mtg3_line = (
            f"┃ 🔵 <b>MTG 3+</b>    {make_progress_bar(mtg3_plus, total_signals)}  <b>{mtg3_plus}</b> ({pct(mtg3_plus)}%)\n"
            if mtg3_plus > 0 else ""
        )

        turnover_str = format_money(turnover_val)
        if src == "ALL":
            ne_count = sum(int(v) for v in self.service_not_executed.values())
        else:
            ne_count = int(self.service_not_executed.get(src, 0))
        ne_line = f"┃ ⚠️ <b>لم تُنفَّذ (سوق مغلق/خطأ):</b> <b>{ne_count}</b>\n" if ne_count else ""

        return (
            f"╭━━━[ 🛡 <b>عبود تريدينج</b> ]━━━╮\n"
            f"┃ 📊 <b>{title_badge}</b>\n"
            f"┃ 📅 <code>{date_header}</code>\n"
            f"┃ ⏱ POCKET OPTION • M1\n"
            f"┣━━━━━━━━━━━━━━━━━━━━━━━┫\n"
            f"┃ 🎯 <b>WIN RATE:</b> <b>{win_rate:.1f}%</b>  |  📡 <b>TRADES:</b> <b>{total_signals}</b>\n"
            f"┃ 🟢 <b>{win_count} WINS</b>      🔴 <b>{loss_count} LOSSES</b>\n"
            f"┃ 💵 <b>عائد التداول:</b> <b>${turnover_str}</b>\n"
            f"{ne_line}"
            f"┣━━━━━━━━━━━━━━━━━━━━━━━┫\n"
            f"┃ 📋 <b>BREAKDOWN</b>   |   🔥 <b>BEST STREAK: {best_streak} WINS</b>\n"
            f"┃ 🟢 <b>SURE SHOT</b>  {make_progress_bar(sure_shot, total_signals)}  <b>{sure_shot}</b> ({pct(sure_shot)}%)\n"
            f"┃ 🟡 <b>MTG 1</b>         {make_progress_bar(mtg1, total_signals)}  <b>{mtg1}</b> ({pct(mtg1)}%)\n"
            f"┃ 🟠 <b>MTG 2</b>         {make_progress_bar(mtg2, total_signals)}  <b>{mtg2}</b> ({pct(mtg2)}%)\n"
            f"{mtg3_line}"
            f"┃ 🔴 <b>LOSS</b>           {make_progress_bar(loss_count, total_signals)}  <b>{loss_count}</b> ({pct(loss_count)}%)\n"
            f"┣━━━━━━━━━━━━━━━━━━━━━━━┫\n"
            f"┃ 🕒 <b>TRADE TIMELINE</b> (✅ أساسي | 1️⃣2️⃣ تدبيل | ❌ خسارة)\n"
            f"{timeline_block}\n"
            f"┣━━━━━━━━━━━━━━━━━━━━━━━┫\n"
            f"┃ 🏆 <b>TOP PAIRS:</b>\n"
            f"┃ {top_pairs_str}\n"
            f"╰━━━━━━━━━━━━━━━━━━━━━━━╯"
        )

    def get_scope_label(self) -> str:
        labels = {
            "CURRENCIES": "💱 العملات فقط",
            "CRYPTO": "🪙 الكريبتو فقط",
            "STOCKS": "📈 الأسهم فقط",
            "CURR_CRYPTO": "💱+🪙 العملات والكريبتو",
            "ALL": "🌐 الكل (عملات + كريبتو + أسهم)",
        }
        return labels.get(self.scan_scope, self.scan_scope)

    def get_active_scan_pairs(self) -> list[str]:
        if self.scan_scope == "CURRENCIES":
            pairs = self.assets_by_cat["CURRENCIES"]
        elif self.scan_scope == "CRYPTO":
            pairs = self.assets_by_cat["CRYPTO"]
        elif self.scan_scope == "STOCKS":
            pairs = self.assets_by_cat["STOCKS"]
        elif self.scan_scope == "CURR_CRYPTO":
            pairs = self.assets_by_cat["CURRENCIES"] + self.assets_by_cat["CRYPTO"]
        else:
            pairs = (
                self.assets_by_cat["CURRENCIES"]
                + self.assets_by_cat["CRYPTO"]
                + self.assets_by_cat["STOCKS"]
            )
        return list(dict.fromkeys(pairs))

    def format_signal_symbol(self, symbol: str) -> str:
        if symbol in self.asset_display_names and self.asset_display_names[symbol]:
            return self.asset_display_names[symbol].replace("/", "").replace(" OTC", "-OTC").strip()
        return symbol.replace("_otc", "-OTC").replace("#", "")

    def get_current_entry_base(self, source: str | None = None) -> float:
        src = source or self.bot_engine_mode
        if src == "FUTURE":
            orig = self.future_base_amount
        elif src == "JOCKER15M":
            orig = self.jocker_base_amount
        elif src == "JOCKER1M":
            orig = self.jocker1m_base_amount
        elif src == "THUGURAT":
            orig = self.thugurat_base_amount
        else:
            orig = self.base_amount
        if self.boost_enabled and self.in_boost_recovery:
            return orig + self.boost_increment
        return orig

    def get_trade_ladder(self, custom_base: float | None = None, source: str | None = None) -> list[float]:
        src = source or self.bot_engine_mode
        active_base = custom_base if custom_base is not None else self.get_current_entry_base(source=src)
        if src in ("FUTURE", "JOCKER15M", "JOCKER1M", "THUGURAT"):
            if src == "FUTURE":
                steps_cfg, mult_cfg = self.future_mtg_steps, self.future_mtg_multiplier
            elif src == "JOCKER15M":
                steps_cfg, mult_cfg = self.jocker_mtg_steps, self.jocker_mtg_multiplier
            elif src == "JOCKER1M":
                steps_cfg, mult_cfg = self.jocker1m_mtg_steps, self.jocker1m_mtg_multiplier
            else:
                steps_cfg, mult_cfg = self.thugurat_mtg_steps, self.thugurat_mtg_multiplier
            total_attempts = 1 + max(0, steps_cfg)
            mult = max(0.1, mult_cfg)
            ladder = []
            for i in range(total_attempts):
                val = active_base * (mult ** i)
                ladder.append(int(val) if float(val).is_integer() else round(val, 2))
            return ladder

        steps = self.global_steps if self.martingale_enabled else 1
        ladder = []
        for i in range(steps):
            val = active_base * (2 ** i)
            ladder.append(int(val) if float(val).is_integer() else round(val, 2))
        return ladder

    def resolve_signal_asset(self, base_code: str, is_otc: bool) -> str:
        """
        يطابق رمز الزوج القادم من القناة (حقيقي مثل CHFJPY أو OTC مثل EURUSD-OTC)
        مع الرمز المفتوح حاليًا على Pocket Option.
        """
        exact = f"{base_code}_otc" if is_otc else base_code
        # لا نبدّل بين OTC والسوق الحقيقي: الزوج يُستخدم كما وصل من القناة
        return exact

    def get_ws_url(self) -> str:
        if self.is_demo_mode:
            return "wss://demo-api-eu.po.market/socket.io/?EIO=4&transport=websocket"
        return "wss://api-eu.po.market/socket.io/?EIO=4&transport=websocket"

    def get_server_now(self) -> float:
        return time.time() + self.server_hour_shift

    def _update_clock_skew(self, msg_date):
        """يقيس فرق ساعة الجهاز عن خادم تليجرام (timestamp الرسالة موثوق) ويصحّح الإشارات به."""
        try:
            if msg_date is None:
                return
            d = float(msg_date.timestamp()) - time.time()
            if abs(d) > 900.0:
                return
            self.tg_clock_skew = d if self.tg_clock_skew == 0.0 else (0.9 * self.tg_clock_skew + 0.1 * d)
            if abs(self.tg_clock_skew) > 10.0 and (time.time() - self._skew_diag_at) > 600.0:
                self._skew_diag_at = time.time()
                self.diag("CLOCK", f"فرق ساعة الجهاز عن تليجرام {self.tg_clock_skew:+.1f}ث — يُصحَّح تلقائيًا")
        except Exception:
            pass

    def _svc_stat(self, code: str, field: str, note: str = "", value: int = 1):
        """يزيد عدّاد خدمة ويحفظ آخر أسباب الرفض (3 كحد أقصى) للشفافية في تحديث الحالة."""
        try:
            today = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
            if today != self._stats_today:
                self._stats_today = today
                for _c, _d in self.svc_stats.items():
                    _d["received"] = 0
                    _d["executed"] = 0
                    _d["failed"] = 0
                    _d["rejects"].clear()
            st = self.svc_stats.get(code)
            if st is None:
                return
            if field in ("received", "executed", "failed"):
                st[field] = int(st.get(field, 0)) + value
            if note:
                st["rejects"].append(f"{datetime.now(tz=TZ_UTC3).strftime('%H:%M')} {note}")
        except Exception:
            pass

    def _svc_stat_line(self, code: str) -> str:
        st = self.svc_stats.get(code) or {}
        last_ts = float(st.get("last_msg_ts") or 0)
        last_txt = "—" if not last_ts else datetime.fromtimestamp(last_ts, tz=TZ_UTC3).strftime("%H:%M:%S")
        line = (
            f"{SERVICE_TITLES.get(code, code)}: آخر رسالة <code>{last_txt}</code> | "
            f"مستلمة <code>{st.get('received', 0)}</code> | "
            f"منفذة <code>{st.get('executed', 0)}</code> | "
            f"غير منفذة <code>{st.get('failed', 0)}</code>"
        )
        rej = list(st.get("rejects") or [])
        if rej:
            line += "\n   ↳ آخر رفض: " + " • ".join(html.escape(x) for x in rej[-3:])
        return line

    async def _notify_service_off(self, code: str, text: str):
        """تنبيه (مرة كل 10 دقائق) عند وصول إشارة لخدمة متوقفة — بدل الرفض الصامت."""
        now_ep = time.time()
        if (now_ep - float(self._last_off_notice.get(code, 0) or 0)) < 600.0:
            return
        self._last_off_notice[code] = now_ep
        await self.send_admin(
            f"⚠️ <b>وصلت رسالة من قناة {SERVICE_TITLES.get(code, code)} لكن الخدمة متوقفة (🔴)</b>\n"
            f"<i>فعّلها من لوحة الخدمة كي تُنشر الإشارة وتُنفَّذ.</i>\n"
            f"<code>{html.escape((text or '')[:80])}</code>"
        )

    def diag(self, tag: str, text: str):
        """سطر تشخيصي قصير يظهر في «تحديث الحالة» ويُكتب في اللوج أيضًا."""
        try:
            stamp = datetime.now(tz=TZ_UTC3).strftime("%H:%M:%S")
            self.channel_diag.append(f"{stamp} [{tag}] {text}")
        except Exception:
            pass
        log(tag, text)

    def refresh_mode_state(self):
        if self.active_trades:
            self.mode = "IN_TRADE"
        elif self.locked_candidates or self.future_pending_queue or self.jocker_pending_queue or self.jocker1m_pending_queue or self.thugurat_pending_queue:
            self.mode = "LOCKED"
        else:
            self.mode = "SCANNING"

    def enqueue_new_signal(self, text: str) -> int:
        self.signal_seq += 1
        uid = self.signal_seq
        self.channel_queue.put_nowait(("NEW", uid, text))
        return uid

    def enqueue_signal_reply(self, signal_uid: int | None, text: str):
        self.channel_queue.put_nowait(("REPLY", signal_uid, text))

    async def ensure_subscribed(self, pair: str):
        if self.ws and self.authenticated and pair not in self.subscribed_pairs:
            try:
                await self.ws.send(f'42["subfor","{pair}"]')
                self.subscribed_pairs.add(pair)
            except Exception:
                pass

    def switch_pair_keep_global(self, reason: str):
        log("MODE", f"تغيير الزوج مع استمرار التدبيل العام ({self.global_step_index + 1}/{self.global_steps}) — {reason}")
        self.mode = "SCANNING"
        self.locked_candidates.clear()
        self.active_trades.clear()

    def full_reset_to_scanning(self, reason: str):
        log("MODE", f"إعادة ضبط كاملة والعودة للمسح ({reason})")
        self.mode = "SCANNING"
        self.locked_candidates.clear()
        if "إيقاف" in reason or "حد" in reason:
            self.future_pending_queue.clear()
            self.jocker_pending_queue.clear()
            self.jocker1m_pending_queue.clear()
            self.thugurat_pending_queue.clear()
            for _t in list(self.j1m_tasks.values()):
                try:
                    _t.cancel()
                except Exception:
                    pass
            self.j1m_tasks.clear()
            self.j1m_inflight = 0
        self.active_trades.clear()
        self.global_step_index = 0
        self.pending_martingale_steps.clear()
        self.waiting_initial_balance = False

    # ==========================================
    # واجهة التحكم (زر جانبي للتبديل بين الشطرنج وقناة الإشارات)
    # ==========================================
    def build_main_keyboard(self) -> dict:
        toggle_btn = (
            {"text": "⏹ إيقاف البوت الكلي", "callback_data": "cmd_stop"}
            if self.is_running
            else {"text": "▶️ تشغيل البوت الكلي", "callback_data": "cmd_start"}
        )

        def svc_btn(code: str) -> dict:
            on = self.svc_enabled.get(code, False)
            return {"text": f"{'🟢' if on else '🔴'} {SERVICE_TITLES[code]}", "callback_data": f"svc_panel_{code}"}

        acc = self.get_active_account()
        acc_btn_text = f"👤 {html.escape(acc['name'])}"
        mode_btn = (
            {"text": "🧪 الحساب: تجريبي", "callback_data": "toggle_account_mode"}
            if self.is_demo_mode
            else {"text": "💵 الحساب: حقيقي 🔥", "callback_data": "toggle_account_mode"}
        )
        limits_btn = (
            {"text": "🎯 الحدود: 🟢", "callback_data": "toggle_limits_master"}
            if self.limits_enabled
            else {"text": "🎯 الحدود: 🔴", "callback_data": "toggle_limits_master"}
        )
        boost_btn = (
            {"text": "🛡️ التعزيز: 🟢", "callback_data": "toggle_boost"}
            if self.boost_enabled
            else {"text": "🛡️ التعزيز: 🔴", "callback_data": "toggle_boost"}
        )

        return {
            "inline_keyboard": [
                [toggle_btn, {"text": "📡 تحديث الحالة", "callback_data": "cmd_status"}],
                [svc_btn("CHESS"), svc_btn("FUTURE")],
                [svc_btn("JOCKER15M"), svc_btn("JOCKER1M")],
                [svc_btn("THUGURAT"), {"text": acc_btn_text, "callback_data": "menu_accounts"}],
                [mode_btn, limits_btn],
                [boost_btn, {"text": "📊 كل الإحصائيات", "callback_data": "stats_view_ALL"}],
                [
                    {"text": "🗑️ تصفير إحصائيات الكل", "callback_data": "stats_reset_ALL"},
                    {"text": "📢 نشر التقرير بالقناة", "callback_data": "stats_publish"}
                ],
            ]
        }

    def build_service_panel_keyboard(self, code: str) -> dict:
        code = code.upper()
        if code not in self.svc_enabled:
            code = "CHESS"
        on = self.svc_enabled.get(code, False)
        pf_on = self.svc_payout_filter_enabled.get(code, False)
        pf_val = self.svc_min_payout.get(code, 90)

        rows = [
            [
                {"text": f"{'⏹ إيقاف' if on else '▶️ تشغيل'} {SERVICE_TITLES[code]}", "callback_data": f"toggle_svc_run_{code}"},
                {"text": "📡 تحديث", "callback_data": f"svc_panel_{code}"}
            ],
            [
                {"text": f"📈 شرط النسبة ({pf_val}%): {'🟢' if pf_on else '🔴'}", "callback_data": f"toggle_svc_payout_{code}"},
                {"text": "🎚 ضبط النسبة", "callback_data": f"set_svc_payout_{code}"}
            ],
        ]

        if code == "CHESS":
            strict_btn = (
                {"text": "⚔️ الشطرنج الشديد: 🟢", "callback_data": "toggle_strict_chess"}
                if self.strict_chess_enabled
                else {"text": "⚔️ الشطرنج الشديد: 🔴", "callback_data": "toggle_strict_chess"}
            )
            sixth_btn = (
                {"text": "🕯️ الشمعة السادسة: 🟢", "callback_data": "toggle_sixth_candle"}
                if self.sixth_candle_enabled
                else {"text": "🕯️ الشمعة السادسة: 🔴", "callback_data": "toggle_sixth_candle"}
            )
            ind_master_btn = (
                {"text": "📊 المؤشرات: 🟢", "callback_data": "toggle_indicators_master"}
                if self.indicators_enabled
                else {"text": "📊 المؤشرات: 🔴", "callback_data": "toggle_indicators_master"}
            )
            fast_btn = (
                {"text": "⚡ السريع: 🟢", "callback_data": "toggle_fast_mode"}
                if self.fast_mode
                else {"text": "⚡ السريع: 🔴", "callback_data": "toggle_fast_mode"}
            )
            cont_btn = (
                {"text": "🔄 المواصلة: 🟢", "callback_data": "toggle_cont"}
                if self.continuation_enabled
                else {"text": "🔄 المواصلة: 🔴", "callback_data": "toggle_cont"}
            )
            mtg_toggle_btn = (
                {"text": "🔁 التدبيل: 🟢", "callback_data": "toggle_martingale"}
                if self.martingale_enabled
                else {"text": "🔁 التدبيل: 🔴", "callback_data": "toggle_martingale"}
            )
            rows += [
                [strict_btn, sixth_btn],
                [{"text": f"🔭 المسح: {self.get_scope_label()}", "callback_data": "menu_scope"}],
                [ind_master_btn, {"text": "⚙️ ضبط المؤشرات", "callback_data": "menu_indicators"}],
                [
                    {"text": f"👯 المزدوج ({self.max_locked_pairs})", "callback_data": "set_dual_pairs"},
                    {"text": f"🎯 الصفقات ({self.max_concurrent_trades}/{self.max_locked_pairs})", "callback_data": "set_concurrent_trades"}
                ],
                [fast_btn, cont_btn],
                [{"text": f"💵 الأساسي (${self.base_amount:g})", "callback_data": "set_amount"}, mtg_toggle_btn],
                [
                    {"text": f"🌐 العام ({self.global_steps})", "callback_data": "set_global_steps"},
                    {"text": f"🏛 الزوج ({self.pair_steps})", "callback_data": "set_pair_steps"}
                ],
                [
                    {"text": f"⏱ التقديم ({self.entry_lead_seconds}ث)", "callback_data": "set_lead"},
                    {"text": "📤 إرسال المجدولة للقناة", "callback_data": "chess_flush_scheduled_channel"}
                ],
            ]
        elif code == "FUTURE":
            fmult_lbl = f"×{self.future_mtg_multiplier:g}" + (" (ثابت)" if self.future_mtg_multiplier == 1 else "")
            rows += [
                [
                    {"text": "📥 تزويد/لصق المستقبلية", "callback_data": "future_add_batch"},
                    {"text": f"📋 المجدولة ({len(self.future_pending_queue)})", "callback_data": "future_view_queue"}
                ],
                [
                    {"text": f"💵 الأساسي (${self.future_base_amount:g})", "callback_data": "set_future_amount"},
                    {"text": f"🔁 التدبيلات ({self.future_mtg_steps})", "callback_data": "set_future_steps"}
                ],
                [
                    {"text": f"✖️ حجم التدبيل ({fmult_lbl})", "callback_data": "set_future_mult"},
                    {"text": f"⏱ التأخير (+{self.future_entry_delay:g}ث)", "callback_data": "set_future_delay"}
                ],
                [
                    {"text": f"🎯 حد الرابحة: {'🟢' if self.future_win_limit_enabled else '🔴'} (متبقي {self.future_win_remaining})", "callback_data": "toggle_future_win_limit"},
                    {"text": f"🔢 هدف الرابحة ({self.future_win_target_total})", "callback_data": "set_future_win_target"}
                ],
                [
                    {"text": f"📢 قناة المستقبلية", "callback_data": "set_future_channel"},
                    {"text": "📊 تحليل فترة من القناة", "callback_data": "future_analyze_period"}
                ],
                [
                    {"text": "📅 إرسال الجدول المرتب", "callback_data": "future_send_sorted_schedule"},
                    {"text": "🗑️ مسح الجدول", "callback_data": "future_clear_queue"}
                ],
            ]
        elif code == "JOCKER15M":
            jmult_lbl = f"×{self.jocker_mtg_multiplier:g}" + (" (ثابت)" if self.jocker_mtg_multiplier == 1 else "")
            rows += [
                [
                    {"text": f"💵 الأساسي (${self.jocker_base_amount:g})", "callback_data": "set_jocker_amount"},
                    {"text": f"🔁 التدبيلات ({self.jocker_mtg_steps})", "callback_data": "set_jocker_steps"}
                ],
                [
                    {"text": f"✖️ حجم التدبيل ({jmult_lbl})", "callback_data": "set_jocker_mult"},
                    {"text": f"⏱ التأخير (+{self.jocker_entry_delay:g}ث)", "callback_data": "set_jocker_delay"}
                ],
                [
                    {"text": "📢 ضبط قناة جوكر 15", "callback_data": "set_jocker_chat"},
                    {"text": f"📋 المجدولة ({len(self.jocker_pending_queue)})", "callback_data": "jocker_view_queue"}
                ],
                [
                    {"text": f"🎯 حد الرابحة: {'🟢' if self.jocker_win_limit_enabled else '🔴'} (متبقي {self.jocker_win_remaining})", "callback_data": "toggle_jocker_win_limit"},
                    {"text": f"🔢 هدف الرابحة ({self.jocker_win_target_total})", "callback_data": "set_jocker_win_target"}
                ],
                [
                    {"text": "📊 تحليل فترة جوكر 15", "callback_data": "jocker_analyze_period"}
                ],
            ]
        elif code == "JOCKER1M":
            jmult_lbl = f"×{self.jocker1m_mtg_multiplier:g}" + (" (ثابت)" if self.jocker1m_mtg_multiplier == 1 else "")
            rows += [
                [
                    {"text": f"💵 الأساسي (${self.jocker1m_base_amount:g})", "callback_data": "set_jocker1m_amount"},
                    {"text": f"🔁 التدبيلات ({self.jocker1m_mtg_steps})", "callback_data": "set_jocker1m_steps"}
                ],
                [
                    {"text": f"✖️ حجم التدبيل ({jmult_lbl})", "callback_data": "set_jocker1m_mult"},
                    {"text": f"⏱ التأخير (+{self.jocker1m_entry_delay:g}ث)", "callback_data": "set_jocker1m_delay"}
                ],
                [
                    {"text": "📢 ضبط قناة جوكر 1", "callback_data": "set_jocker1m_chat"},
                    {"text": f"📋 المجدولة ({len(self.jocker1m_pending_queue)})", "callback_data": "jocker1m_view_queue"}
                ],
                [
                    {"text": f"🎯 حد الرابحة: {'🟢' if self.jocker1m_win_limit_enabled else '🔴'} (متبقي {self.jocker1m_win_remaining})", "callback_data": "toggle_jocker1m_win_limit"},
                    {"text": f"🔢 هدف الرابحة ({self.jocker1m_win_target_total})", "callback_data": "set_jocker1m_win_target"}
                ],
                [
                    {"text": f"⚡ الدخول المتزامن ({self.jocker1m_max_concurrent})", "callback_data": "set_j1m_concurrent"},
                    {"text": f"📈 منفذة/مستلمة: {self.svc_stats['JOCKER1M']['executed']}/{self.svc_stats['JOCKER1M']['received']}", "callback_data": "svc_panel_JOCKER1M"}
                ],
            ]
        else:  # THUGURAT
            tmult_lbl = f"×{self.thugurat_mtg_multiplier:g}" + (" (ثابت)" if self.thugurat_mtg_multiplier == 1 else "")
            buy_lbl = self._thugurat_sticker_label(self.thugurat_buy_sticker)
            sell_lbl = self._thugurat_sticker_label(self.thugurat_sell_sticker)
            sess_lbl = {"IDLE": "لا جلسة", "WAITING_BASMALA": "بانتظار بسم الله", "ACTIVE": "جلسة نشطة"}.get(self.thugurat_session_state, self.thugurat_session_state)
            rows += [
                [
                    {"text": f"💵 الأساسي (${self.thugurat_base_amount:g})", "callback_data": "set_thugurat_amount"},
                    {"text": f"🔁 التدبيلات ({self.thugurat_mtg_steps})", "callback_data": "set_thugurat_steps"}
                ],
                [
                    {"text": f"✖️ حجم التدبيل ({tmult_lbl})", "callback_data": "set_thugurat_mult"},
                    {"text": f"⏱ التأخير (+{self.thugurat_entry_delay:g}ث)", "callback_data": "set_thugurat_delay"}
                ],
                [
                    {"text": "📢 ضبط قناة الثغرات", "callback_data": "set_thugurat_chat"},
                    {"text": f"📋 المجدولة ({len(self.thugurat_pending_queue)})", "callback_data": "thugurat_view_queue"}
                ],
                [
                    {"text": f"🟢 ملصق الشراء: {buy_lbl}", "callback_data": "thugurat_register_buy"},
                    {"text": f"🔴 ملصق البيع: {sell_lbl}", "callback_data": "thugurat_register_sell"}
                ],
                [
                    {"text": "🗑 تصفير ملصقات الثغرات", "callback_data": "thugurat_clear_stickers"}
                ],
                [
                    {"text": f"🎯 حد الرابحة: {'🟢' if self.thugurat_win_limit_enabled else '🔴'} (متبقي {self.thugurat_win_remaining})", "callback_data": "toggle_thugurat_win_limit"},
                    {"text": f"🔢 هدف الرابحة ({self.thugurat_win_target_total})", "callback_data": "set_thugurat_win_target"}
                ],
                [
                    {"text": "🟢 ابدأ مراقبة الثغرات", "callback_data": "thugurat_start_monitor"},
                    {"text": "⏹ إنهاء الجلسة", "callback_data": "thugurat_end_session"}
                ],
                [
                    {"text": f"📊 حالة الجلسة: {sess_lbl}", "callback_data": "svc_panel_THUGURAT"}
                ],
            ]

        if code in ("FUTURE", "JOCKER15M", "JOCKER1M", "THUGURAT"):
            rows.append([
                {"text": f"🔁 إعادة المحاولة عند فشل الدخول: {'🟢' if self.entry_retry_enabled else '🔴'}",
                 "callback_data": "toggle_entry_retry"},
                {"text": f"⚠️ غير منفذة: {self.service_not_executed.get(code, 0)}",
                 "callback_data": f"svc_panel_{code}"},
            ])
        rows.append([
            {"text": f"📊 إحصائيات الخدمة", "callback_data": f"stats_view_{code}"},
            {"text": f"🗑️ تصفير الخدمة", "callback_data": f"stats_reset_{code}"},
        ])
        rows.append([{"text": "🔙 رجوع للقائمة الرئيسية", "callback_data": "cmd_status"}])
        return {"inline_keyboard": rows}

    @staticmethod
    def _thugurat_sticker_label(sticker: dict) -> str:
        if not sticker:
            return "غير مسجّل ⚠️"
        emj = sticker.get("emoji") or ""
        doc = sticker.get("doc_id") or sticker.get("unique_id")
        return f"{emj} محفوظ" if doc or emj else "غير مسجّل ⚠️"

    def _svc_records(self, code: str) -> tuple[list, float]:
        if code == "FUTURE":
            return self.future_daily_records, self.future_total_turnover
        if code == "JOCKER15M":
            return self.jocker_daily_records, self.jocker_total_turnover
        if code == "JOCKER1M":
            return self.jocker1m_daily_records, self.jocker1m_total_turnover
        if code == "THUGURAT":
            return self.thugurat_daily_records, self.thugurat_total_turnover
        return self.daily_records, self.total_turnover

    def _svc_today_line(self, code: str) -> str:
        recs, turn = self._svc_records(code)
        total = len(recs)
        wins = sum(1 for r in recs if r["result"] == "WIN")
        rate = (wins / total * 100.0) if total else 0.0
        on = "🟢" if self.svc_enabled.get(code) else "🔴"
        return f"{on} {SERVICE_TITLES[code]} — <code>{wins}/{total}</code> ({rate:.0f}%) | 💵 <code>${format_money(turn)}</code>"

    def format_service_panel_text(self, code: str) -> str:
        code = code.upper()
        if code not in self.svc_enabled:
            code = "CHESS"
        acc = self.get_active_account()
        acc_mode_str = "🧪 تجريبي" if self.is_demo_mode else "💵 حقيقي 🔥"
        on_txt = "🟢 مفعّلة" if self.svc_enabled.get(code) else "🔴 متوقفة"
        recs, turn = self._svc_records(code)
        total = len(recs)
        wins = sum(1 for r in recs if r["result"] == "WIN")
        rate = (wins / total * 100.0) if total else 0.0

        svc_transparency = ""
        if code in self.svc_stats:
            svc_transparency = self._svc_stat_line(code) + "\n"
        not_exec_line = ""
        if code in ("FUTURE", "JOCKER15M", "JOCKER1M", "THUGURAT"):
            not_exec_line = f"⚠️ <b>لم تُنفَّذ (سوق مغلق/خطأ):</b> <code>{self.service_not_executed.get(code, 0)}</code> |          🔁 <b>إعادة المحاولة:</b> {'🟢' if self.entry_retry_enabled else '🔴'}\n"

        header = (
            f"⚙️ <b>إعدادات خدمة {SERVICE_TITLES[code]}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🔌 <b>الحالة:</b> {on_txt}\n"
            f"👤 <b>الحساب:</b> <b>{html.escape(acc['name'])}</b> ({acc_mode_str})\n"
            f"📊 <b>إحصائيات اليوم:</b> <code>{wins}/{total}</code> ({rate:.1f}%) | 💵 <code>${format_money(turn)}</code>\n"
            f"{not_exec_line}"
            f"{svc_transparency}"
            f"━━━━━━━━━━━━━━━━━━━━\n"
        )

        if code == "CHESS":
            body = (
                f"💵 <b>الأساسي:</b> <code>${self.base_amount:g}</code> | 🔁 <b>تدبيل:</b> "
                f"{'🟢' if self.martingale_enabled else '🔴'}\n"
                f"🔭 <b>المسح:</b> <b>{self.get_scope_label()}</b>\n"
                f"📊 <b>المؤشرات:</b> {self.get_active_indicators_summary()}"
            )
        elif code == "FUTURE":
            body = (
                f"💵 <b>الأساسي:</b> <code>${self.future_base_amount:g}</code> | 🔁 <b>التدبيلات:</b> <code>{self.future_mtg_steps}</code>\n"
                f"⏱ <b>التأخير:</b> <code>+{self.future_entry_delay:g}ث</code> | 📋 <b>المجدولة:</b> <code>{len(self.future_pending_queue)}</code>\n"
                f"🎯 <b>حد الرابحة:</b> {'🟢 مفعّل' if self.future_win_limit_enabled else '🔴 متوقف'} — متبقي <code>{self.future_win_remaining}</code> من <code>{self.future_win_target_total}</code>"
            )
        elif code == "JOCKER15M":
            body = (
                f"💵 <b>الأساسي:</b> <code>${self.jocker_base_amount:g}</code> | 🔁 <b>التدبيلات:</b> <code>{self.jocker_mtg_steps}</code>\n"
                f"⏱ <b>التأخير:</b> <code>+{self.jocker_entry_delay:g}ث</code> | 📋 <b>المجدولة:</b> <code>{len(self.jocker_pending_queue)}</code>\n"
                f"📢 <b>القناة:</b> <code>{self.jocker_chat_id}</code>\n"
                f"🎯 <b>حد الرابحة:</b> {'🟢 مفعّل' if self.jocker_win_limit_enabled else '🔴 متوقف'} — متبقي <code>{self.jocker_win_remaining}</code> من <code>{self.jocker_win_target_total}</code>"
            )
        elif code == "JOCKER1M":
            body = (
                f"💵 <b>الأساسي:</b> <code>${self.jocker1m_base_amount:g}</code> | 🔁 <b>التدبيلات:</b> <code>{self.jocker1m_mtg_steps}</code>\n"
                f"⏱ <b>التأخير:</b> <code>+{self.jocker1m_entry_delay:g}ث</code> | 📋 <b>المجدولة:</b> <code>{len(self.jocker1m_pending_queue)}</code>\n"
                f"📢 <b>القناة:</b> <code>{self.jocker1m_chat_id}</code> — صيغة: EURUSD-OTCp / 12:08 PM / 1 Minutes / CALL UP\n"
                f"🎯 <b>حد الرابحة:</b> {'🟢 مفعّل' if self.jocker1m_win_limit_enabled else '🔴 متوقف'} — متبقي <code>{self.jocker1m_win_remaining}</code> من <code>{self.jocker1m_win_target_total}</code>"
            )
        else:
            tl = "متصل ✅" if self.telethon_connected else "غير متصل ⏳"
            sess_lbl = {"IDLE": "لا جلسة", "WAITING_BASMALA": "بانتظار بسم الله", "ACTIVE": "جلسة نشطة"}.get(self.thugurat_session_state, self.thugurat_session_state)
            body = (
                f"💵 <b>الأساسي:</b> <code>${self.thugurat_base_amount:g}</code> | 🔁 <b>التدبيلات:</b> <code>{self.thugurat_mtg_steps}</code>\n"
                f"⏱ <b>التأخير:</b> <code>+{self.thugurat_entry_delay:g}ث</code> | 📋 <b>المجدولة:</b> <code>{len(self.thugurat_pending_queue)}</code>\n"
                f"📢 <b>القناة:</b> <code>{self.thugurat_chat_id}</code> | 🛰 <b>المستمع:</b> {tl}\n"
                f"🧩 <b>الجلسة:</b> {sess_lbl} | 🏛 <b>الزوج:</b> <code>{self.thugurat_current_pair or '—'}</code> | ⏱ <b>المدة:</b> <code>{self.thugurat_current_duration or '—'}</code>\n"
                f"🟢 <b>ملصق الشراء:</b> {self._thugurat_sticker_label(self.thugurat_buy_sticker)} | 🔴 <b>ملصق البيع:</b> {self._thugurat_sticker_label(self.thugurat_sell_sticker)}\n"
                f"🎯 <b>حد الرابحة:</b> {'🟢 مفعّل' if self.thugurat_win_limit_enabled else '🔴 متوقف'} — متبقي <code>{self.thugurat_win_remaining}</code> من <code>{self.thugurat_win_target_total}</code>"
            )
        return header + body

    def format_dashboard_text(self) -> str:
        status_icon = "🟢 يعمل الآن" if self.is_running else "🔴 متوقف"
        conn_icon = "متصل مستقر ✅" if self.authenticated else "جاري الاتصال ⏳"
        acc = self.get_active_account()
        safe_acc_name = html.escape(acc["name"])
        acc_mode_str = "🧪 تجريبي (Demo)" if self.is_demo_mode else "💵 حقيقي (Live) 🔥"
        bal_label = "رصيد الديمو" if self.is_demo_mode else "الرصيد الحقيقي"
        bal_str = f"${format_money(self.account_balance)}" if self.account_balance is not None else "جاري الجلب..."

        active_svcs_list = [SERVICE_TITLES[k] for k in SERVICE_ORDER if self.svc_enabled.get(k)]
        active_svcs_txt = " + ".join(active_svcs_list) if active_svcs_list else "لا توجد خدمة مفعّلة"

        if self.limits_enabled:
            if self.limit_start_balance is not None:
                p_goal = f"${format_money(self.limit_start_balance + self.profit_limit)}" if self.profit_limit > 0 else "—"
                l_goal = f"${format_money(max(0.0, self.limit_start_balance - self.loss_limit))}" if self.loss_limit > 0 else "—"
                limits_status = f"🟢 مفعّل (ربح: <code>{p_goal}</code> | خسارة: <code>{l_goal}</code>)"
            else:
                limits_status = f"🟢 مفعّل (+${self.profit_limit:g} / -${self.loss_limit:g})"
        else:
            limits_status = "🔴 متوقف"

        if self.boost_enabled:
            boost_status = f"🟢 مفعّل (+${self.boost_increment:g})"
        else:
            boost_status = "🔴 متوقف"

        tl_status = "متصل ونشط ✅" if self.telethon_connected else ("بانتظار الاتصال ⏳" if (TG_API_ID and TG_API_HASH and TG_SESSION_STRING) else "غير مضبوط ⚠️")
        svc_lines = "\n".join(self._svc_today_line(c) for c in SERVICE_ORDER)

        return (
            f"🎛 <b>لوحة إدارة عبود تريدينج</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⚙️ <b>البوت الكلي:</b> {status_icon}\n"
            f"👤 <b>الحساب النشط:</b> <b>{safe_acc_name}</b> (<code>{acc['uid']}</code>)\n"
            f"🎛 <b>نوع الحساب:</b> {acc_mode_str}\n"
            f"💰 <b>{bal_label}:</b> <code>{bal_str}</code>\n"
            f"🌐 <b>السيرفر:</b> {conn_icon} | 🛰 <b>مستمع القنوات:</b> {tl_status}\n"
            f"🔀 <b>الخدمات المفعّلة:</b> <code>{active_svcs_txt}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📊 <b>ملخص اليوم:</b>\n"
            f"{svc_lines}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🩺 <b>خدمات القنوات:</b>\n"
            + "\n".join(self._svc_stat_line(c) for c in ("JOCKER1M", "JOCKER15M", "THUGURAT")) + "\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🎯 <b>الحدود:</b> {limits_status} | 🛡️ <b>التعزيز:</b> {boost_status}\n"
            f"<i>اضغط على اسم أي خدمة لفتح لوحة إعداداتها وحدها.</i>"
            + ((
                f"\n━━━━━━━━━━━━━━━━━━━━\n"
                f"🩺 <b>آخر أحداث القنوات:</b>\n"
                + "\n".join(html.escape(x) for x in list(self.channel_diag)[-8:])
            ) if self.channel_diag else "")
        )

    async def ingest_future_signals_text(self, text: str):
        now_utc3 = datetime.now(tz=TZ_UTC3)
        parsed_list = parse_future_signals_batch(text, now_utc3)
        if not parsed_list:
            await self.send_admin("⚠️ لم يتم العثور على إشارات مستقبلية بصيغة صحيحة في هذه الرسالة. تأكد من وجود الزوج والوقت والمدة (مثل: <code>EURUSD 14:01 1M CALL</code>).")
            return

        now_ep = time.time()
        added_1m = 0
        added_15m = 0
        skipped_past = 0

        for item in parsed_list:
            if item["entry_epoch_utc"] < (now_ep - 5.0):
                skipped_past += 1
                continue
            is_dup = any(
                (q["base_code"] == item["base_code"] and q["is_otc"] == item["is_otc"] and abs(q["entry_epoch_utc"] - item["entry_epoch_utc"]) < 2 and q["duration_sec"] == item["duration_sec"])
                for q in self.future_pending_queue
            )
            if not is_dup:
                self.future_pending_queue.append(item)
                if item["duration_sec"] == 60:
                    added_1m += 1
                else:
                    added_15m += 1

        self.future_pending_queue.sort(key=lambda x: x["entry_epoch_utc"])
        self.refresh_mode_state()

        total_q = len(self.future_pending_queue)
        c_1m = sum(1 for x in self.future_pending_queue if x["duration_sec"] == 60)
        c_15m = sum(1 for x in self.future_pending_queue if x["duration_sec"] > 60)
        past_note = f"\n⚠️ تم تجاوز <code>{skipped_past}</code> صفقة انتهى وقتها مسبقًا." if skipped_past > 0 else ""

        await self.send_admin(
            f"✅ <b>تم فرز وإضافة الإشارات المستقبلية بنجاح!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"➕ <b>المضاف من هذه الرسالة:</b> <code>{added_1m + added_15m}</code> صفقة (1M: <code>{added_1m}</code> | 15M: <code>{added_15m}</code>)\n"
            f"📋 <b>إجمالي الجدول النشط الآن:</b> <code>{total_q}</code> صفقة (1M: <code>{c_1m}</code> | 15M: <code>{c_15m}</code>){past_note}\n"
            f"<i>يمكنك إرسال أو توجيه بقية الرسائل الآن، أو الضغط على «▶️ بدء التداول».</i>",
            self.build_main_keyboard()
        )

    @staticmethod
    def _parse_dmy_date(val: str) -> datetime | None:
        clean = (val or "").strip().replace("-", "/").replace(".", "/")
        for fmt in ("%d/%m/%Y", "%d/%m/%y"):
            try:
                return datetime.strptime(clean, fmt).replace(tzinfo=TZ_UTC3)
            except ValueError:
                continue
        return None

    @staticmethod
    def _classify_future_msg_outcome(text: str) -> str | None:
        """
        يركّز فقط على رسائل الإشارات والنتائج في القناة ويتجاهل الرسائل العامة/التعليمية/المثبتة.
        يعيد "WIN" أو "LOSS" أو None إذا كانت الرسالة غير مرتبطة بنتيجة صفقة.
        """
        if not text:
            return None
        u = text.upper()
        if any(skip_k in u for skip_k in ("فيديو تعليمي", "رسالة مثبتة", "لنفترض", "إعلان", "مسابقة", "VIP", "ملاحظة")):
            if not re.search(r'(?:WIN|LOSS|✅|❌|✔|✖|ربح|خسارة)', u):
                return None

        has_loss = bool(re.search(r'(?:\bLOSS\b|❌|✖|خسارة)', u))
        has_win = bool(re.search(r'(?:\bWIN\b|✅|✔|ربح)', u))

        if has_loss and not has_win:
            return "LOSS"
        if has_win and not has_loss:
            return "WIN"
        if has_loss and has_win:
            if re.search(r'(?:LOSS|❌|✖)\s*$', u.strip()):
                return "LOSS"
            return "WIN"
        return None

    @staticmethod
    def _is_real_market_open_day(dt_utc3: datetime) -> bool:
        # أيام السوق الحقيقي المفتوح: الإثنين (0) إلى الجمعة (4) — يستثني السبت (5) والأحد (6)
        return dt_utc3.weekday() in (0, 1, 2, 3, 4)

    @staticmethod
    def _is_target_future_three_msg(text: str) -> bool:
        """
        يركّز على رسائل قوائم الإشارات المستقبلية اليومية (1M و 15M بكافة أزواجها مثل EURUSD / EURGBP-OTC / USDJPY / GBPUSD)
        ويتجاهل الرسائل التعليمية أو المثبتة أو العامة غير المرتبطة بقوائم الإشارات.
        """
        if not text:
            return False
        u = text.upper()
        if any(bad in u for bad in ("فيديو تعليمي", "رسالة مثبتة", "لنفترض", "إعلان", "مسابقة")):
            return False
        has_time_tf = bool(re.search(r'\d{1,2}:\d{2}\s+(?:\d{1,2}\s*M|M\s*\d{1,2})', u))
        has_dir = bool(re.search(r'\b(?:CALL|PUT)\b', u))
        return has_time_tf and has_dir

    async def analyze_future_channel_period(self, start_str: str, end_str: str) -> str:
        start_dt = self._parse_dmy_date(start_str)
        end_dt = self._parse_dmy_date(end_str)
        if not start_dt or not end_dt:
            return "⚠️ صيغة التاريخ غير صحيحة. استخدم الصيغة: <code>1/11/2026</code> إلى <code>5/12/2026</code>"

        if start_dt > end_dt:
            start_dt, end_dt = end_dt, start_dt

        start_bound = start_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        end_bound = end_dt.replace(hour=23, minute=59, second=59, microsecond=0)

        if not TELETHON_AVAILABLE or not (TG_API_ID and TG_API_HASH and TG_SESSION_STRING):
            return (
                "⚠️ <b>تحليل سجل القناة يتطلب ربط حساب Telethon</b> (<code>TG_API_ID</code> / <code>TG_API_HASH</code> / <code>TG_SESSION_STRING</code>) "
                "لقراءة رسائل القناة التاريخية ضمن الفترة المحددة."
            )

        client = None
        day_stats = {}  # "DD/MM/YYYY" -> {"direct": int, "mtg": int, "loss": int}
        detailed_list = []
        scanned_msgs = 0
        matched_three_msgs = 0

        try:
            client = TelegramClient(StringSession(TG_SESSION_STRING), int(TG_API_ID), TG_API_HASH)
            await client.connect()
            if not await client.is_user_authorized():
                return "❌ جلسة Telethon غير مصرح بها لقراءة القناة."

            raw_cid = self.future_channel_id.strip()
            if raw_cid.lstrip("-").isdigit():
                clean_num = raw_cid.replace("-100", "").lstrip("-")
                entity = int(f"-100{clean_num}")
            else:
                entity = raw_cid.lstrip("@")

            async for msg in client.iter_messages(entity, limit=8000):
                if not msg or not msg.date:
                    continue
                msg_dt_utc3 = msg.date.astimezone(TZ_UTC3)
                if msg_dt_utc3 < start_bound:
                    break
                if msg_dt_utc3 > end_bound:
                    continue

                scanned_msgs += 1
                if not self._is_real_market_open_day(msg_dt_utc3):
                    continue

                txt = (msg.raw_text or "").strip()
                if not self._is_target_future_three_msg(txt):
                    continue

                matched_three_msgs += 1
                d_key = msg_dt_utc3.strftime("%d/%m/%Y")
                items = extract_future_detailed_trades(txt)
                if items:
                    if d_key not in day_stats:
                        day_stats[d_key] = {"direct": 0, "mtg": 0, "loss": 0}
                    for it in items:
                        oc = it["outcome"]
                        if oc == "WIN_DIRECT":
                            day_stats[d_key]["direct"] += 1
                        elif oc == "WIN_MTG":
                            day_stats[d_key]["mtg"] += 1
                        elif oc == "LOSS":
                            day_stats[d_key]["loss"] += 1
                        if oc in ("WIN_DIRECT", "WIN_MTG", "LOSS"):
                            detailed_list.append({
                                "date": d_key,
                                "pair": it["pair"],
                                "time": it["time"],
                                "sort_mins": it["sort_mins"],
                                "tf": it["tf"],
                                "dir": it["dir"],
                                "outcome": oc,
                                "badge": it["badge"]
                            })
        except Exception as e:
            return f"⚠️ تعذر قراءة سجل القناة (<code>{self.future_channel_id}</code>): <code>{html.escape(str(e))}</code>"
        finally:
            if client:
                try:
                    await client.disconnect()
                except Exception:
                    pass

        detailed_list.sort(key=lambda x: (x["sort_mins"], datetime.strptime(x["date"], "%d/%m/%Y")))
        self.last_future_analyzed_trades = detailed_list
        self.last_future_analyzed_range = f"{start_dt.strftime('%d/%m/%Y')} إلى {end_dt.strftime('%d/%m/%Y')}"

        if not day_stats:
            return (
                f"📊 <b>تحليل الإشارات المستقبلية (الرسائل الثلاث • أيام السوق المفتوح)</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"📢 <b>القناة:</b> <code>{self.future_channel_id}</code>\n"
                f"📅 <b>الفترة:</b> <code>{start_dt.strftime('%d/%m/%Y')}</code> ⬅️ <code>{end_dt.strftime('%d/%m/%Y')}</code>\n"
                f"ℹ️ لم يتم العثور على نتائج للرسائل الثلاث في أيام السوق الحقيقي المفتوح ضمن هذه الفترة "
                f"(تم فحص {scanned_msgs} رسالة وتجاهل غير المرتبط بها)."
            )

        sorted_days = sorted(
            day_stats.keys(),
            key=lambda d_s: datetime.strptime(d_s, "%d/%m/%Y")
        )

        tot_direct = sum(day_stats[d]["direct"] for d in sorted_days)
        tot_mtg = sum(day_stats[d]["mtg"] for d in sorted_days)
        tot_wins = tot_direct + tot_mtg
        tot_loss = sum(day_stats[d]["loss"] for d in sorted_days)
        total_all = tot_wins + tot_loss
        win_pct = (tot_wins / total_all * 100.0) if total_all > 0 else 0.0

        day_lines = []
        for d_s in sorted_days:
            dd = day_stats[d_s]["direct"]
            dm = day_stats[d_s]["mtg"]
            dw = dd + dm
            dl = day_stats[d_s]["loss"]
            day_lines.append(
                f"• <code>{d_s}</code>: 🟢 ربح <b>{dw}</b> (مباشر: <b>{dd}</b> | تدبيلة: <b>{dm}</b>) | 🔴 خسارة <b>{dl}</b>"
            )

        return (
            f"📊 <b>تقرير تحليل الإشارات المستقبلية (يومي + إجمالي)</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📢 <b>القناة:</b> <code>{self.future_channel_id}</code>\n"
            f"📅 <b>من:</b> <code>{start_dt.strftime('%d/%m/%Y')}</code>  <b>إلى:</b> <code>{end_dt.strftime('%d/%m/%Y')}</code>\n"
            f"📌 <b>النطاق:</b> الرسائل الثلاث اليومية فقط (أيام السوق الحقيقي المفتوح • رسائل مطابقة: <code>{matched_three_msgs}</code>)\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🗓️ <b>التفصيل اليومي:</b>\n" + "\n".join(day_lines) + "\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📈 <b>الإجمالي الكلي للفترة:</b>\n"
            f"• إجمالي الصفقات المحسوبة: <b>{total_all}</b> (نسبة النجاح: <b>{win_pct:.1f}%</b>)\n"
            f"• 🟢 إجمالي الرابحة: <b>{tot_wins}</b> (صح واحد ✔️: <b>{tot_direct}</b> | صحين ✔️✔️: <b>{tot_mtg}</b>)\n"
            f"• 🔴 إجمالي الخاسرة (❌): <b>{tot_loss}</b>\n\n"
            f"💡 <i>تم حفظ <code>{len(detailed_list)}</code> صفقة مرتبة زمنيًا؛ اضغط <b>«📅 إرسال الجدول المرتب بالوقت»</b> لعرضها وإرسالها مجدولة بالنتيجة.</i>"
        )

    def format_sorted_future_schedule_chunks(self) -> list[str]:
        """
        ينظّم الإشارات المستخرجة من الفترة بحيث يظهر:
        تاريخ اليوم (📅 DD/MM/YYYY)
        وتحته صفقات ذلك اليوم مرتبة حسب الوقت (00:00 -> 23:59) ومختصرة وبجانب كل صفقة نتيجتها (✔️ / ✔️✔️ / ❌)
        مع تكرار ذلك لكل يوم في الفترة.
        """
        if not self.last_future_analyzed_trades:
            return ["ℹ️ لا توجد إشارات محللة محفوظة بعد. اضغط أولاً على <b>«📊 تحليل فترة من القناة»</b>."]

        by_day = {}
        for t in self.last_future_analyzed_trades:
            by_day.setdefault(t["date"], []).append(t)

        sorted_days = sorted(by_day.keys(), key=lambda d_s: datetime.strptime(d_s, "%d/%m/%Y"))

        header = (
            f"🗓️ <b>جدول الإشارات المستقبلية اليومي المرتب بالوقت</b>\n"
            f"📆 <b>الفترة:</b> <code>{self.last_future_analyzed_range}</code> | <b>الإجمالي:</b> <code>{len(self.last_future_analyzed_trades)}</code> صفقة\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
        )

        day_blocks = []
        for d_s in sorted_days:
            d_trades = sorted(by_day[d_s], key=lambda x: x["sort_mins"])
            w_cnt = sum(1 for x in d_trades if x["outcome"] in ("WIN_DIRECT", "WIN_MTG"))
            l_cnt = sum(1 for x in d_trades if x["outcome"] == "LOSS")
            block_lines = [
                f"📅 <b>{d_s}</b>  <i>(🟢 {w_cnt} | 🔴 {l_cnt})</i>"
            ]
            for t in d_trades:
                if t["outcome"] == "WIN_DIRECT":
                    res_s = "✔️"
                elif t["outcome"] == "WIN_MTG":
                    res_s = "✔️✔️"
                else:
                    res_s = "❌"
                d_arrow = "🟢" if t["dir"] == "CALL" else "🔴"
                block_lines.append(
                    f"• <code>{t['time']}</code> | <b>{t['pair']}</b> ({t['tf']}) {d_arrow} <b>{t['dir']}</b> ⬅️ {res_s}"
                )
            day_blocks.append("\n".join(block_lines))

        chunks = []
        cur_txt = header
        for blk in day_blocks:
            if len(cur_txt) + len(blk) + 4 > 3800:
                chunks.append(cur_txt.strip())
                cur_txt = blk + "\n\n"
            else:
                cur_txt += blk + "\n\n"
        if cur_txt.strip():
            chunks.append(cur_txt.strip())
        return chunks

    @staticmethod
    def _parse_jocker_outcome_details(text: str, msg_dt_utc3: datetime) -> dict | None:
        """
        يحلل سطر النتيجة الفعلي في قناة Jocker15M (يتجاهل بطاقات الإشارة والأسطر التراكمية Win:/Loss:/Esse par:):
        - أمثلة رسائل النتيجة:
          * ✅1G -> EURUSD 01:15 ⬆️  (ربح بتدبيلة 1G)
          * ✅ -> EURUSD 17:45 ⬆️     (ربح مباشر)
          * loss✅2G -> EURUSD 14:30 ⬆️ أو loss -> EURUSD 03:30 ⬆️ (خسارة)
        """
        if not text:
            return None
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        target_line = ""
        for ln in lines:
            u_ln = ln.upper()
            if "15 MINUTOS" in u_ln or "ESSE PAR" in u_ln or "WIN:" in u_ln or "LOSS:" in u_ln:
                continue
            if ("→" in ln or "->" in ln or "➡" in ln) and re.search(r'(?:✅|✔|☑|✓|\bLOSS\b|❌)', u_ln):
                target_line = u_ln
                break

        if not target_line:
            return None

        tm = re.search(r'(?<!\d)(\d{1,2}):(\d{2})(?::(\d{2}))?(?!\d)', target_line)
        sig_key = ""
        elapsed_mins = None
        if tm:
            sh, sm = int(tm.group(1)), int(tm.group(2))
            if 0 <= sh <= 23 and 0 <= sm <= 59:
                sig_key = f"{sh:02d}:{sm:02d}"
                sig_dt = msg_dt_utc3.replace(hour=sh, minute=sm, second=0, microsecond=0)
                diff_sec = (msg_dt_utc3 - sig_dt).total_seconds()
                if diff_sec < -43200:
                    diff_sec += 86400
                elif diff_sec > 43200:
                    diff_sec -= 86400
                elapsed_mins = diff_sec / 60.0

        if target_line.startswith("LOSS") or re.search(r'(?:❌|✖|✗|\bLOSS\b)', target_line):
            return {"kind": "LOSS", "sig_key": sig_key, "elapsed_mins": elapsed_mins}

        if re.search(r'\b1G\b', target_line) or (elapsed_mins is not None and 24.0 <= elapsed_mins <= 36.0):
            return {"kind": "WIN_MTG1", "sig_key": sig_key, "elapsed_mins": elapsed_mins}

        if re.search(r'(?:✅|✔|☑|✓|\bWIN\b)', target_line):
            return {"kind": "WIN_DIRECT", "sig_key": sig_key, "elapsed_mins": elapsed_mins}

        return None

    async def analyze_jocker15m_channel_period(self, start_str: str, end_str: str) -> str:
        start_dt = self._parse_dmy_date(start_str)
        end_dt = self._parse_dmy_date(end_str)
        if not start_dt or not end_dt:
            return "⚠️ صيغة التاريخ غير صحيحة. استخدم الصيغة: <code>1/11/2026</code> إلى <code>5/12/2026</code>"

        if start_dt > end_dt:
            start_dt, end_dt = end_dt, start_dt

        start_bound = start_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        end_bound = end_dt.replace(hour=23, minute=59, second=59, microsecond=0)

        if not TELETHON_AVAILABLE or not (TG_API_ID and TG_API_HASH and TG_SESSION_STRING):
            return (
                "⚠️ <b>تحليل سجل قناة Jocker15M يتطلب ربط حساب Telethon</b> "
                "(<code>TG_API_ID</code> / <code>TG_API_HASH</code> / <code>TG_SESSION_STRING</code>)."
            )

        client = None
        day_stats = {}  # "DD/MM/YYYY" -> {"direct": int, "mtg1": int, "loss": int, "seen_keys": set()}
        scanned_msgs = 0

        try:
            client = TelegramClient(StringSession(TG_SESSION_STRING), int(TG_API_ID), TG_API_HASH)
            await client.connect()
            if not await client.is_user_authorized():
                return "❌ جلسة Telethon غير مصرح بها لقراءة القناة."

            raw_cid = self.jocker_chat_id.strip()
            if raw_cid.lstrip("-").isdigit():
                clean_num = raw_cid.replace("-100", "").lstrip("-")
                entity = int(f"-100{clean_num}")
            else:
                entity = raw_cid.lstrip("@")

            async for msg in client.iter_messages(entity, limit=8000):
                if not msg or not msg.date:
                    continue
                msg_dt_utc3 = msg.date.astimezone(TZ_UTC3)
                if msg_dt_utc3 < start_bound:
                    break
                if msg_dt_utc3 > end_bound:
                    continue

                scanned_msgs += 1
                txt = (msg.raw_text or "").strip()
                parsed_oc = self._parse_jocker_outcome_details(txt, msg_dt_utc3)
                if parsed_oc:
                    d_key = msg_dt_utc3.strftime("%d/%m/%Y")
                    s_key = parsed_oc.get("sig_key") or f"msg_{msg.id}"
                    if d_key not in day_stats:
                        day_stats[d_key] = {"direct": 0, "mtg1": 0, "loss": 0, "seen_keys": set()}
                    if s_key in day_stats[d_key]["seen_keys"]:
                        continue
                    day_stats[d_key]["seen_keys"].add(s_key)

                    k_type = parsed_oc["kind"]
                    if k_type == "WIN_DIRECT":
                        day_stats[d_key]["direct"] += 1
                    elif k_type == "WIN_MTG1":
                        day_stats[d_key]["mtg1"] += 1
                    elif k_type == "LOSS":
                        day_stats[d_key]["loss"] += 1
        except Exception as e:
            return f"⚠️ تعذر قراءة سجل قناة Jocker15M (<code>{self.jocker_chat_id}</code>): <code>{html.escape(str(e))}</code>"
        finally:
            if client:
                try:
                    await client.disconnect()
                except Exception:
                    pass

        if not day_stats:
            return (
                f"📊 <b>تحليل قناة Jocker15M (15 دقيقة)</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"📢 <b>القناة:</b> <code>{self.jocker_chat_id}</code>\n"
                f"📅 <b>الفترة:</b> <code>{start_dt.strftime('%d/%m/%Y')}</code> ⬅️ <code>{end_dt.strftime('%d/%m/%Y')}</code>\n"
                f"ℹ️ لم يتم العثور على نتائج صفقات ضمن هذه الفترة (تم فحص {scanned_msgs} رسالة)."
            )

        sorted_days = sorted(
            day_stats.keys(),
            key=lambda d_s: datetime.strptime(d_s, "%d/%m/%Y")
        )

        tot_direct = sum(day_stats[d]["direct"] for d in sorted_days)
        tot_mtg1 = sum(day_stats[d]["mtg1"] for d in sorted_days)
        tot_w = tot_direct + tot_mtg1
        tot_l = sum(day_stats[d]["loss"] for d in sorted_days)
        tot_all = tot_w + tot_l
        win_pct = (tot_w / tot_all * 100.0) if tot_all > 0 else 0.0

        day_lines = []
        for d_s in sorted_days:
            dd = day_stats[d_s]["direct"]
            dm = day_stats[d_s]["mtg1"]
            dw = dd + dm
            dl = day_stats[d_s]["loss"]
            day_lines.append(
                f"• <code>{d_s}</code>: 🟢 رابحة <b>{dw}</b> (مباشر: <b>{dd}</b> | تدبيلة 1G: <b>{dm}</b>) | 🔴 خاسرة <b>{dl}</b>"
            )

        return (
            f"🃏 <b>إحصائيات Jocker15M الدقيقة (15 دقيقة)</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📅 <b>الفترة:</b> <code>{start_dt.strftime('%d/%m/%Y')}</code> ⬅️ <code>{end_dt.strftime('%d/%m/%Y')}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🗓️ <b>في كل يوم:</b>\n" + "\n".join(day_lines) + "\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📈 <b>إجمالي الفترة:</b>\n"
            f"• 🟢 إجمالي الرابحة: <b>{tot_w}</b> (مباشر: <b>{tot_direct}</b> | تدبيلة 1G: <b>{tot_mtg1}</b>)\n"
            f"• 🔴 إجمالي الخاسرة: <b>{tot_l}</b>\n"
            f"• 📊 مجموع الصفقات: <b>{tot_all}</b> (نسبة النجاح: <b>{win_pct:.1f}%</b>)"
        )

    def build_future_schedule_html_file_bytes(self) -> tuple[str, bytes]:
        """
        يولّد ملف HTML منسق وجميل ومرتب زمنيًا (كل يوم في يومه، ومرتب حسب التوقيت)
        بنفس شكل رسائل القناة مع نتيجة كل إشارة.
        """
        filename = "future_signals_schedule.html"
        if not self.last_future_analyzed_trades:
            return filename, "<html><body><h3>لا توجد بيانات محللة</h3></body></html>".encode("utf-8")

        by_day = {}
        for t in self.last_future_analyzed_trades:
            dk = t["date"]
            by_day.setdefault(dk, []).append(t)

        sorted_day_keys = sorted(by_day.keys(), key=lambda d_s: datetime.strptime(d_s, "%d/%m/%Y"))

        sections_html = []
        for dk in sorted_day_keys:
            d_trades = sorted(by_day[dk], key=lambda x: x["sort_mins"])
            w_cnt = sum(1 for x in d_trades if x["outcome"] in ("WIN_DIRECT", "WIN_MTG"))
            l_cnt = sum(1 for x in d_trades if x["outcome"] == "LOSS")
            cards_html = []
            for idx_t, tr in enumerate(d_trades, start=1):
                res_color = "#22c55e" if "WIN" in tr["outcome"] else "#ef4444"
                card_txt = html.escape(tr["raw_card"]).replace("\n", "<br>")
                cards_html.append(
                    f'<div class="sig-card" style="border-right:4px solid {res_color};">'
                    f'<div class="sig-top"><span class="idx">#{idx_t}</span><span class="badge" style="color:{res_color};">{html.escape(tr["badge"])}</span></div>'
                    f'<div class="sig-body">{card_txt}</div>'
                    f'</div>'
                )
            sections_html.append(
                f'<section class="day-sec">'
                f'<div class="day-hdr"><span>📅 {html.escape(dk)}</span><span>🟢 ربح: {w_cnt} | 🔴 خسارة: {l_cnt}</span></div>'
                f'<div class="grid">{"".join(cards_html)}</div>'
                f'</section>'
            )

        html_doc = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<title>جدول الإشارات المستقبلية المرتب</title>
<style>
  body {{ font-family: Tahoma, Arial, sans-serif; background:#0f172a; color:#f8fafc; margin:0; padding:20px; }}
  .wrap {{ max-width:960px; margin:auto; }}
  h1 {{ font-size:20px; margin-bottom:6px; color:#38bdf8; }}
  .sub {{ color:#94a3b8; font-size:13px; margin-bottom:20px; }}
  .day-sec {{ background:#1e293b; border-radius:10px; padding:14px; margin-bottom:18px; border:1px solid #334155; }}
  .day-hdr {{ display:flex; justify-content:space-between; font-weight:bold; padding-bottom:10px; margin-bottom:12px; border-bottom:1px solid #334155; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(210px, 1fr)); gap:10px; }}
  .sig-card {{ background:#0f172a; border-radius:8px; padding:10px; font-size:13px; }}
  .sig-top {{ display:flex; justify-content:space-between; font-size:12px; margin-bottom:6px; font-weight:bold; }}
  .idx {{ color:#94a3b8; }}
  .sig-body {{ line-height:1.5; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>🗓️ جدول الإشارات المستقبلية المرتبة بالوقت (كل يوم في يومه)</h1>
  <div class="sub">الفترة: {html.escape(self.last_future_analyzed_range)} • إجمالي الإشارات: {len(self.last_future_analyzed_trades)}</div>
  {"".join(sections_html)}
</div>
</body>
</html>"""
        return filename, html_doc.encode("utf-8")

    async def send_admin_document(self, filename: str, content_bytes: bytes, caption: str) -> bool:
        if not self.http_session:
            return False
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendDocument"
        for attempt in range(1, 4):
            form = aiohttp.FormData()
            form.add_field("chat_id", str(ADMIN_CHAT_ID))
            form.add_field("caption", caption[:1024])
            form.add_field("parse_mode", "HTML")
            form.add_field(
                "document",
                content_bytes,
                filename=filename,
                content_type="text/html; charset=utf-8"
            )
            try:
                async with self.http_session.post(url, data=form, timeout=aiohttp.ClientTimeout(total=30.0)) as resp:
                    res = await resp.json()
                    if res and res.get("ok"):
                        log("TG_DOC_OK", f"تم إرسال ملف التقرير {filename} بنجاح ✅")
                        return True
                    log("TG_DOC_ERR", f"فشل إرسال الملف ({filename}): {res}")
            except Exception as e:
                log("TG_DOC_WARN", f"محاولة {attempt} لإرسال الملف {filename} فشلت: {e}")
            await asyncio.sleep(0.6 * attempt)
        return False

    def build_limits_keyboard(self) -> dict:
        en_btn = (
            {"text": "🎯 حالة الحدود: مفعّل 🟢", "callback_data": "limits_toggle_enable"}
            if self.limits_enabled
            else {"text": "🎯 حالة الحدود: متوقف 🔴", "callback_data": "limits_toggle_enable"}
        )
        return {
            "inline_keyboard": [
                [en_btn],
                [
                    {"text": f"📈 حد الربح (+${self.profit_limit:g})", "callback_data": "set_profit_limit"},
                    {"text": f"📉 حد الخسارة (-${self.loss_limit:g})", "callback_data": "set_loss_limit"}
                ],
                [
                    {"text": "🔄 تصفير نقطة البداية من الرصيد الحالي", "callback_data": "limits_reset_base"}
                ],
                [
                    {"text": "🔙 رجوع للقائمة الرئيسية", "callback_data": "cmd_status"}
                ]
            ]
        }

    def format_limits_menu_text(self) -> str:
        en_str = "🟢 <b>مفعّل</b> (يوقف البوت والتدبيل والصفقات فورًا عند بلوغ أحد الحدين)" if self.limits_enabled else "🔴 <b>متوقف</b>"
        bal_str = f"${format_money(self.account_balance)}" if self.account_balance is not None else "غير متاح"

        if self.limit_start_balance is not None:
            start_str = f"${format_money(self.limit_start_balance)}"
            target_profit_str = f"${format_money(self.limit_start_balance + self.profit_limit)}" if self.profit_limit > 0 else "غير محدد"
            target_loss_str = f"${format_money(max(0.0, self.limit_start_balance - self.loss_limit))}" if self.loss_limit > 0 else "غير محدد"
        elif self.account_balance is not None:
            b = float(self.account_balance)
            start_str = f"${format_money(b)} (عند التشغيل)"
            target_profit_str = f"${format_money(b + self.profit_limit)}" if self.profit_limit > 0 else "غير محدد"
            target_loss_str = f"${format_money(max(0.0, b - self.loss_limit))}" if self.loss_limit > 0 else "غير محدد"
        else:
            start_str = "بانتظار جلب الرصيد"
            target_profit_str = "—"
            target_loss_str = "—"

        return (
            f"🎯 <b>إعدادات حدود الربح والخسارة الدقيقة</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⚙️ <b>الحالة العامة:</b> {en_str}\n"
            f"💰 <b>الرصيد الفعلي الحالي:</b> <code>{bal_str}</code>\n"
            f"📍 <b>رصيد بدء التداول:</b> <code>{start_str}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📈 <b>حد الربح:</b> <code>+${self.profit_limit:g}</code> ⬅️ يتوقف عند: <b>{target_profit_str}</b>\n"
            f"📉 <b>حد الخسارة:</b> <code>-${self.loss_limit:g}</code> ⬅️ يتوقف عند: <b>{target_loss_str}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<i>ملاحظة: يعتمد النظام على الرصيد الفعلي فقط دون احتساب العائد، ويقلّص عدد الصفقات المتزامنة تلقائيًا إذا اقتربت من الحد.</i>"
        )

    def build_boost_keyboard(self) -> dict:
        en_btn = (
            {"text": "🛡️ حالة التعزيز: مفعّل 🟢", "callback_data": "boost_toggle_enable"}
            if self.boost_enabled
            else {"text": "🛡️ حالة التعزيز: متوقف 🔴", "callback_data": "boost_toggle_enable"}
        )
        mode_btn = (
            {"text": "🎯 نوع التعزيز: العودة لقمة الرصيد 💰", "callback_data": "boost_toggle_mode"}
            if self.boost_mode == "CAPITAL"
            else {"text": "🎯 نوع التعزيز: عدد صفقات ناجحة 🏆", "callback_data": "boost_toggle_mode"}
        )

        return {
            "inline_keyboard": [
                [en_btn],
                [mode_btn],
                [
                    {"text": f"➕ زيادة التعزيز (+${self.boost_increment:g})", "callback_data": "set_boost_inc"},
                    {"text": f"🔢 عدد الصفقات ({self.boost_target_wins})", "callback_data": "set_boost_wins"}
                ],
                [
                    {"text": "🔄 تصفير التعزيز والعودة للأساسي", "callback_data": "boost_reset_now"}
                ],
                [
                    {"text": "🔙 رجوع للقائمة الرئيسية", "callback_data": "cmd_status"}
                ]
            ]
        }

    def format_boost_menu_text(self) -> str:
        en_str = "🟢 <b>مفعّل</b>" if self.boost_enabled else "🔴 <b>متوقف</b>"
        mode_str = (
            "💰 <b>العودة لقمة الرصيد الفعلية</b> (يراقب الرصيد الفعلي ويعود للأساسي عند الوصول لأعلى قمة وصل لها)"
            if self.boost_mode == "CAPITAL"
            else f"🏆 <b>عدد صفقات ناجحة محددة</b> (يستمر بالتعزيز حتى يحقق <b>{self.boost_target_wins}</b> صفقات رابحة)"
        )
        peak_str = f"${format_money(self.peak_balance)}" if self.peak_balance is not None else "غير مسجل بعد"
        bal_str = f"${format_money(self.account_balance)}" if self.account_balance is not None else "غير متاح"
        active_orig_base = self.base_amount
        active_cur_base = self.get_current_entry_base()

        if self.in_boost_recovery:
            if self.boost_mode == "CAPITAL":
                prog = f"🔥 <b>نشط الآن (للصفقات الجديدة)</b> | الأساسي المعزّز: <b>${active_cur_base:g}</b> | الرصيد الفعلي: <code>{bal_str}</code> / القمة: <code>{peak_str}</code>"
            else:
                prog = f"🔥 <b>نشط الآن (للصفقات الجديدة)</b> | الأساسي المعزّز: <b>${active_cur_base:g}</b> | المنجز: <code>{self.boost_wins_done}/{self.boost_target_wins}</code> صفقات"
        else:
            prog = f"⏳ في وضع الاستعداد (الأساسي الحالي: <b>${active_orig_base:g}</b>)"

        return (
            f"🛡️ <b>إعدادات التعزيز الذكي بعد الخسارة</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⚙️ <b>الحالة:</b> {en_str}\n"
            f"🎯 <b>نظام التعزيز:</b> {mode_str}\n"
            f"➕ <b>مقدار الزيادة الواحدة:</b> <code>+${self.boost_increment:g}</code> (تبدأ من الصفقات الجديدة فقط)\n"
            f"🏆 <b>عدد الصفقات المستهدفة:</b> <code>{self.boost_target_wins} صفقات ناجحة</code>\n"
            f"🏔 <b>قمة الرصيد المسجلة:</b> <code>{peak_str}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📍 <b>الوضع الحالي:</b> {prog}"
        )

    def build_indicators_keyboard(self) -> dict:
        master_btn = (
            {"text": "🎛 التفعيل العام للمؤشرات: مفعّل 🟢", "callback_data": "ind_toggle_master"}
            if self.indicators_enabled
            else {"text": "🎛 التفعيل العام للمؤشرات: متوقف 🔴", "callback_data": "ind_toggle_master"}
        )
        bb_btn = (
            {"text": f"📈 البولينجر باند ({int(self.ind_bb_zone * 100)}%): 🟢", "callback_data": "ind_toggle_bb"}
            if self.ind_bb_enabled
            else {"text": "📈 البولينجر باند: 🔴", "callback_data": "ind_toggle_bb"}
        )
        rsi_btn = (
            {"text": f"📉 RSI ({int(self.ind_rsi_oversold)}/{int(self.ind_rsi_overbought)}): 🟢", "callback_data": "ind_toggle_rsi"}
            if self.ind_rsi_enabled
            else {"text": "📉 مؤشر RSI: 🔴", "callback_data": "ind_toggle_rsi"}
        )
        wick_btn = (
            {"text": "🕯️ فلتر الجسم والذيل: 🟢", "callback_data": "ind_toggle_wick"}
            if self.ind_wick_enabled
            else {"text": "🕯️ فلتر الجسم والذيل: 🔴", "callback_data": "ind_toggle_wick"}
        )
        stoch_btn = (
            {"text": f"⚡ ستوكاستيك ({int(self.ind_stoch_oversold)}/{int(self.ind_stoch_overbought)}): 🟢", "callback_data": "ind_toggle_stoch"}
            if self.ind_stoch_enabled
            else {"text": "⚡ ستوكاستيك: 🔴", "callback_data": "ind_toggle_stoch"}
        )
        atr_btn = (
            {"text": "🌊 فلتر السيولة ATR: 🟢", "callback_data": "ind_toggle_atr"}
            if self.ind_atr_enabled
            else {"text": "🌊 فلتر السيولة ATR: 🔴", "callback_data": "ind_toggle_atr"}
        )

        return {
            "inline_keyboard": [
                [master_btn],
                [bb_btn, {"text": "🎚 حساسية BB", "callback_data": "ind_set_bb"}],
                [rsi_btn, {"text": "🎚 مستويات RSI", "callback_data": "ind_set_rsi"}],
                [wick_btn, stoch_btn],
                [atr_btn],
                [{"text": "🔙 رجوع للقائمة الرئيسية", "callback_data": "cmd_status"}]
            ]
        }

    def format_indicators_menu_text(self) -> str:
        master_str = "🟢 <b>مفعّل</b> (يتم دمج المؤشرات مع الشطرنج)" if self.indicators_enabled else "🔴 <b>متوقف</b> (الاعتماد على الشطرنج فقط)"
        return (
            f"📊 <b>إعدادات المؤشرات والفلاتر المساعدة</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🎛 <b>الحالة العامة:</b> {master_str}\n\n"
            f"• <b>📈 البولينجر باند (20, 2):</b> {'🟢 مفعّل' if self.ind_bb_enabled else '🔴 متوقف'} "
            f"(نطاق الوصول: <code>{int(self.ind_bb_zone * 100)}%</code>)\n"
            f"• <b>📉 مؤشر RSI (14):</b> {'🟢 مفعّل' if self.ind_rsi_enabled else '🔴 متوقف'} "
            f"(شراء ≤ <code>{int(self.ind_rsi_oversold)}</code> | بيع ≥ <code>{int(self.ind_rsi_overbought)}</code>)\n"
            f"• <b>🕯️ فلتر الجسم والذيل:</b> {'🟢 مفعّل' if self.ind_wick_enabled else '🔴 متوقف'} "
            f"(يمنع الدوجي والذيل العكسي الطويل)\n"
            f"• <b>⚡ ستوكاستيك (5,3,3):</b> {'🟢 مفعّل' if self.ind_stoch_enabled else '🔴 متوقف'} "
            f"(شراء ≤ <code>{int(self.ind_stoch_oversold)}</code> | بيع ≥ <code>{int(self.ind_stoch_overbought)}</code>)\n"
            f"• <b>🌊 فلتر السيولة ATR (14):</b> {'🟢 مفعّل' if self.ind_atr_enabled else '🔴 متوقف'}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<i>ملاحظة: الشروط مضبوطة بدرجة متوسطة لرفع دقة الإشارات دون تفويت الفرص.</i>"
        )

    def build_accounts_keyboard(self) -> dict:
        rows = []
        for idx, acc in enumerate(self.accounts):
            prefix = "✅ " if idx == self.active_account_idx else "👤 "
            live_tag = "Live✅" if acc.get("has_dedicated_live") else "Live⚠️"
            rows.append([{
                "text": f"{prefix}{acc['name']} ({acc['uid']}) [Demo✅|{live_tag}]",
                "callback_data": f"select_acc_{idx}"
            }])

        rows.append([
            {"text": "🔑 تحديث جلسة الديمو", "callback_data": "set_demo_auth"},
            {"text": "🔥 تحديث جلسة الحقيقي", "callback_data": "set_live_auth"}
        ])
        rows.append([
            {"text": "➕ إضافة حساب جديد", "callback_data": "add_account_start"},
            {"text": "🗑️ حذف حساب", "callback_data": "menu_delete_account"}
        ])
        rows.append([
            {"text": "🔙 رجوع للقائمة الرئيسية", "callback_data": "cmd_status"}
        ])
        return {"inline_keyboard": rows}

    def build_delete_accounts_keyboard(self) -> dict:
        rows = []
        for idx, acc in enumerate(self.accounts):
            rows.append([{
                "text": f"🗑️ حذف: {acc['name']} ({acc['uid']})",
                "callback_data": f"del_acc_{idx}"
            }])
        rows.append([{"text": "🔙 رجوع لإدارة الحسابات", "callback_data": "menu_accounts"}])
        return {"inline_keyboard": rows}

    def build_scope_keyboard(self) -> dict:
        def mark(code: str, title: str) -> str:
            return f"✅ {title}" if self.scan_scope == code else title

        return {
            "inline_keyboard": [
                [{"text": mark("CURRENCIES", "💱 أزواج العملات فقط"), "callback_data": "scope_CURRENCIES"}],
                [{"text": mark("CRYPTO", "🪙 أزواج الكريبتو فقط"), "callback_data": "scope_CRYPTO"}],
                [{"text": mark("STOCKS", "📈 الأسهم فقط"), "callback_data": "scope_STOCKS"}],
                [{"text": mark("CURR_CRYPTO", "💱 + 🪙 العملات والكريبتو معًا"), "callback_data": "scope_CURR_CRYPTO"}],
                [{"text": mark("ALL", "🌐 جميع الأسواق (عملات + كريبتو + أسهم)"), "callback_data": "scope_ALL"}],
                [{"text": "🔙 رجوع للقائمة الرئيسية", "callback_data": "cmd_status"}]
            ]
        }

    # ==========================================
    # خدمة الثغرات (THUGURAT)
    # ==========================================
    @staticmethod
    def same_channel(cid, target) -> bool:
        """مقارنة آيديات القنوات مع تجاهل بادئة -100 (نفس أسلوب البوت)."""
        a = str(cid or "").strip().replace("-100", "").lstrip("-")
        b = str(target or "").strip().replace("-100", "").lstrip("-")
        return bool(a) and bool(b) and a.isdigit() and a == b

    @staticmethod
    def to_telethon_chat(raw):
        """يحوّل آيدي القناة المحفوظ إلى صيغة يفهمها Telethon (-100...)."""
        s = str(raw or "").strip()
        if not s or "ضع_" in s or "هنا" in s:
            return None
        neg = s.startswith("-")
        digits = s.lstrip("-").replace(" ", "")
        if not digits.isdigit():
            return s.lstrip("@")
        if neg and digits.startswith("100"):
            return int("-" + digits)
        return int("-100" + digits)

    def reset_thugurat_session(self, reason: str = ""):
        self.thugurat_session_state = "IDLE"
        self.thugurat_current_pair = None
        self.thugurat_current_duration = None
        self.thugurat_warning_copied = False
        log("THUGURAT_RESET", f"🕳️ تم تصفير جلسة الثغرات ({reason})")

    async def start_thugurat_monitoring(self):
        """بدء المراقبة يدويًا من الزر بدون انتظار التحذير أو «بسم الله»."""
        self.thugurat_session_state = "ACTIVE"
        self.thugurat_current_pair = None
        self.thugurat_current_duration = None
        self.thugurat_last_msg_ts = time.time()
        self.svc_enabled["THUGURAT"] = True
        self.is_running = True
        self._save_bot_state()
        log("THUGURAT_START", "🕳️ بدأت مراقبة الثغرات يدويًا من لوحة الإعدادات")
        await self.send_admin(
            "🟢 <b>بدأت مراقبة الثغرات الآن</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "👀 ينتظر: اسم الزوج ← المدة ← الملصق (أخضر/أحمر).\n"
            "<i>الدخول يتم فور وصول الملصق بعد تأخير الإعداد، بمدة الرسالة نفسها.</i>",
            self.build_service_panel_keyboard("THUGURAT")
        )
        await self.send_channel("🟢 <b>بدأت مراقبة جلسة الثغرات</b>\n⏳ بانتظار الزوج والمدة والملصق.")

    @staticmethod
    def _extract_sticker_info(msg) -> dict | None:
        st = getattr(msg, "sticker", None)
        if not st:
            return None
        emoji = getattr(st, "emoji", "") or ""
        if not emoji:
            try:
                for attr in (getattr(st, "attributes", None) or []):
                    alt = getattr(attr, "alt", None)
                    if alt:
                        emoji = alt
                        break
            except Exception:
                emoji = ""
        doc_id = getattr(st, "id", None)
        mime = getattr(st, "mime_type", "") or ""
        return {"emoji": emoji, "doc_id": str(doc_id) if doc_id else "", "unique_id": "", "mime": mime}

    async def register_thugurat_sticker(self, msg: dict, is_buy: bool):
        st = msg.get("sticker") or {}
        emoji = st.get("emoji") or ""
        unique_id = st.get("file_unique_id") or ""
        mime = st.get("mime_type") or ""
        record = {
            "emoji": emoji,
            "unique_id": unique_id,
            "doc_id": "",
            "mime": mime,
            "saved_at": datetime.now(tz=TZ_UTC3).isoformat(),
        }
        if is_buy:
            self.thugurat_buy_sticker = record
            label = "ملصق الشراء (CALL) 🟢"
        else:
            self.thugurat_sell_sticker = record
            label = "ملصق البيع (PUT) 🔴"
        self._save_bot_state()
        self.awaiting_input = None
        note = ""
        if not emoji:
            note = "\n⚠️ لم أستطع قراءة إيموجي الملصق — أرسل ملصقًا واضحًا مرة أخرى."
        await self.send_admin(
            f"✅ <b>تم حفظ {label}</b>\n"
            f"🔖 الإيموجي: <code>{emoji or '—'}</code> | 🆔 <code>{unique_id or '—'}</code>{note}",
            self.build_service_panel_keyboard("THUGURAT")
        )
        log("THUGURAT_STICKER", f"تم تسجيل {label}: emoji={emoji}")

    async def tg_upload_file(self, method: str, chat_id, file_bytes: bytes, filename: str,
                             caption: str = "", reply_markup: dict = None, field: str = "document"):
        """رفع ملف إلى Telegram Bot API (multipart) مع كابشن وأزرار اختيارية."""
        if not self.http_session:
            return None
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{method}"
        try:
            form = aiohttp.FormData()
            form.add_field("chat_id", str(chat_id))
            if caption:
                form.add_field("caption", caption)
                form.add_field("parse_mode", "HTML")
            if reply_markup:
                form.add_field("reply_markup", json.dumps(reply_markup, ensure_ascii=False))
            form.add_field(field, file_bytes, filename=filename, content_type="application/octet-stream")
            async with self.http_session.post(url, data=form) as resp:
                return await resp.json()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log("TG_UPLOAD_ERR", f"تعذر رفع الملف ({method}): {type(e).__name__}")
            return None

    def reset_thugurat_stickers(self):
        self.thugurat_buy_sticker = {}
        self.thugurat_sell_sticker = {}
        self.thugurat_pending_learn = None
        self._save_bot_state()
        log("THUGURAT_STICKER", "🗑 تم تصفير ملصقات الثغرات — يمكن إعادة التسجيل من جديد.")

    async def send_thugurat_sticker_card(self, sticker: dict, pair: str, duration: int, msg=None):
        """
        بطاقة تعلّم الملصق: صورة/معاينة الملصق نفسه + زرّي الشراء والبيع.
        الضغطة الواحدة تحفظ مُعرّفه وتنفّذ الصفقة المعلّقة فورًا.
        """
        dur_lbl = f"{max(1, int(duration) // 60)}M"
        caption = (
            "🆕 <b>ملصق جديد غير مسجّل في قناة الثغرات</b>\n"
            f"🏛 <b>الزوج:</b> <code>{pair}</code> | ⏱ <b>المدة:</b> <code>{dur_lbl}</code>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"❓ <b>ما اتجاه هذا الملصق؟</b> اضغط الزر المناسب خلال {int(self.thugurat_learn_timeout)} ثانية\n"
            "<i>الضغطة تحفظ الملصق مرة واحدة، ويتعرّف عليه البوت بعدها تلقائيًا.</i>"
        )
        kb = {"inline_keyboard": [[
            {"text": "🟢 هذا شراء (CALL)", "callback_data": "tg_learn_buy"},
            {"text": "🔴 هذا بيع (PUT)", "callback_data": "tg_learn_sell"},
        ]]}
        data = None
        if msg is not None:
            try:
                data = await msg.download_media(file=bytes)
            except Exception as e:
                log("THUGURAT_STICKER_DL", f"تعذر تحميل صورة الملصق: {e}")
                data = None

        mime = (sticker.get("mime") or "").lower()
        if "tgs" in mime:
            filename = "sticker.tgs"
        elif "webm" in mime:
            filename = "sticker.webm"
        elif "png" in mime:
            filename = "sticker.png"
        else:
            filename = "sticker.webp"

        msg_id = None
        sticker_sent = False
        if data:
            try:
                res = await self.tg_upload_file("sendSticker", ADMIN_CHAT_ID, data, filename, field="sticker")
                sticker_sent = bool(res and res.get("ok"))
            except Exception as e:
                log("THUGURAT_STICKER_CARD", f"تعذر إرسال الملصق كستيكر: {e}")
                sticker_sent = False
            if sticker_sent:
                # الملصق ظهر كمعاينة كبيرة، ونرسل بعده بطاقة السؤال والأزرار
                await self.send_admin(caption, kb)
            else:
                # نوع قد لا يُقبل كستيكر (tgs/webm) → مستند مع كابشن وأزرار
                try:
                    res2 = await self.tg_upload_file("sendDocument", ADMIN_CHAT_ID, data, filename, caption=caption, reply_markup=kb, field="document")
                    if res2 and res2.get("ok"):
                        msg_id = (res2.get("result") or {}).get("message_id")
                except Exception as e:
                    log("THUGURAT_STICKER_CARD", f"تعذر إرسال بطاقة الملصق: {e}")
        if msg_id is None and not sticker_sent:
            await self.send_admin(caption, kb)
        return msg_id

    async def learn_thugurat_sticker(self, direction: str) -> str:
        """
        تُستدعى عند ضغط زر «هذا شراء/هذا بيع»: تحفظ مُعرّف الملصق المعلّق
        وتنفّذ الصفقة المعلّقة فورًا إن كانت الجلسة نشطة.
        """
        pend = self.thugurat_pending_learn
        if not pend:
            return "expired"
        sticker = dict(pend.get("sticker") or {})
        record = {
            "emoji": sticker.get("emoji") or "",
            "unique_id": sticker.get("unique_id") or "",
            "doc_id": sticker.get("doc_id") or "",
            "mime": sticker.get("mime") or "",
            "saved_at": datetime.now(tz=TZ_UTC3).isoformat(),
        }
        if direction == "call":
            self.thugurat_buy_sticker = record
            label = "شراء (CALL) 🟢"
        else:
            self.thugurat_sell_sticker = record
            label = "بيع (PUT) 🔴"

        pair = str(pend.get("pair") or "")
        duration = int(pend.get("duration") or 60)
        admin_msg_id = pend.get("admin_msg_id")
        self.thugurat_pending_learn = None
        self._save_bot_state()

        executed = False
        if pair and duration and self.svc_enabled.get("THUGURAT", False):
            self.thugurat_current_pair = pair
            self.thugurat_current_duration = duration
            self.queue_thugurat_trade(direction, record)
            executed = True

        if admin_msg_id:
            try:
                await self.tg_api("editMessageReplyMarkup", {
                    "chat_id": ADMIN_CHAT_ID,
                    "message_id": int(admin_msg_id),
                    "reply_markup": {"inline_keyboard": []},
                }, req_timeout=10.0, retries=1)
            except Exception:
                pass

        await self.send_admin(
            f"✅ <b>تم حفظ الملصق كـ {label}</b>\n"
            f"🏛 <code>{pair or '—'}</code> | ⏱ <code>{max(1, duration // 60)}M</code>\n"
            f"{'⚡ تم تنفيذ الصفقة المعلّقة فورًا.' if executed else '💾 تم الحفظ فقط (لا توجد صفقة معلّقة تُنفّذ).'}",
            self.build_service_panel_keyboard("THUGURAT")
        )
        log("THUGURAT_STICKER", f"تم تعلّم ملصق {label} عبر البطاقة (doc_id={record['doc_id'] or '—'})")
        return "ok"

    async def _thugurat_pending_expiry(self, token: int):
        await asyncio.sleep(float(self.thugurat_learn_timeout))
        pend = self.thugurat_pending_learn
        if not pend or pend.get("token") != token:
            return
        self.thugurat_pending_learn = None
        self.thugurat_current_pair = None
        self.thugurat_current_duration = None
        await self.send_admin(
            "⌛ <b>انتهت مهلة تحديد اتجاه الملصق (15 ثانية)</b> — أُهملت الإشارة بدون تنفيذ.\n"
            "<i>أرسل الإشارة مرة أخرى، أو سجّل الملصقات مسبقًا من لوحة الثغرات.</i>",
            self.build_service_panel_keyboard("THUGURAT")
        )
        log("THUGURAT_STICKER", "⌛ انتهت مهلة تعلّم الملصق — أُهملت الإشارة.")

    def match_thugurat_sticker(self, sticker: dict) -> str | None:
        if not sticker:
            return None
        doc_id = str(sticker.get("doc_id") or "")
        emoji = (sticker.get("emoji") or "").strip()
        for direction, saved in (("call", self.thugurat_buy_sticker), ("put", self.thugurat_sell_sticker)):
            if not saved:
                continue
            saved_doc = str(saved.get("doc_id") or "")
            if doc_id and saved_doc and doc_id == saved_doc:
                return direction
            saved_emoji = (saved.get("emoji") or "").strip()
            if emoji and saved_emoji and emoji == saved_emoji:
                return direction
        registered = bool(self.thugurat_buy_sticker or self.thugurat_sell_sticker)
        if registered:
            # ملصق غير معروف أثناء جلسة: لا تخمين
            return None
        return classify_sticker_emoji(emoji)

    def _thugurat_is_duplicate(self, pair: str, direction: str, sig: str) -> bool:
        last = getattr(self, "thugurat_last_exec", None) or {}
        if not last:
            return False
        now_ep = time.time()
        if sig and last.get("sig") == sig and (now_ep - float(last.get("ts", 0))) < 180.0:
            return True
        if last.get("pair") == pair and last.get("direction") == direction and (now_ep - float(last.get("ts", 0))) < 60.0:
            return True
        return False

    async def handle_thugurat_message(self, client, msg, text: str, sticker: dict | None):
        """
        حالة جلسة الثغرات:
        تحذير (يُنسخ مرة واحدة) → «بسم الله» (اعتماد) → زوج → مدة → ملصق (تنفيذ فوري).
        أي رسالة أخرى (دردشة/Win/Loss/صور) تُتجاهل تمامًا.
        """
        if not self.svc_enabled.get("THUGURAT", False):
            return
        self.thugurat_last_msg_ts = time.time()
        t = (text or "").strip()

        # 1) نهاية الجلسة
        if is_thugurat_session_end(t):
            self.reset_thugurat_session("رسالة «انتهت جلسة»")
            await self.send_admin("🕳️ <b>انتهت جلسة الثغرات</b> — تم تصفير الحالة.", self.build_service_panel_keyboard("THUGURAT"))
            return

        # 2) الرسالة التحذيرية: تُنسخ لقناة الشطرنج مرة واحدة وتعلن بدء المراقبة
        if is_thugurat_warning(t):
            if not self.thugurat_warning_copied:
                await self.copy_thugurat_warning_to_channel(client, msg, t)
                self.thugurat_warning_copied = True
                if self.thugurat_session_state == "IDLE":
                    self.thugurat_session_state = "WAITING_BASMALA"
                    self.thugurat_current_pair = None
                    self.thugurat_current_duration = None
                await self.send_channel("🔎 <b>تم رصد بدء جلسة الثغرات</b>\n⏳ بانتظار الزوج ثم المدة ثم الملصق.")
                await self.send_admin("🕳️ <b>وصلت الرسالة التحذيرية</b> — نُسخت لقناة الشطرنج وبدأت المراقبة.")
            return

        # 3) «بسم الله» = اعتماد بدء الجلسة (تسجيل فقط)
        if is_thugurat_session_start(t):
            if self.thugurat_session_state in ("IDLE", "WAITING_BASMALA"):
                self.thugurat_session_state = "ACTIVE"
                self.thugurat_current_pair = None
                self.thugurat_current_duration = None
                log("THUGURAT_SESSION", "✅ تم اعتماد بدء جلسة الثغرات (بسم الله)")
                await self.send_admin("✅ <b>تم اعتماد بدء جلسة الثغرات</b> — بانتظار الزوج ثم المدة ثم الملصق.")
            return

        # قبل اعتماد الجلسة: لا نفعل شيئًا
        if self.thugurat_session_state != "ACTIVE":
            return

        # 4) اسم الزوج
        pair = normalize_thugurat_pair(t)
        if pair:
            if pair["is_otc"]:
                await self.send_admin(f"⚠️ <b>تم رفض زوج OTC في الثغرات</b>: <code>{html.escape(t)}</code> — السوق الحقيقي فقط.")
                log("THUGURAT_OTC", f"رفض زوج OTC: {t}")
                return
            if self.thugurat_current_pair:
                log("THUGURAT_PAIR_SKIP", f"تجاهل زوج إضافي ({pair['base_code']}) — الزوج الحالي: {self.thugurat_current_pair}")
                return
            self.thugurat_current_pair = pair["base_code"]
            log("THUGURAT_PAIR", f"🏛 زوج الجلسة: {pair['base_code']}")
            return

        # 5) المدة
        dur = normalize_thugurat_duration(t)
        if dur:
            if not self.thugurat_current_pair:
                log("THUGURAT_DUR_SKIP", f"تجاهل مدة ({dur}ث) قبل تحديد الزوج")
                return
            if self.thugurat_current_duration:
                log("THUGURAT_DUR_SKIP", f"تجاهل مدة إضافية ({dur}ث) — المدة الحالية: {self.thugurat_current_duration}ث")
                return
            self.thugurat_current_duration = dur
            log("THUGURAT_DUR", f"⏱ مدة الجلسة: {dur} ثانية")
            return

        # 6) الملصق = التنفيذ
        if sticker:
            direction = self.match_thugurat_sticker(sticker)
            if not direction:
                # ملصق غير مسجّل: إن اكتمل الثلاثي نطلبه بضغطة واحدة، وإلا تحذير وإهمال
                if (self.thugurat_current_pair and self.thugurat_current_duration
                        and self.svc_enabled.get("THUGURAT", False)):
                    if self.thugurat_pending_learn:
                        log("THUGURAT_STICKER", "ملصق جديد أثناء انتظار تحديد ملصق سابق — تم التجاهل.")
                        return
                    self.thugurat_learn_seq += 1
                    token = self.thugurat_learn_seq
                    self.thugurat_pending_learn = {
                        "pair": self.thugurat_current_pair,
                        "duration": int(self.thugurat_current_duration),
                        "sticker": dict(sticker),
                        "token": token,
                    }
                    card_msg_id = await self.send_thugurat_sticker_card(
                        sticker, self.thugurat_current_pair, int(self.thugurat_current_duration), msg
                    )
                    self.thugurat_pending_learn["admin_msg_id"] = card_msg_id
                    asyncio.create_task(self._thugurat_pending_expiry(token))
                    return
                await self.send_admin(
                    "⚠️ <b>ملصق غير معروف أثناء جلسة الثغرات</b> — لم يكتمل الزوج والمدة بعد، لذلك أُهملت الإشارة بدون تخمين.\n"
                    "سجّل ملصقي الشراء والبيع من لوحة إعدادات الثغرات."
                )
                return
            if not self.thugurat_current_pair or not self.thugurat_current_duration:
                log("THUGURAT_PARTIAL", "⚠️ وصل الملصق قبل اكتمال الزوج/المدة — لن يُنفّذ (الشرط: الثلاثي كامل).")
                now_ep = time.time()
                if (now_ep - float(getattr(self, "thugurat_last_partial_notice", 0) or 0)) > 30.0:
                    self.thugurat_last_partial_notice = now_ep
                    await self.send_admin(
                        "⚠️ <b>ملصق ثغرات بدون اكتمال البيانات</b>\n"
                        f"🏛 الزوج: <code>{self.thugurat_current_pair or '—'}</code> | ⏱ المدة: <code>{self.thugurat_current_duration or '—'}</code>\n"
                        "<i>لن يُنفّذ إلا بعد اكتمال الثلاثي (زوج + مدة + ملصق).</i>"
                    )
                return
            self.queue_thugurat_trade(direction, sticker)
            return

        # 7) أي رسالة أخرى (دردشة / Win / Loss / صور) تُتجاهل تمامًا
        return

    def queue_thugurat_trade(self, direction: str, sticker: dict):
        pair = self.thugurat_current_pair
        duration = int(self.thugurat_current_duration or 60)
        sig = f"{sticker.get('doc_id','')}:{sticker.get('emoji','')}"
        if self._thugurat_is_duplicate(pair, direction, sig):
            log("THUGURAT_DUP", f"⏭ تجاهل ملصق مكرر ({pair} {direction})")
            self.thugurat_current_pair = None
            self.thugurat_current_duration = None
            return
        asset = pair  # السوق الحقيقي فقط
        now_ep = time.time()
        item = {
            "asset": asset,
            "base_code": pair,
            "raw_pair": pair,
            "is_otc": False,
            "direction": direction,
            "duration_sec": duration,
            "duration_label": f"{max(1, duration // 60)}M",
            "entry_epoch_utc": now_ep + float(self.thugurat_entry_delay),
            "entry_time_utc3_str": datetime.fromtimestamp(now_ep + float(self.thugurat_entry_delay), tz=TZ_UTC3).strftime("%H:%M:%S"),
            "sticker_sig": sig,
            "signal_uid": None,
        }
        self._svc_stat("THUGURAT", "received")
        self.thugurat_pending_queue.append(item)
        self.thugurat_last_exec = {
            "pair": pair,
            "direction": direction,
            "sig": sig,
            "ts": now_ep,
        }
        # بعد استلام الملصق تُصفّر الحالة حتى لا يتكرر نفس الملصق
        self.thugurat_current_pair = None
        self.thugurat_current_duration = None
        self.refresh_mode_state()
        log("THUGURAT_QUEUED", f"🕳️ جدولة صفقة ثغرات {pair} {direction.upper()} ({duration}ث) — تنفيذ فوري بعد {self.thugurat_entry_delay:g}ث")

    async def copy_thugurat_warning_to_channel(self, client, msg, text: str):
        """
        ينسخ الرسالة التحذيرية إلى قناة الشطرنج كرسالة جديدة تمامًا (بدون forward —
        لأن قناة الثغرات قد تكون محمية وترفض إعادة التوجيه).
        """
        if not CHANNEL_ID or "ضع_" in str(CHANNEL_ID):
            log("THUGURAT_COPY", "تعذر نسخ التحذير: قناة الشطرنج غير مضبوطة.")
            return
        safe_text = html.escape(text or "")
        sent = False
        img_bytes = None
        if getattr(msg, "photo", None) or getattr(msg, "document", None):
            try:
                img_bytes = await msg.download_media(file=bytes)
            except Exception as e:
                log("THUGURAT_COPY_IMG", f"تعذر تحميل صورة التحذير: {e}")
                img_bytes = None
        if img_bytes and len(safe_text) <= 1000:
            try:
                res = await self.tg_upload_file("sendPhoto", CHANNEL_ID, img_bytes, "warning.jpg", caption=safe_text, field="photo")
                sent = bool(res and res.get("ok"))
            except Exception as e:
                log("THUGURAT_COPY_ERR", f"تعذر إرسال صورة التحذير: {e}")
                sent = False
        if not sent:
            try:
                res = await self.tg_api("sendMessage", {
                    "chat_id": CHANNEL_ID,
                    "text": safe_text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                }, req_timeout=15.0, retries=2)
                sent = bool(res and res.get("ok"))
            except Exception as e:
                log("THUGURAT_COPY_ERR", f"تعذر إرسال نص التحذير: {e}")
                sent = False
        if sent:
            log("THUGURAT_COPY", "✅ نُسخت الرسالة التحذيرية إلى قناة الشطرنج (نسخة جديدة بدون forward).")
        else:
            log("THUGURAT_COPY_ERR", "فشل نسخ الرسالة التحذيرية إلى قناة الشطرنج.")

    async def thugurat_session_watchdog_loop(self):
        while True:
            await asyncio.sleep(15)
            try:
                now_ep = time.time()
                last = float(getattr(self, "thugurat_last_msg_ts", 0) or 0)
                if self.thugurat_session_state == "WAITING_BASMALA" and last and (now_ep - last) > 900:
                    self.reset_thugurat_session("انتهاء مهلة اعتماد الجلسة (15 دقيقة)")
                elif self.thugurat_session_state == "ACTIVE" and last and (now_ep - last) > 1800:
                    self.reset_thugurat_session("لا رسائل منذ 30 دقيقة — تصفير تلقائي")

                # نبض القنوات: تنبيه إذا لم تصل أي رسالة من خدمة مفعّلة لفترة طويلة
                for _code in ("JOCKER1M", "JOCKER15M"):
                    if not self.svc_enabled.get(_code, False):
                        continue
                    _last = float(self.last_channel_msg.get(_code, 0) or 0)
                    if _last and (now_ep - _last) > 1200:
                        if (now_ep - float(self._last_off_notice.get(f"hb_{_code}", 0) or 0)) > 1200:
                            self._last_off_notice[f"hb_{_code}"] = now_ep
                            self.diag("HEARTBEAT", f"لا رسائل من قناة {SERVICE_TITLES.get(_code, _code)} منذ {int((now_ep - _last) / 60)} دقيقة — تحقق من الاتصال/الاشتراك")
            except Exception as e:
                log("THUGURAT_WD_ERR", f"{e}")

    # ==========================================
    # جوكر 1 دقيقة (JOCKER1M)
    # ==========================================
    async def handle_jocker1m_message(self, text: str, source: str = "live", msg_key: str | None = None):
        if not self.svc_enabled.get("JOCKER1M", False):
            self.diag("J1_SKIP", "الخدمة متوقفة (🔴) — لم تُعالج")
            return
        parsed = parse_jocker1m_signal(text, datetime.now(tz=TZ_UTC3))
        if not parsed:
            self.diag("J1_SKIP", f"ليست إشارة (نتيجة/دردشة): {(text or '')[:40]!r}")
            return
        left = parsed["entry_epoch_utc"] - time.time()
        self.diag(
            "J1_SIG",
            f"{parsed['raw_pair']} {parsed['direction'].upper()} | دخول {parsed['entry_time_utc3_str']} | متبقي {int(left)}ث"
        )
        if left < -float(self.j1m_exec_window):
            self._svc_stat("JOCKER1M", "received", note=f"متأخرة {int(-left)}ث")
            self.diag("J1_LATE", f"انتهى وقت الإشارة (تأخر {int(-left)}ث) — تُهمَل")
            return
        if msg_key:
            parsed["msg_key"] = msg_key
        self.enqueue_service_signal("JOCKER1M", parsed, source=source)

    # ==========================================
    # حد الرابحة الموحّد (المستقبلية / جوكر 15 / جوكر 1 / الثغرات)
    # ==========================================
    def _handle_service_win_goal_step(self, code: str, is_win: bool):
        prefix = self._WIN_PREFIX.get(code)
        if not prefix or not bool(getattr(self, f"{prefix}_win_limit_enabled", False)):
            return
        if is_win:
            if int(getattr(self, f"{prefix}_win_remaining", 0)) <= 0:
                return
            remaining = max(0, int(getattr(self, f"{prefix}_win_remaining", 0)) - 1)
            setattr(self, f"{prefix}_win_remaining", remaining)
            self._save_bot_state()
            log("WIN_GOAL", f"🎯 [{code}] ربح -> المتبقي للهدف: {remaining}")
            if remaining <= 0:
                self.svc_enabled[code] = False
                if code == "FUTURE":
                    self.future_pending_queue.clear()
                elif code == "JOCKER15M":
                    self.jocker_pending_queue.clear()
                elif code == "JOCKER1M":
                    self.jocker1m_pending_queue.clear()
                elif code == "THUGURAT":
                    self.thugurat_pending_queue.clear()
                self.refresh_mode_state()
                self._save_bot_state()
                asyncio.create_task(self.send_admin(
                    f"🎯 <b>تم تحقيق حد الصفقات الرابحة لخدمة {SERVICE_TITLES.get(code, code)} ✅</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"🏆 تم الوصول إلى <b>0</b> صفقات متبقية، وتم <b>إيقاف الخدمة</b> تلقائيًا.",
                    self.build_main_keyboard()
                ))
        else:
            remaining = int(getattr(self, f"{prefix}_win_remaining", 0)) + 3
            setattr(self, f"{prefix}_win_remaining", remaining)
            self._save_bot_state()
            log("WIN_GOAL", f"⚠️ [{code}] خسارة -> +3 صفقات، المتبقي: {remaining}")
            asyncio.create_task(self.send_admin(
                f"⚠️ <b>خسارة في خدمة {SERVICE_TITLES.get(code, code)} — تمت إضافة +3 للهدف</b>\n"
                f"📉 المتبقي الآن: <b>{remaining}</b> صفقات رابحة."
            ))

    async def tg_api(self, method: str, payload: dict, req_timeout: float = 15.0, retries: int = 3):
        if not self.http_session:
            return None
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{method}"
        timeout_cfg = aiohttp.ClientTimeout(total=req_timeout)

        for attempt in range(1, retries + 1):
            try:
                async with self.http_session.post(url, json=payload, timeout=timeout_cfg) as resp:
                    return await resp.json()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                if attempt == retries:
                    log("TG_WARN", f"تعذر الوصول لتليجرام ({method}): {type(e).__name__}")
                    return None
                await asyncio.sleep(0.5 * attempt)
        return None

    _WIN_PREFIX = {"FUTURE": "future", "JOCKER15M": "jocker", "JOCKER1M": "jocker1m", "THUGURAT": "thugurat"}

    def toggle_service_win_limit(self, code: str) -> bool:
        prefix = self._WIN_PREFIX.get(code)
        if not prefix:
            return False
        attr = f"{prefix}_win_limit_enabled"
        enabled = not bool(getattr(self, attr))
        setattr(self, attr, enabled)
        if enabled and int(getattr(self, f"{prefix}_win_remaining", 0)) <= 0:
            setattr(self, f"{prefix}_win_remaining", max(1, int(getattr(self, f"{prefix}_win_target_total", 4))))
        self._save_bot_state()
        return enabled

    def set_service_win_target(self, code: str, value: int):
        prefix = self._WIN_PREFIX.get(code)
        if not prefix:
            return
        value = max(1, int(value))
        setattr(self, f"{prefix}_win_target_total", value)
        setattr(self, f"{prefix}_win_remaining", value)
        self._save_bot_state()

    async def edit_panel_message(self, msg_id: int, code: str):
        await self.tg_api("editMessageText", {
            "chat_id": ADMIN_CHAT_ID,
            "message_id": msg_id,
            "text": self.format_service_panel_text(code),
            "parse_mode": "HTML",
            "reply_markup": self.build_service_panel_keyboard(code),
        })

    async def send_admin(self, text: str, reply_markup: dict = None):
        payload = {"chat_id": ADMIN_CHAT_ID, "text": text, "parse_mode": "HTML"}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        await self.tg_api("sendMessage", payload, req_timeout=15.0, retries=3)

    async def send_channel(self, text: str, reply_to_message_id: int = None) -> int | None:
        if not CHANNEL_ID or "ضع_" in str(CHANNEL_ID):
            log("WARN", "لم يتم ضبط CHANNEL_ID بعد — تعذّر الإرسال للقناة.")
            return None
        payload = {
            "chat_id": CHANNEL_ID,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True
        }
        if reply_to_message_id is not None:
            payload["reply_to_message_id"] = reply_to_message_id
            payload["allow_sending_without_reply"] = True

        res = await self.tg_api("sendMessage", payload, req_timeout=15.0, retries=3)
        if res and res.get("ok"):
            msg_id = res.get("result", {}).get("message_id")
            log("CHANNEL", f"تم نشر الرسالة في القناة بنجاح ✅ (msg_id={msg_id}, reply_to={reply_to_message_id})")
            return msg_id
        else:
            log("CHANNEL_ERR", f"فشل النشر في القناة: {res}")
            return None

    async def _supervise(self, coro_factory, name: str):
        """يضمن ألا تتوقف مهمة حيوية للأبد: يعيد تشغيلها عند أي خطأ غير متوقع."""
        while True:
            try:
                await coro_factory()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log("SUPERVISOR", f"⚠️ توقفت [{name}] — إعادة تشغيلها خلال ثانية: {e}")
                self.diag("SUPERVISOR", f"{name} أُعيد تشغيلها بعد خطأ: {str(e)[:50]}")
                await asyncio.sleep(1.0)

    async def channel_sender_worker(self):
        while True:
            kind, uid, text = await self.channel_queue.get()
            try:
                if kind == "NEW":
                    msg_id = await self.send_channel(text, reply_to_message_id=None)
                    if uid is not None and msg_id is not None:
                        self.signal_msg_ids[uid] = msg_id
                        if len(self.signal_msg_ids) > 150:
                            oldest_uid = min(self.signal_msg_ids.keys())
                            del self.signal_msg_ids[oldest_uid]
                elif kind == "REPLY":
                    parent_msg_id = self.signal_msg_ids.get(uid) if uid is not None else None
                    await self.send_channel(text, reply_to_message_id=parent_msg_id)
            except Exception as e:
                log("CH_WORKER_ERR", f"خطأ في طابور القناة: {e}")
            finally:
                self.channel_queue.task_done()

    async def daily_midnight_stats_scheduler(self):
        while True:
            await asyncio.sleep(20)
            now_dt = datetime.now(tz=TZ_UTC3)
            today_str = now_dt.strftime("%Y-%m-%d")
            if today_str != self.stats_date:
                if self.daily_records or self.total_turnover > 0:
                    report = self.format_daily_stats_report(force_source="CHESS")
                    await self.send_channel(report)
                self.stats_date = today_str
                self.daily_records.clear()
                self.total_turnover = 0.0
                self._save_bot_state()
            for _src, _title in (("future", "المستقبلية"), ("jocker", "جوكر 15 دقيقة"), ("jocker1m", "جوكر 1 دقيقة"), ("thugurat", "الثغرات")):
                if today_str != getattr(self, f"{_src}_stats_date"):
                    if getattr(self, f"{_src}_daily_records") or getattr(self, f"{_src}_total_turnover") > 0:
                        _rep = self.format_daily_stats_report(force_source={"future": "FUTURE", "jocker": "JOCKER15M", "jocker1m": "JOCKER1M", "thugurat": "THUGURAT"}[_src])
                        await self.send_admin(f"📊 <b>ملخص خدمة {_title} لليوم المنتهي:</b>\n\n{_rep}")
                    setattr(self, f"{_src}_stats_date", today_str)
                    getattr(self, f"{_src}_daily_records").clear()
                    setattr(self, f"{_src}_total_turnover", 0.0)
                    self._save_bot_state()

    # ==========================================
    # معالجة رسائل القناة الخارجية الواردة (channel_post / forwarded)
    # ==========================================
    async def telegram_polling_loop(self):
        offset = 0
        log("TG", "بوت الإدارة وجامع الإشارات جاهز ✅ أرسل /start في الخاص لفتح لوحة التحكم.")
        while True:
            try:
                res = await self.tg_api(
                    "getUpdates",
                    {
                        "offset": offset,
                        "timeout": 15,
                        "allowed_updates": ["message", "callback_query", "channel_post", "edited_channel_post"]
                    },
                    req_timeout=25.0,
                    retries=1
                )
                if not res or not res.get("ok"):
                    await asyncio.sleep(1.5)
                    continue

                for update in res.get("result", []):
                    offset = update["update_id"] + 1

                    # منشورات القنوات تُلتقط عبر مستمع Telethon (خدمات الثغرات/جوكر)
                    if update.get("channel_post") or update.get("edited_channel_post"):
                        continue

                    if "callback_query" in update:
                        cq = update["callback_query"]
                        chat_id = str(cq["message"]["chat"]["id"])
                        msg_id = cq["message"]["message_id"]
                        data = cq.get("data", "")

                        if chat_id != str(ADMIN_CHAT_ID):
                            asyncio.create_task(self.tg_api("answerCallbackQuery", {"callback_query_id": cq["id"]}, req_timeout=10.0, retries=1))
                            continue

                        if data == "stats_reset":
                            self.reset_daily_stats()
                            asyncio.create_task(self.tg_api("answerCallbackQuery", {
                                "callback_query_id": cq["id"],
                                "text": "✅ تم تصفير الإحصائيات وعائد التداول بالكامل!",
                                "show_alert": True
                            }, req_timeout=10.0, retries=1))
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": self.format_dashboard_text(),
                                "parse_mode": "HTML",
                                "reply_markup": self.build_main_keyboard()
                            })
                            continue

                        asyncio.create_task(self.tg_api("answerCallbackQuery", {"callback_query_id": cq["id"]}, req_timeout=10.0, retries=1))

                        if data == "toggle_future_win_limit":
                            self.toggle_service_win_limit("FUTURE")
                            await self.edit_panel_message(msg_id, "FUTURE")
                            continue
                        elif data == "set_future_win_target":
                            self.awaiting_input = "WIN_TARGET_FUTURE"
                            await self.send_admin(
                                "🔢 أرسل الآن <b>عدد الصفقات الرابحة المطلوبة</b> في الإشارات المستقبلية (مثال: <code>4</code>):\n"
                                "<i>(عند كل صفقة رابحة ينقص 1، وعند كل خسارة يُضاف +3 على المتبقي حتى يصل إلى 0 ويتوقف تلقائيًا)</i>"
                            )
                            continue
                        elif data == "future_add_batch":
                            self.awaiting_input = "FUTURE_BATCH_INPUT"
                            await self.send_admin(
                                "📥 <b>تزويد البوت بالإشارات المستقبلية:</b>\n"
                                "أرسل الآن أو وجّه (Forward) رسائل الإشارات المستقبلية (الرسالة الأولى والثانية والثالثة الواحدة تلو الأخرى أو مجتمعة)؛ "
                                "وسيقوم البوت بفرز جميع صفقات <b>1M</b> و <b>15M</b> وترتيبها زمنيًا تلقائيًا:"
                            )
                            continue
                        elif data == "future_view_queue":
                            sorted_q = sorted(self.future_pending_queue, key=lambda x: x["entry_epoch_utc"])
                            if not sorted_q:
                                await self.send_admin("📋 لا توجد صفقات مستقبلية مجدولة حاليًا.")
                            else:
                                lines_q = [
                                    f"{i}. <code>{s['entry_time_utc3_str']}</code> | <b>{s['raw_pair']}</b> | <code>{s['duration_label']}</code> | {'🟢 CALL' if s['direction'] == 'call' else '🔴 PUT'}"
                                    for i, s in enumerate(sorted_q, start=1)
                                ]
                                await self.send_admin(
                                    f"📋 <b>جدول الإشارات المستقبلية المفرزة ({len(sorted_q)} صفقة):</b>\n"
                                    f"━━━━━━━━━━━━━━━━━━━━\n" + "\n".join(lines_q),
                                    self.build_main_keyboard()
                                )
                            continue
                        elif data == "future_send_sorted_schedule":
                            if not self.last_future_analyzed_trades:
                                await self.send_admin("ℹ️ لا توجد إشارات محللة محفوظة بعد. اضغط أولاً على <b>«📊 تحليل فترة من القناة»</b>.", self.build_main_keyboard())
                                continue
                            chunks = self.format_sorted_future_schedule_chunks()
                            for ch_txt in chunks:
                                await self.send_admin(ch_txt)
                                if CHANNEL_ID and "ضع_" not in str(CHANNEL_ID):
                                    await self.send_channel(ch_txt)
                            await self.send_admin("✅ تم إرسال الإشارات المجدولة المرتبة بالوقت إلى جروب/قناة الشطرنج والخاص.", self.build_main_keyboard())
                            continue
                        elif data == "jocker_analyze_period":
                            self.awaiting_input = "JOCKER_ANALYZE_START"
                            await self.send_admin(
                                f"🃏 <b>تحليل صفقات قناة Jocker15M (15 دقيقة)</b>\n"
                                f"📢 القناة: <code>{self.jocker_chat_id}</code>\n"
                                f"📅 أرسل الآن <b>تاريخ البداية</b> (مثال: <code>1/11/2026</code>):"
                            )
                            continue
                        elif data == "future_analyze_period":
                            self.awaiting_input = "FUTURE_ANALYZE_START"
                            await self.send_admin(
                                f"📊 <b>تحليل صفقات الإشارات المستقبلية من القناة</b>\n"
                                f"📢 القناة: <code>{self.future_channel_id}</code>\n"
                                f"📅 أرسل الآن <b>تاريخ البداية</b> (مثال: <code>1/11/2026</code> أو <code>01/11/2026</code>):"
                            )
                            continue
                        elif data == "future_clear_queue":
                            self.future_pending_queue.clear()
                            self.refresh_mode_state()
                            await self.send_admin("🗑️ تم مسح جميع الإشارات المستقبلية المجدولة بنجاح.", self.build_main_keyboard())
                            continue
                        elif data == "set_future_amount":
                            self.awaiting_input = "FUTURE_BASE_AMOUNT"
                            await self.send_admin("💵 أرسل الآن <b>المبلغ الأساسي للإشارات المستقبلية</b> (مثال: <code>10</code>):")
                            continue
                        elif data == "set_future_steps":
                            self.awaiting_input = "FUTURE_MTG_STEPS"
                            await self.send_admin("🔁 أرسل الآن <b>عدد التدبيلات</b> للإشارات المستقبلية (مثال: <code>1</code> لتدبيلة واحدة أو <code>0</code> لبدون تدبيل):")
                            continue
                        elif data == "set_future_mult":
                            self.awaiting_input = "FUTURE_MTG_MULT"
                            await self.send_admin("✖️ أرسل الآن <b>حجم (مضاعف) التدبيل</b> للإشارات المستقبلية (مثال: <code>1</code> أو <code>2</code> أو <code>3</code>):")
                            continue
                        elif data == "set_future_delay":
                            self.awaiting_input = "FUTURE_DELAY"
                            await self.send_admin("⏱ أرسل تأخير الدخول بالثواني للإشارات المستقبلية (مثال: <code>0.25</code>):")
                            continue
                        elif data.startswith("svc_panel_"):
                            sv = data.replace("svc_panel_", "").upper()
                            if sv in self.svc_enabled:
                                self.selected_service_view = sv
                                self.bot_engine_mode = sv
                                self.awaiting_input = None
                                self._save_bot_state()
                                await self.edit_panel_message(msg_id, sv)
                            continue
                        elif data.startswith("toggle_svc_run_"):
                            sv = data.replace("toggle_svc_run_", "").upper()
                            if sv in self.svc_enabled:
                                self.svc_enabled[sv] = not self.svc_enabled[sv]
                                if self.svc_enabled[sv]:
                                    self.is_running = True
                                    self.bot_engine_mode = sv
                                    self.selected_service_view = sv
                                    if self.limits_enabled and not self.active_trades:
                                        self.capture_start_balance_on_run()
                                    if sv in ("JOCKER1M", "JOCKER15M"):
                                        # التقاط آخر إشارة في القناة فور التفعيل
                                        asyncio.create_task(self.catch_up_channel_services(sv))
                                self._save_bot_state()
                                await self.edit_panel_message(msg_id, sv)
                            continue
                        elif data.startswith("toggle_svc_payout_"):
                            sv = data.replace("toggle_svc_payout_", "").upper()
                            if sv in self.svc_payout_filter_enabled:
                                self.svc_payout_filter_enabled[sv] = not self.svc_payout_filter_enabled[sv]
                                self._save_bot_state()
                                await self.edit_panel_message(msg_id, sv)
                            continue
                        elif data.startswith("set_svc_payout_"):
                            sv = data.replace("set_svc_payout_", "").upper()
                            if sv in self.svc_min_payout:
                                self.awaiting_input = f"SVC_MIN_PAYOUT_{sv}"
                                await self.send_admin(f"📈 أرسل الحد الأدنى لنسبة العائد % لخدمة <b>{SERVICE_TITLES.get(sv, sv)}</b> (مثال: <code>85</code>):")
                                continue
                        elif data.startswith("stats_view_"):
                            sc = data.replace("stats_view_", "")
                            await self.send_admin(self.format_daily_stats_report(force_source=sc))
                            continue
                        elif data.startswith("stats_reset_"):
                            sc = data.replace("stats_reset_", "")
                            self.reset_daily_stats(target_scope=sc)
                            asyncio.create_task(self.tg_api("answerCallbackQuery", {
                                "callback_query_id": cq["id"],
                                "text": f"✅ تم تصفير إحصائيات {sc}!",
                                "show_alert": True
                            }, req_timeout=10.0, retries=1))
                            continue
                        elif data == "chess_flush_scheduled_channel":
                            if not self.locked_candidates:
                                await self.send_admin("ℹ️ لا توجد إشارات شطرنج مجدولة في قائمة الانتظار حاليًا.")
                            else:
                                flushed = 0
                                for c in list(self.locked_candidates):
                                    if not c.get("sent_to_ch"):
                                        c["sent_to_ch"] = True
                                        flushed += 1
                                await self.send_admin(f"✅ تم تأكيد إرسال <code>{flushed}</code> إشارة مجدولة إلى القناة الخاصة.")
                            continue
                        # ------- إعدادات جوكر 15 دقيقة -------
                        elif data == "set_jocker_amount":
                            self.awaiting_input = "JOCKER_BASE_AMOUNT"
                            await self.send_admin("💵 أرسل المبلغ الأساسي لخدمة <b>جوكر 15 دقيقة</b> (مثال: <code>10</code>):")
                            continue
                        elif data == "set_jocker_steps":
                            self.awaiting_input = "JOCKER_MTG_STEPS"
                            await self.send_admin("🔁 أرسل عدد التدبيلات لخدمة <b>جوكر 15 دقيقة</b> (مثال: <code>1</code> لتدبيلة واحدة أو <code>0</code> لبدون تدبيل):")
                            continue
                        elif data == "set_jocker_mult":
                            self.awaiting_input = "JOCKER_MTG_MULT"
                            await self.send_admin("✖️ أرسل حجم (مضاعف) التدبيل لخدمة <b>جوكر 15 دقيقة</b> (مثال: <code>1</code> أو <code>2</code>):")
                            continue
                        elif data == "set_jocker_delay":
                            self.awaiting_input = "JOCKER_DELAY"
                            await self.send_admin("⏱ أرسل تأخير الدخول بالثواني لخدمة <b>جوكر 15 دقيقة</b> (مثال: <code>0.25</code>):")
                            continue
                        elif data == "set_jocker_chat":
                            self.awaiting_input = "JOCKER_CHAT_ID"
                            await self.send_admin(f"📢 القناة الحالية: <code>{self.jocker_chat_id}</code> — أرسل الآيدي الجديد أو وجّه رسالة منها:")
                            continue
                        elif data == "jocker_view_queue":
                            sq = sorted(self.jocker_pending_queue, key=lambda x: x["entry_epoch_utc"])
                            if not sq:
                                await self.send_admin("📋 لا توجد صفقات جوكر 15 دقيقة مجدولة حاليًا.")
                            else:
                                lns = []
                                for idx_j, x_j in enumerate(sq, start=1):
                                    d_lbl = "🟢 CALL" if x_j["direction"] == "call" else "🔴 PUT"
                                    lns.append(f"{idx_j}. <code>{x_j['entry_time_utc3_str']}</code> | <b>{x_j['raw_pair']}</b> (15M) | {d_lbl}")
                                await self.send_admin("📋 <b>صفقات جوكر 15 دقيقة المجدولة:</b>\n" + "\n".join(lns))
                            continue
                        elif data == "toggle_jocker_win_limit":
                            self.toggle_service_win_limit("JOCKER15M")
                            await self.edit_panel_message(msg_id, "JOCKER15M")
                            continue
                        elif data == "set_jocker_win_target":
                            self.awaiting_input = "WIN_TARGET_JOCKER15M"
                            await self.send_admin("🔢 أرسل <b>عدد الصفقات الرابحة المطلوبة</b> لخدمة جوكر 15 دقيقة (مثال: <code>4</code>):")
                            continue
                        # ------- إعدادات جوكر 1 دقيقة -------
                        elif data == "set_jocker1m_amount":
                            self.awaiting_input = "JOCKER1M_BASE_AMOUNT"
                            await self.send_admin("💵 أرسل المبلغ الأساسي لخدمة <b>جوكر 1 دقيقة</b> (مثال: <code>10</code>):")
                            continue
                        elif data == "set_jocker1m_steps":
                            self.awaiting_input = "JOCKER1M_MTG_STEPS"
                            await self.send_admin("🔁 أرسل عدد التدبيلات لخدمة <b>جوكر 1 دقيقة</b> (مثال: <code>0</code> لبدون تدبيل أو <code>1</code> لتدبيلة واحدة):")
                            continue
                        elif data == "set_jocker1m_mult":
                            self.awaiting_input = "JOCKER1M_MTG_MULT"
                            await self.send_admin("✖️ أرسل حجم (مضاعف) التدبيل لخدمة <b>جوكر 1 دقيقة</b> (مثال: <code>1</code> أو <code>2</code>):")
                            continue
                        elif data == "set_jocker1m_delay":
                            self.awaiting_input = "JOCKER1M_DELAY"
                            await self.send_admin("⏱ أرسل تأخير الدخول بالثواني لخدمة <b>جوكر 1 دقيقة</b> (مثال: <code>0.25</code>):")
                            continue
                        elif data == "set_jocker1m_chat":
                            self.awaiting_input = "JOCKER1M_CHAT_ID"
                            await self.send_admin(f"📢 القناة الحالية: <code>{self.jocker1m_chat_id}</code> — أرسل الآيدي الجديد أو وجّه رسالة منها:")
                            continue
                        elif data == "jocker1m_view_queue":
                            sq = sorted(self.jocker1m_pending_queue, key=lambda x: x["entry_epoch_utc"])
                            if not sq:
                                await self.send_admin("📋 لا توجد صفقات جوكر 1 دقيقة مجدولة حاليًا.")
                            else:
                                lns = []
                                for idx_j, x_j in enumerate(sq, start=1):
                                    d_lbl = "🟢 CALL" if x_j["direction"] == "call" else "🔴 PUT"
                                    lns.append(f"{idx_j}. <code>{x_j['entry_time_utc3_str']}</code> | <b>{x_j['raw_pair']}</b> (1M) | {d_lbl}")
                                await self.send_admin("📋 <b>صفقات جوكر 1 دقيقة المجدولة:</b>\n" + "\n".join(lns))
                            continue
                        elif data == "toggle_jocker1m_win_limit":
                            self.toggle_service_win_limit("JOCKER1M")
                            await self.edit_panel_message(msg_id, "JOCKER1M")
                            continue
                        elif data == "set_j1m_concurrent":
                            self.awaiting_input = "J1M_CONCURRENT"
                            await self.send_admin(
                                f"⚡ أرسل <b>عدد عمليات الدخول المتزامنة</b> لجوكر 1 دقيقة من 1 إلى 10 "
                                f"(الحالي: <code>{self.jocker1m_max_concurrent}</code>):\n"
                                "<i>الحد لا يُسقط أي إشارة — إن امتلأ تنتظر الإشارة أجزاءً من الثانية وتدخل في نافذتها.</i>"
                            )
                            continue
                        elif data == "set_jocker1m_win_target":
                            self.awaiting_input = "WIN_TARGET_JOCKER1M"
                            await self.send_admin("🔢 أرسل <b>عدد الصفقات الرابحة المطلوبة</b> لخدمة جوكر 1 دقيقة (مثال: <code>4</code>):")
                            continue
                        # ------- إعدادات الثغرات -------
                        elif data == "set_thugurat_amount":
                            self.awaiting_input = "THUGURAT_BASE_AMOUNT"
                            await self.send_admin("💵 أرسل المبلغ الأساسي لخدمة <b>الثغرات</b> (مثال: <code>10</code>):")
                            continue
                        elif data == "set_thugurat_steps":
                            self.awaiting_input = "THUGURAT_MTG_STEPS"
                            await self.send_admin("🔁 أرسل عدد التدبيلات لخدمة <b>الثغرات</b> (مثال: <code>0</code> لبدون تدبيل أو <code>1</code> لتدبيلة واحدة):")
                            continue
                        elif data == "set_thugurat_mult":
                            self.awaiting_input = "THUGURAT_MTG_MULT"
                            await self.send_admin("✖️ أرسل حجم (مضاعف) التدبيل لخدمة <b>الثغرات</b> (مثال: <code>1</code> أو <code>2</code>):")
                            continue
                        elif data == "set_thugurat_delay":
                            self.awaiting_input = "THUGURAT_DELAY"
                            await self.send_admin("⏱ أرسل تأخير الدخول بالثواني لخدمة <b>الثغرات</b> (مثال: <code>0.5</code>):")
                            continue
                        elif data == "set_thugurat_chat":
                            self.awaiting_input = "THUGURAT_CHAT_ID"
                            await self.send_admin(f"📢 القناة الحالية: <code>{self.thugurat_chat_id}</code> — أرسل الآيدي الجديد أو وجّه رسالة منها:")
                            continue
                        elif data == "thugurat_view_queue":
                            sq = sorted(self.thugurat_pending_queue, key=lambda x: x["entry_epoch_utc"])
                            if not sq:
                                await self.send_admin("📋 لا توجد صفقات ثغرات مجدولة حاليًا.")
                            else:
                                lns = []
                                for idx_t, x_t in enumerate(sq, start=1):
                                    d_lbl = "🟢 CALL" if x_t["direction"] == "call" else "🔴 PUT"
                                    lns.append(f"{idx_t}. <code>{x_t['entry_time_utc3_str']}</code> | <b>{x_t['raw_pair']}</b> ({x_t['duration_label']}) | {d_lbl}")
                                await self.send_admin("📋 <b>صفقات الثغرات المجدولة:</b>\n" + "\n".join(lns))
                            continue
                        elif data == "thugurat_register_buy":
                            self.awaiting_input = "THUGURAT_STICKER_BUY"
                            await self.send_admin(
                                "🟢 <b>تسجيل ملصق الشراء (CALL):</b>\n"
                                "أرسل الآن <b>الملصق الأخضر</b> هنا، أو الأفضل <b>وجّهه من قناة الثغرات</b> ليُربط مُعرّفه بدقة.\n"
                                "<i>يُحفظ مرة واحدة ويُستخدم للتعرف على اتجاه الإشارة.</i>"
                            )
                            continue
                        elif data == "thugurat_register_sell":
                            self.awaiting_input = "THUGURAT_STICKER_SELL"
                            await self.send_admin(
                                "🔴 <b>تسجيل ملصق البيع (PUT):</b>\n"
                                "أرسل الآن <b>الملصق الأحمر</b> هنا، أو الأفضل <b>وجّهه من قناة الثغرات</b> ليُربط مُعرّفه بدقة.\n"
                                "<i>يُحفظ مرة واحدة ويُستخدم للتعرف على اتجاه الإشارة.</i>"
                            )
                            continue
                        elif data == "thugurat_start_monitor":
                            await self.start_thugurat_monitoring()
                            await self.edit_panel_message(msg_id, "THUGURAT")
                            continue
                        elif data == "thugurat_end_session":
                            self.reset_thugurat_session("إنهاء الجلسة يدويًا من الزر")
                            await self.send_admin("⏹ <b>تم إنهاء جلسة الثغرات وتصفير الحالة</b>.", self.build_service_panel_keyboard("THUGURAT"))
                            await self.edit_panel_message(msg_id, "THUGURAT")
                            continue
                        elif data in ("tg_learn_buy", "tg_learn_sell"):
                            direction = "call" if data.endswith("buy") else "put"
                            res = await self.learn_thugurat_sticker(direction)
                            if res == "expired":
                                await self.tg_api("answerCallbackQuery", {
                                    "callback_query_id": cq["id"],
                                    "text": "⌛ انتهت مهلة تحديد الملصق — أعد إرسال الإشارة أو سجّل الملصق من اللوحة.",
                                    "show_alert": True
                                }, req_timeout=10.0, retries=1)
                            continue
                        elif data == "thugurat_clear_stickers":
                            self.reset_thugurat_stickers()
                            await self.send_admin("🗑 <b>تم تصفير ملصقات الثغرات</b> — سيُطلب تحديد أي ملصق جديد بضغطة واحدة.", self.build_service_panel_keyboard("THUGURAT"))
                            await self.edit_panel_message(msg_id, "THUGURAT")
                            continue
                        elif data == "thugurat_reset_session":
                            self.reset_thugurat_session("تصفير يدوي من لوحة الإعدادات")
                            await self.edit_panel_message(msg_id, "THUGURAT")
                            continue
                        elif data == "toggle_thugurat_win_limit":
                            self.toggle_service_win_limit("THUGURAT")
                            await self.edit_panel_message(msg_id, "THUGURAT")
                            continue
                        elif data == "set_thugurat_win_target":
                            self.awaiting_input = "WIN_TARGET_THUGURAT"
                            await self.send_admin("🔢 أرسل <b>عدد الصفقات الرابحة المطلوبة</b> لخدمة الثغرات (مثال: <code>4</code>):")
                            continue
                        elif data == "toggle_entry_retry":
                            self.entry_retry_enabled = not self.entry_retry_enabled
                            self._save_bot_state()
                            self.diag("RETRY", f"إعادة المحاولة عند فشل الدخول: {'🟢 مفعّلة' if self.entry_retry_enabled else '🔴 متوقفة'}")
                            await self.edit_panel_message(msg_id, self.selected_service_view or "FUTURE")
                            continue
                        elif data == "set_future_channel":
                            self.awaiting_input = "FUTURE_CHANNEL_ID"
                            await self.send_admin(f"📢 القناة الحالية: <code>{self.future_channel_id}</code> — أرسل الآيدي الجديد أو وجّه رسالة منها:")
                            continue
                        elif data == "cmd_start":
                            self.is_running = True
                            self.awaiting_input = None
                            if self.limits_enabled:
                                self.capture_start_balance_on_run()
                            log("CTRL", f"تم تشغيل البوت [{self.bot_engine_mode}] من لوحة الإدارة ▶️")
                            # التقاط آخر رسالة عند التشغيل لخدمتي جوكر
                            asyncio.create_task(self.catch_up_channel_services())
                        elif data == "cmd_stop":
                            self.is_running = False
                            self.awaiting_input = None
                            self.limit_start_balance = None
                            self.full_reset_to_scanning("إيقاف من لوحة الإدارة")
                            log("CTRL", "تم إيقاف البوت من لوحة الإدارة ⏹")
                        elif data == "cmd_status":
                            self.awaiting_input = None
                        elif data == "toggle_strict_chess":
                            self.strict_chess_enabled = not self.strict_chess_enabled
                            self._save_bot_state()
                            log("STRICT_CHESS", f"حالة الشطرنج الشديد: {'مفعّل 🟢' if self.strict_chess_enabled else 'متوقف 🔴'}")
                        elif data == "toggle_sixth_candle":
                            self.sixth_candle_enabled = not self.sixth_candle_enabled
                            self._save_bot_state()
                            log("SIXTH_CANDLE", f"حالة الشمعة السادسة: {'مفعّل 🟢 (6 شموع)' if self.sixth_candle_enabled else 'متوقف 🔴 (5 شموع)'}")
                        elif data == "toggle_limits_master":
                            self.limits_enabled = not self.limits_enabled
                            if self.limits_enabled and self.is_running:
                                self.capture_start_balance_on_run()
                            elif not self.limits_enabled:
                                self.limit_start_balance = None
                            self._save_bot_state()
                            log("LIMITS", f"حالة الحدود (ربح/خسارة): {'مفعّل 🟢' if self.limits_enabled else 'متوقف 🔴'}")
                        elif data == "menu_limits":
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": self.format_limits_menu_text(),
                                "parse_mode": "HTML",
                                "reply_markup": self.build_limits_keyboard()
                            })
                            continue
                        elif data == "limits_toggle_enable":
                            self.limits_enabled = not self.limits_enabled
                            if self.limits_enabled and self.is_running:
                                self.capture_start_balance_on_run()
                            elif not self.limits_enabled:
                                self.limit_start_balance = None
                            self._save_bot_state()
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": self.format_limits_menu_text(),
                                "parse_mode": "HTML",
                                "reply_markup": self.build_limits_keyboard()
                            })
                            continue
                        elif data == "limits_reset_base":
                            self.capture_start_balance_on_run()
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": self.format_limits_menu_text(),
                                "parse_mode": "HTML",
                                "reply_markup": self.build_limits_keyboard()
                            })
                            continue
                        elif data == "set_profit_limit":
                            self.awaiting_input = "PROFIT_LIMIT"
                            await self.send_admin(
                                "📈 أرسل الآن <b>حد الربح بالدولار</b> (مثال: <code>50</code>؛ أو <code>0</code> لتعطيله):"
                            )
                            continue
                        elif data == "set_loss_limit":
                            self.awaiting_input = "LOSS_LIMIT"
                            await self.send_admin(
                                "📉 أرسل الآن <b>حد الخسارة بالدولار</b> (مثال: <code>50</code>؛ أو <code>0</code> لتعطيله):"
                            )
                            continue
                        elif data == "menu_boost":
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": self.format_boost_menu_text(),
                                "parse_mode": "HTML",
                                "reply_markup": self.build_boost_keyboard()
                            })
                            continue
                        elif data == "boost_toggle_enable":
                            self.boost_enabled = not self.boost_enabled
                            if self.boost_enabled and self.account_balance is not None and self.peak_balance is None:
                                self.peak_balance = float(self.account_balance)
                            if not self.boost_enabled:
                                self.reset_boost_state(reset_peak=False)
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": self.format_boost_menu_text(),
                                "parse_mode": "HTML",
                                "reply_markup": self.build_boost_keyboard()
                            })
                            continue
                        elif data == "boost_toggle_mode":
                            self.boost_mode = "TRADES" if self.boost_mode == "CAPITAL" else "CAPITAL"
                            if self.boost_mode == "CAPITAL" and self.account_balance is not None and self.peak_balance is None:
                                self.peak_balance = float(self.account_balance)
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": self.format_boost_menu_text(),
                                "parse_mode": "HTML",
                                "reply_markup": self.build_boost_keyboard()
                            })
                            continue
                        elif data == "boost_reset_now":
                            self.reset_boost_state(reset_peak=True)
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": self.format_boost_menu_text(),
                                "parse_mode": "HTML",
                                "reply_markup": self.build_boost_keyboard()
                            })
                            continue
                        elif data == "set_boost_wins":
                            self.awaiting_input = "BOOST_WINS"
                            await self.send_admin(
                                "🏆 أرسل الآن <b>عدد الصفقات الناجحة المطلوبة</b> في وضع التعزيز قبل العودة للمبلغ الأساسي (مثال: <code>5</code>):"
                            )
                            continue
                        elif data == "toggle_indicators_master":
                            self.indicators_enabled = not self.indicators_enabled
                            log("IND_MASTER", f"حالة المؤشرات والفلاتر: {'مفعّل 🟢' if self.indicators_enabled else 'متوقف 🔴'}")
                        elif data == "menu_indicators":
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": self.format_indicators_menu_text(),
                                "parse_mode": "HTML",
                                "reply_markup": self.build_indicators_keyboard()
                            })
                            continue
                        elif data.startswith("ind_toggle_"):
                            target = data.replace("ind_toggle_", "")
                            if target == "master":
                                self.indicators_enabled = not self.indicators_enabled
                            elif target == "bb":
                                self.ind_bb_enabled = not self.ind_bb_enabled
                            elif target == "rsi":
                                self.ind_rsi_enabled = not self.ind_rsi_enabled
                            elif target == "wick":
                                self.ind_wick_enabled = not self.ind_wick_enabled
                            elif target == "stoch":
                                self.ind_stoch_enabled = not self.ind_stoch_enabled
                            elif target == "atr":
                                self.ind_atr_enabled = not self.ind_atr_enabled

                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": self.format_indicators_menu_text(),
                                "parse_mode": "HTML",
                                "reply_markup": self.build_indicators_keyboard()
                            })
                            continue
                        elif data == "ind_set_bb":
                            self.awaiting_input = "IND_BB_ZONE"
                            await self.send_admin(
                                "📈 <b>ضبط حساسية البولينجر باند (من 50% إلى 100%):</b>\n"
                                "• <code>70</code> = متوسط ومتوازن (موصى به)\n"
                                "• <code>90</code> = صارم (عند ملامسة الخط الخارجي تمامًا)\n"
                                "أرسل الآن النسبة المطلوبة:"
                            )
                            continue
                        elif data == "ind_set_rsi":
                            self.awaiting_input = "IND_RSI_LEVELS"
                            await self.send_admin(
                                "📉 <b>ضبط مستويات مؤشر RSI (الشراء / البيع):</b>\n"
                                "أرسل الرقمين مفصولين بمسافة أو شرطة (مثال: <code>38 62</code> للمتوسط، أو <code>30 70</code> للصارم):"
                            )
                            continue
                        elif data == "toggle_fast_mode":
                            self.fast_mode = not self.fast_mode
                            log("FAST_MODE", f"حالة الوضع السريع: {'مفعّل 🟢' if self.fast_mode else 'متوقف 🔴'}")
                        elif data == "toggle_martingale":
                            self.martingale_enabled = not self.martingale_enabled
                            if not self.martingale_enabled:
                                self.global_step_index = 0
                                self.pending_martingale_steps.clear()
                            log("MTG_TOGGLE", f"حالة التدبيل: {'مفعّل 🟢' if self.martingale_enabled else 'متوقف 🔴'}")
                        elif data == "set_dual_pairs":
                            self.awaiting_input = "DUAL_PAIRS"
                            await self.send_admin(
                                "👯 <b>ضبط عدد العملات الممسوكة (المزدوج):</b>\n"
                                "أرسل الآن عدد العملات التي يمسكها البوت لمراقبتها معًا قبل إغلاق الدقيقة (مثال: <code>3</code>):"
                            )
                            continue
                        elif data == "set_concurrent_trades":
                            self.awaiting_input = "CONCURRENT_TRADES"
                            await self.send_admin(
                                f"🎯 <b>ضبط عدد الصفقات المتزامنة:</b>\n"
                                f"أرسل الآن عدد الصفقات التي يدخلها البوت في نفس الوقت من بين العملات الممسوكة "
                                f"(يلزم أن يكون الرقم <b>أقل أو يساوي {self.max_locked_pairs}</b>):"
                            )
                            continue
                        elif data == "toggle_account_mode":
                            if self.is_demo_mode:
                                acc = self.get_active_account()
                                safe_acc_name = html.escape(acc["name"])
                                if not acc.get("has_dedicated_live"):
                                    await self.tg_api("editMessageText", {
                                        "chat_id": ADMIN_CHAT_ID,
                                        "message_id": msg_id,
                                        "text": (
                                            f"⚠️ <b>تنبيه: الحساب الحقيقي غير مضبوط بعد!</b>\n"
                                            f"━━━━━━━━━━━━━━━━━━━━\n"
                                            f"👤 <b>الحساب:</b> {safe_acc_name} (<code>{acc['uid']}</code>)\n\n"
                                            f"لأن جلسة الحساب الحقيقي منفصلة عن الديمو، يرجى أولاً إضافة متغير <code>PO_LIVE_AUTH_FRAME</code> في Render أو الضغط على <b>🔥 تحديث جلسة الحقيقي</b> وإرسال رمز جلسة الحقيقي (<code>isDemo:0</code>)."
                                        ),
                                        "parse_mode": "HTML",
                                        "reply_markup": {
                                            "inline_keyboard": [
                                                [{"text": "🔥 تحديث جلسة الحقيقي الآن", "callback_data": "set_live_auth"}],
                                                [{"text": "🔙 رجوع للقائمة الرئيسية", "callback_data": "cmd_status"}]
                                            ]
                                        }
                                    })
                                    continue

                                await self.tg_api("editMessageText", {
                                    "chat_id": ADMIN_CHAT_ID,
                                    "message_id": msg_id,
                                    "text": (
                                        f"⚠️ <b>تنبيه أمان — التحويل للحساب الحقيقي (Live)</b>\n"
                                        f"━━━━━━━━━━━━━━━━━━━━\n"
                                        f"👤 <b>الحساب:</b> {safe_acc_name} (<code>{acc['uid']}</code>)\n"
                                        f"💵 <b>المبلغ الأساسي الحالي:</b> <code>${self.get_current_entry_base():g}</code>\n\n"
                                        f"هل أنت متأكد من تفعيل التداول على <b>الحساب الحقيقي</b>؟"
                                    ),
                                    "parse_mode": "HTML",
                                    "reply_markup": {
                                        "inline_keyboard": [
                                            [{"text": "🔥 نعم، تفعيل الحساب الحقيقي (Live)", "callback_data": "confirm_live_mode"}],
                                            [{"text": "❌ إلغاء والبقاء على التجريبي", "callback_data": "cmd_status"}]
                                        ]
                                    }
                                })
                                continue
                            else:
                                self.is_demo_mode = True
                                self.account_balance = None
                                self.limit_start_balance = None
                                self.reset_boost_state(reset_peak=True)
                                self._sync_active_auth_frame()
                                self._save_accounts_storage()
                                self.full_reset_to_scanning("التحويل إلى الحساب التجريبي")
                                log("ACC_MODE", "تم التحويل إلى الحساب التجريبي (Demo) 🧪")
                                if self.ws:
                                    await self.ws.close()
                        elif data == "confirm_live_mode":
                            self.is_demo_mode = False
                            self.account_balance = None
                            self.limit_start_balance = None
                            self.reset_boost_state(reset_peak=True)
                            self._sync_active_auth_frame()
                            self._save_accounts_storage()
                            self.full_reset_to_scanning("التحويل إلى الحساب الحقيقي")
                            log("ACC_MODE", "🔥 تم التحويل إلى الحساب الحقيقي (Live)")
                            if self.ws:
                                await self.ws.close()
                        elif data == "menu_accounts":
                            acc = self.get_active_account()
                            safe_acc_name = html.escape(acc["name"])
                            live_st = "مضبوطة ✅" if acc.get("has_dedicated_live") else "غير مضبوطة ⚠️"
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": (
                                    f"👤 <b>إدارة حسابات Pocket Option</b>\n"
                                    f"━━━━━━━━━━━━━━━━━━━━\n"
                                    f"🔹 <b>الحساب النشط:</b> {safe_acc_name} (<code>{acc['uid']}</code>)\n"
                                    f"🧪 <b>جلسة الديمو:</b> مضبوطة ✅\n"
                                    f"💵 <b>جلسة الحقيقي:</b> {live_st}\n"
                                    f"🔹 <b>الحسابات المحفوظة:</b> <code>{len(self.accounts)}</code>"
                                ),
                                "parse_mode": "HTML",
                                "reply_markup": self.build_accounts_keyboard()
                            })
                            continue
                        elif data == "set_demo_auth":
                            self.awaiting_input = "SET_DEMO_AUTH"
                            acc = self.get_active_account()
                            safe_acc_name = html.escape(acc["name"])
                            await self.send_admin(
                                f'🧪 أرسل الآن كود جلسة <b>الديمو (Demo)</b> للحساب <b>{safe_acc_name}</b>:\n'
                                f'<code>42["auth",{"session":"...","isDemo":1,...}]</code>'
                            )
                            continue
                        elif data == "set_live_auth":
                            self.awaiting_input = "SET_LIVE_AUTH"
                            acc = self.get_active_account()
                            safe_acc_name = html.escape(acc["name"])
                            await self.send_admin(
                                f'🔥 أرسل الآن كود جلسة <b>الحقيقي (Live)</b> للحساب <b>{safe_acc_name}</b>:\n'
                                f'<code>42["auth",{"session":"...","isDemo":0,...}]</code>'
                            )
                            continue
                        elif data.startswith("select_acc_"):
                            try:
                                idx = int(data.replace("select_acc_", ""))
                                if 0 <= idx < len(self.accounts):
                                    self.active_account_idx = idx
                                    self.account_balance = None
                                    self.limit_start_balance = None
                                    self.reset_boost_state(reset_peak=True)
                                    self._sync_active_auth_frame()
                                    self._save_accounts_storage()
                                    self.full_reset_to_scanning("تغيير الحساب النشط")
                                    acc = self.get_active_account()
                                    log("ACC_SWITCH", f"تم التبديل إلى الحساب: {acc['name']} ({acc['uid']})")
                                    if self.ws:
                                        await self.ws.close()
                            except ValueError:
                                pass
                        elif data == "add_account_start":
                            self.awaiting_input = "ADD_ACC_NAME"
                            await self.send_admin(
                                "👤 <b>إضافة حساب جديد — الخطوة 1 من 3:</b>\n"
                                "أرسل الآن <b>اسمًا مميزًا</b> لهذا الحساب (مثال: <code>حسابي الرئيسي</code>):"
                            )
                            continue
                        elif data == "add_acc_skip_live":
                            parsed = parse_auth_frame(self.temp_new_acc_demo_frame)
                            if parsed is not None:
                                uid = str(parsed.get("uid", "Unknown"))
                                sess = str(parsed.get("session", ""))
                                new_acc = self.register_captured_account(self.temp_new_acc_name, uid, sess, "")
                                self.awaiting_input = None
                                self.full_reset_to_scanning("إضافة حساب جديد (ديمو)")
                                await self.send_admin(
                                    f"✅ <b>تم حفظ الحساب (Demo) بنجاح!</b>\n"
                                    f"👤 <b>الاسم:</b> {html.escape(new_acc['name'])} | 🆔 <code>{uid}</code>",
                                    self.build_main_keyboard()
                                )
                                if self.ws:
                                    await self.ws.close()
                            continue
                        elif data == "menu_delete_account":
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": "🗑️ <b>اختر الحساب الذي تريد حذفه:</b>",
                                "parse_mode": "HTML",
                                "reply_markup": self.build_delete_accounts_keyboard()
                            })
                            continue
                        elif data.startswith("del_acc_"):
                            try:
                                idx = int(data.replace("del_acc_", ""))
                                if len(self.accounts) <= 1:
                                    await self.send_admin("⚠️ لا يمكن حذف الحساب الوحيد المتبقي. أضف حسابًا آخر أولاً ثم احذف هذا الحساب.")
                                elif 0 <= idx < len(self.accounts):
                                    removed = self.accounts.pop(idx)
                                    if self.active_account_idx >= len(self.accounts):
                                        self.active_account_idx = 0
                                    self.account_balance = None
                                    self.limit_start_balance = None
                                    self.reset_boost_state(reset_peak=True)
                                    self._sync_active_auth_frame()
                                    self._save_accounts_storage()
                                    self.full_reset_to_scanning("حذف حساب")
                                    log("ACC_DEL", f"تم حذف الحساب: {removed['name']} ({removed['uid']})")
                                    if self.ws:
                                        await self.ws.close()
                            except ValueError:
                                pass
                            acc = self.get_active_account()
                            safe_acc_name = html.escape(acc["name"])
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": (
                                    f"👤 <b>إدارة حسابات Pocket Option</b>\n"
                                    f"━━━━━━━━━━━━━━━━━━━━\n"
                                    f"🔹 <b>الحساب النشط حاليًا:</b> {safe_acc_name} (<code>{acc['uid']}</code>)\n"
                                    f"🔹 <b>عدد الحسابات المحفوظة:</b> <code>{len(self.accounts)}</code>"
                                ),
                                "parse_mode": "HTML",
                                "reply_markup": self.build_accounts_keyboard()
                            })
                            continue
                        elif data == "toggle_boost":
                            self.boost_enabled = not self.boost_enabled
                            if self.boost_enabled and self.account_balance is not None and self.peak_balance is None:
                                self.peak_balance = float(self.account_balance)
                            if not self.boost_enabled:
                                self.reset_boost_state(reset_peak=False)
                            log("BOOST", f"حالة وضع التعزيز: {'مفعّل 🟢' if self.boost_enabled else 'متوقف 🔴'}")
                        elif data == "toggle_cont":
                            self.continuation_enabled = not self.continuation_enabled
                            log("CONT", f"حالة مواصلة النموذج: {'مفعّل 🟢' if self.continuation_enabled else 'متوقف 🔴'}")
                        elif data == "stats_preview":
                            await self.send_admin(self.format_daily_stats_report())
                            continue
                        elif data == "stats_publish":
                            report = self.format_daily_stats_report()
                            await self.send_channel(report)
                            await self.send_admin("✅ تم نشر تقرير الإحصائيات اليومية في القناة بنجاح!")
                            continue
                        elif data == "menu_scope":
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": "🔭 <b>اختر مستوى ونطاق المسح المطلوب:</b>",
                                "parse_mode": "HTML",
                                "reply_markup": self.build_scope_keyboard()
                            })
                            continue
                        elif data.startswith("scope_"):
                            self.scan_scope = data.replace("scope_", "")
                            log("SCOPE", f"تم تغيير مستوى المسح إلى: {self.get_scope_label()}")
                            if self.mode in ("SCANNING", "LOCKED"):
                                self.switch_pair_keep_global("تغيير مستوى المسح")
                        elif data == "set_amount":
                            self.awaiting_input = "BASE_AMOUNT"
                            await self.send_admin("💵 أرسل الآن <b>المبلغ الأساسي</b> للصفقة (مثال: <code>10</code>):")
                            continue
                        elif data == "set_boost_inc":
                            self.awaiting_input = "BOOST_INC"
                            await self.send_admin(
                                "🛡️ أرسل الآن <b>مقدار الزيادة الواحدة في التعزيز</b> التي تُضاف على المبلغ الأساسي للصفقات الجديدة عند الخسارة "
                                "(مثال: <code>2</code> أو <code>10</code>):"
                            )
                            continue
                        elif data == "set_global_steps":
                            self.awaiting_input = "GLOBAL_STEPS"
                            await self.send_admin("🌐 أرسل الآن <b>عدد التدبيلات العام</b> الإجمالي (مثال: <code>6</code>):")
                            continue
                        elif data == "set_pair_steps":
                            self.awaiting_input = "PAIR_STEPS"
                            await self.send_admin("🏛 أرسل الآن <b>عدد التدبيلات على مستوى الزوج الواحد</b> (مثال: <code>4</code>):")
                            continue
                        elif data == "set_payout":
                            self.awaiting_input = "PAYOUT"
                            await self.send_admin("📈 أرسل الآن <b>الحد الأدنى لنسبة العائد %</b> (مثال: <code>90</code>):")
                            continue
                        elif data == "set_lead":
                            self.awaiting_input = "LEAD_TIME"
                            await self.send_admin("⏱ أرسل الآن <b>الفحص والدخول قبل الإغلاق بأجزاء الثانية</b> (مثال: <code>0.1</code>):")
                            continue

                        await self.tg_api("editMessageText", {
                            "chat_id": ADMIN_CHAT_ID,
                            "message_id": msg_id,
                            "text": self.format_dashboard_text(),
                            "parse_mode": "HTML",
                            "reply_markup": self.build_main_keyboard()
                        })

                    elif "message" in update:
                        msg = update["message"]
                        chat_id = str(msg["chat"]["id"])
                        text = (msg.get("text") or msg.get("caption") or "").strip()

                        fwd_chat = msg.get("forward_from_chat")

                        if chat_id != str(ADMIN_CHAT_ID):
                            continue

                        # تسجيل ملصقات الثغرات (ستيكر) من الأدمن — قبل أي معالجة أخرى (يدعم الملصق الموجّه)
                        if msg.get("sticker") and self.awaiting_input in ("THUGURAT_STICKER_BUY", "THUGURAT_STICKER_SELL"):
                            await self.register_thugurat_sticker(msg, self.awaiting_input.endswith("BUY"))
                            continue

                        if fwd_chat and fwd_chat.get("type") == "channel":
                            if self.bot_engine_mode == "FUTURE" and text and re.search(r'\d{1,2}:\d{2}\s+(?:\d{1,2}M|M\d{1,2})', text, re.IGNORECASE):
                                await self.ingest_future_signals_text(text)
                                continue
                            ch_id = fwd_chat.get("id")
                            ch_title = html.escape(fwd_chat.get("title", "القناة"))
                            ch_id_str = str(ch_id)
                            handled_ch = True
                            if self.awaiting_input == "JOCKER15M_CHAT_ID_PICK":
                                self.jocker_chat_id = ch_id_str
                            elif self.awaiting_input == "JOCKER1M_CHAT_ID_PICK":
                                self.jocker1m_chat_id = ch_id_str
                            elif self.awaiting_input == "THUGURAT_CHAT_ID_PICK":
                                self.thugurat_chat_id = ch_id_str
                            elif self.awaiting_input == "FUTURE_CHANNEL_ID_PICK":
                                self.future_channel_id = ch_id_str
                            else:
                                handled_ch = False
                            if handled_ch:
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(
                                    f"✅ <b>تم اعتماد القناة بنجاح:</b>\n"
                                    f"📢 <b>القناة:</b> {ch_title}\n"
                                    f"🔢 <b>الآيدي:</b> <code>{ch_id_str}</code>",
                                    self.build_main_keyboard()
                                )
                            else:
                                await self.send_admin(
                                    f"🆔 <b>تم استخراج آيدي القناة:</b>\n"
                                    f"📢 <b>القناة:</b> {ch_title}\n"
                                    f"🔢 <b>الآيدي:</b> <code>{ch_id_str}</code>"
                                )
                            continue

                        if not text:
                            continue

                        if text in ("/start", "/menu", "القائمة"):
                            self.awaiting_input = None
                            await self.send_admin(self.format_dashboard_text(), self.build_main_keyboard())
                            continue

                        if text in ("/stats", "الاحصائيات", "الإحصائيات"):
                            await self.send_admin(self.format_daily_stats_report())
                            continue

                        if text in ("/reset_stats", "تصفير الاحصائيات", "تصفير الإحصائيات"):
                            self.reset_daily_stats()
                            await self.send_admin(
                                "🗑️ <b>تم تصفير الإحصائيات وعائد التداول بنجاح!</b>",
                                self.build_main_keyboard()
                            )
                            continue

                        if text in ("/reset_boost", "تصفير التعزيز"):
                            self.reset_boost_state(reset_peak=True)
                            await self.send_admin(
                                f"✅ تم تصفير التعزيز وإعادة المبلغ الأساسي إلى <b>${self.get_current_entry_base():g}</b>.",
                                self.build_main_keyboard()
                            )
                            continue

                        # معالجة مدخلات إعدادات قناة الإشارات
                        if self.awaiting_input == "JOCKER_ANALYZE_START":
                            if self._parse_dmy_date(text):
                                self.jocker_range_start_str = text.strip()
                                self.awaiting_input = "JOCKER_ANALYZE_END"
                                await self.send_admin(
                                    f"✅ تاريخ البداية: <code>{self.jocker_range_start_str}</code>\n"
                                    f"📅 أرسل الآن <b>تاريخ النهاية</b> (مثال: <code>5/12/2026</code>):"
                                )
                            else:
                                await self.send_admin("⚠️ صيغة التاريخ غير صحيحة. أرسل مثل: <code>1/11/2026</code>")
                            continue
                        elif self.awaiting_input == "JOCKER_ANALYZE_END":
                            if self._parse_dmy_date(text):
                                self.jocker_range_end_str = text.strip()
                                self.awaiting_input = None
                                await self.send_admin("⏳ جاري فحص سجل قناة Jocker15M وحساب الربح والخسارة اليومي والإجمالي...")
                                j_rep = await self.analyze_jocker15m_channel_period(self.jocker_range_start_str, self.jocker_range_end_str)
                                await self.send_admin(j_rep, self.build_main_keyboard())
                            else:
                                await self.send_admin("⚠️ صيغة التاريخ غير صحيحة. أرسل مثل: <code>5/12/2026</code>")
                            continue
                        elif self.awaiting_input == "FUTURE_ANALYZE_START":
                            if self._parse_dmy_date(text):
                                self.future_range_start_str = text.strip()
                                self.awaiting_input = "FUTURE_ANALYZE_END"
                                await self.send_admin(
                                    f"✅ تاريخ البداية: <code>{self.future_range_start_str}</code>\n"
                                    f"📅 أرسل الآن <b>تاريخ النهاية</b> (مثال: <code>5/12/2026</code>):"
                                )
                            else:
                                await self.send_admin("⚠️ صيغة التاريخ غير صحيحة. أرسل مثل: <code>1/11/2026</code>")
                            continue
                        elif self.awaiting_input == "FUTURE_ANALYZE_END":
                            if self._parse_dmy_date(text):
                                self.future_range_end_str = text.strip()
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin("⏳ جاري فحص رسائل القناة وفرز الصفقات والنتائج وإرسالها مجدولة حسب الوقت...")
                                rep_txt = await self.analyze_future_channel_period(self.future_range_start_str, self.future_range_end_str)
                                await self.send_admin(rep_txt, self.build_main_keyboard())
                                if self.last_future_analyzed_trades:
                                    chunks = self.format_sorted_future_schedule_chunks()
                                    for ch_txt in chunks:
                                        await self.send_admin(ch_txt)
                                        if CHANNEL_ID and "ضع_" not in str(CHANNEL_ID):
                                            await self.send_channel(ch_txt)
                            else:
                                await self.send_admin("⚠️ صيغة التاريخ غير صحيحة. أرسل مثل: <code>5/12/2026</code>")
                            continue
                        elif self.awaiting_input == "FUTURE_BATCH_INPUT":
                            await self.ingest_future_signals_text(text)
                            continue
                        elif self.awaiting_input in ("WIN_TARGET_FUTURE", "FUTURE_WIN_TARGET"):
                            try:
                                wt = int(text.strip())
                                if 1 <= wt <= 200:
                                    self.future_win_target_total = wt
                                    self.future_win_remaining = wt
                                    self.future_win_limit_enabled = True
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(
                                        f"✅ تم تفعيل <b>حد الصفقات الرابحة للمستقبلية</b> بـ <b>{wt}</b> صفقات (المتبقي الآن: <b>{wt}</b>).",
                                        self.build_service_panel_keyboard("FUTURE")
                                    )
                                else:
                                    await self.send_admin("⚠️ أدخل رقمًا بين 1 و 200 (مثال: <code>4</code>):")
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>4</code>):")
                        elif self.awaiting_input == "FUTURE_BASE_AMOUNT":
                            try:
                                val = float(text.replace("$", ""))
                                if val >= 1:
                                    self.future_base_amount = val
                                    if self.selected_service_view == "FUTURE":
                                        self.effective_base_amount = (val + self.boost_increment) if self.in_boost_recovery else val
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    f_lad = " ⬅️ ".join(f"${x}" for x in self.get_trade_ladder(source="FUTURE"))
                                    await self.send_admin(
                                        f"✅ تم ضبط <b>المبلغ الأساسي للإشارات المستقبلية</b> إلى <b>${val:g}</b>.\n"
                                        f"🔁 سلم التدبيل: <code>{f_lad}</code>",
                                        self.build_main_keyboard()
                                    )
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>10</code>):")
                        elif self.awaiting_input == "FUTURE_MTG_STEPS":
                            try:
                                st = int(text)
                                if 0 <= st <= 10:
                                    self.future_mtg_steps = st
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    f_lad = " ⬅️ ".join(f"${x}" for x in self.get_trade_ladder(source="FUTURE"))
                                    await self.send_admin(
                                        f"✅ تم ضبط <b>عدد التدبيلات للإشارات المستقبلية</b> إلى <b>{st}</b>.\n"
                                        f"🔁 السلم: <code>{f_lad}</code>",
                                        self.build_main_keyboard()
                                    )
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>1</code>):")
                        elif self.awaiting_input == "FUTURE_MTG_MULT":
                            try:
                                clean_m = text.lower().replace("×", "").replace("x", "").strip()
                                mult_val = float(clean_m)
                                if 0.5 <= mult_val <= 10.0:
                                    self.future_mtg_multiplier = mult_val
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    f_lad = " ⬅️ ".join(f"${x}" for x in self.get_trade_ladder(source="FUTURE"))
                                    await self.send_admin(
                                        f"✅ تم ضبط <b>حجم التدبيل للإشارات المستقبلية</b> إلى <b>×{mult_val:g}</b>.\n"
                                        f"🔁 السلم: <code>{f_lad}</code>",
                                        self.build_main_keyboard()
                                    )
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>1</code> أو <code>2</code>):")
                        elif self.awaiting_input == "FUTURE_DELAY":
                            try:
                                dl_v = float(text)
                                if 0.0 <= dl_v <= 2.0:
                                    self.future_entry_delay = dl_v
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(f"✅ تم ضبط تأخير الدخول للإشارات المستقبلية إلى <b>+{dl_v:g}ث</b>.", self.build_main_keyboard())
                            except ValueError:
                                pass

                        # السماح باللصق أو التوجيه المباشر لقوائم الإشارات المستقبلية عندما يكون الوضع النشط FUTURE
                        if self.bot_engine_mode == "FUTURE" and self.awaiting_input is None and re.search(r'\d{1,2}:\d{2}\s+(?:\d{1,2}M|M\d{1,2})', text, re.IGNORECASE):
                            await self.ingest_future_signals_text(text)
                            continue

                        if self.awaiting_input and self.awaiting_input.startswith("SVC_MIN_PAYOUT_"):
                            sv_k = self.awaiting_input.replace("SVC_MIN_PAYOUT_", "")
                            try:
                                pv = int(float(text.replace("%", "")))
                                if 50 <= pv <= 100 and sv_k in self.svc_min_payout:
                                    self.svc_min_payout[sv_k] = pv
                                    self.svc_payout_filter_enabled[sv_k] = True
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(f"✅ تم ضبط شرط نسبة الزوج لخدمة <b>{sv_k}</b> إلى <b>≥ {pv}%</b> وتفعيله.", self.build_main_keyboard())
                            except ValueError:
                                pass
                        elif self.awaiting_input == "JOCKER_BASE_AMOUNT":
                            try:
                                val = float(text.replace("$", ""))
                                if val >= 1:
                                    self.jocker_base_amount = val
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(f"✅ تم ضبط المبلغ الأساسي لـ <b>Jocker15M</b> إلى <b>${val:g}</b>.", self.build_main_keyboard())
                            except ValueError:
                                pass
                        elif self.awaiting_input == "JOCKER_MTG_STEPS":
                            try:
                                st = int(text)
                                if 0 <= st <= 10:
                                    self.jocker_mtg_steps = st
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(f"✅ تم ضبط تدبيلات <b>Jocker15M</b> إلى <b>{st}</b>.", self.build_main_keyboard())
                            except ValueError:
                                pass
                        elif self.awaiting_input == "JOCKER_MTG_MULT":
                            try:
                                mv = float(text.lower().replace("×", "").replace("x", "").strip())
                                if 0.5 <= mv <= 10.0:
                                    self.jocker_mtg_multiplier = mv
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(f"✅ تم ضبط حجم تدبيل <b>Jocker15M</b> إلى <b>×{mv:g}</b>.", self.build_main_keyboard())
                            except ValueError:
                                pass
                        elif self.awaiting_input == "JOCKER_DELAY":
                            try:
                                dv = float(text)
                                if 0.0 <= dv <= 2.0:
                                    self.jocker_entry_delay = dv
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(f"✅ تم ضبط تأخير <b>Jocker15M</b> إلى <b>+{dv:g}ث</b>.", self.build_main_keyboard())
                            except ValueError:
                                pass
                        elif self.awaiting_input == "JOCKER_CHAT_ID":
                            self.jocker_chat_id = text.strip()
                            self._save_bot_state()
                            self.awaiting_input = None
                            await self.send_admin(f"✅ تم تحديث قناة Jocker15M إلى <code>{self.jocker_chat_id}</code>.", self.build_main_keyboard())
                        elif self.svc_enabled.get("JOCKER15M", False) and self.awaiting_input is None and "JOKER" in text.upper() and ("CALL" in text.upper() or "PUT" in text.upper()):
                            j_parsed = parse_jocker15m_signal(text, datetime.now(tz=TZ_UTC3))
                            if j_parsed and j_parsed["entry_epoch_utc"] >= (time.time() - 5.0):
                                if self.enqueue_service_signal("JOCKER15M", j_parsed, source="paste"):
                                    await self.send_admin(f"🃏 نُشرت بطاقة <b>Jocker15M</b> ({j_parsed['raw_pair']} 15M) وجُدولت الساعة <code>{j_parsed['entry_time_utc3_str']}</code>.")
                            else:
                                await self.send_admin("⚠️ لم أتعرف على إشارة 15M في هذا النص (أو انتهى وقتها).")
                            continue

                        if self.awaiting_input == "JOCKER1M_BASE_AMOUNT":
                            try:
                                val = float(text.replace("$", ""))
                                if val >= 1:
                                    self.jocker1m_base_amount = val
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    lad = " ⬅️ ".join(f"${x}" for x in self.get_trade_ladder(source="JOCKER1M"))
                                    await self.send_admin(f"✅ المبلغ الأساسي لجوكر 1 دقيقة: <b>${val:g}</b>\n🔁 السلم: <code>{lad}</code>", self.build_service_panel_keyboard("JOCKER1M"))
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>10</code>):")

                        elif self.awaiting_input == "JOCKER1M_MTG_STEPS":
                            try:
                                st = int(text)
                                if 0 <= st <= 10:
                                    self.jocker1m_mtg_steps = st
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    lad = " ⬅️ ".join(f"${x}" for x in self.get_trade_ladder(source="JOCKER1M"))
                                    await self.send_admin(f"✅ تدبيلات جوكر 1 دقيقة: <b>{st}</b>\n🔁 السلم: <code>{lad}</code>", self.build_service_panel_keyboard("JOCKER1M"))
                                else:
                                    await self.send_admin("⚠️ أدخل رقمًا بين 0 و 10:")
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>0</code>):")

                        elif self.awaiting_input == "JOCKER1M_MTG_MULT":
                            try:
                                mv = float(text.lower().replace("×", "").replace("x", "").strip())
                                if 0.5 <= mv <= 10.0:
                                    self.jocker1m_mtg_multiplier = mv
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(f"✅ حجم تدبيل جوكر 1 دقيقة: <b>×{mv:g}</b>.", self.build_service_panel_keyboard("JOCKER1M"))
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>1</code> أو <code>2</code>):")

                        elif self.awaiting_input == "JOCKER1M_DELAY":
                            try:
                                dv = float(text)
                                if 0.0 <= dv <= 5.0:
                                    self.jocker1m_entry_delay = dv
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(f"✅ تأخير جوكر 1 دقيقة: <b>+{dv:g}ث</b>.", self.build_service_panel_keyboard("JOCKER1M"))
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا (مثال: <code>0.25</code>):")

                        elif self.awaiting_input == "JOCKER1M_CHAT_ID":
                            clean_ch = text.strip()
                            if clean_ch:
                                self.jocker1m_chat_id = clean_ch
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم تحديث قناة جوكر 1 دقيقة إلى <code>{self.jocker1m_chat_id}</code>.", self.build_service_panel_keyboard("JOCKER1M"))
                            continue

                        elif self.awaiting_input == "THUGURAT_BASE_AMOUNT":
                            try:
                                val = float(text.replace("$", ""))
                                if val >= 1:
                                    self.thugurat_base_amount = val
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    lad = " ⬅️ ".join(f"${x}" for x in self.get_trade_ladder(source="THUGURAT"))
                                    await self.send_admin(f"✅ المبلغ الأساسي للثغرات: <b>${val:g}</b>\n🔁 السلم: <code>{lad}</code>", self.build_service_panel_keyboard("THUGURAT"))
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>10</code>):")

                        elif self.awaiting_input == "THUGURAT_MTG_STEPS":
                            try:
                                st = int(text)
                                if 0 <= st <= 10:
                                    self.thugurat_mtg_steps = st
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(f"✅ تدبيلات الثغرات: <b>{st}</b>.", self.build_service_panel_keyboard("THUGURAT"))
                                else:
                                    await self.send_admin("⚠️ أدخل رقمًا بين 0 و 10:")
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>0</code>):")

                        elif self.awaiting_input == "THUGURAT_MTG_MULT":
                            try:
                                mv = float(text.lower().replace("×", "").replace("x", "").strip())
                                if 0.5 <= mv <= 10.0:
                                    self.thugurat_mtg_multiplier = mv
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(f"✅ حجم تدبيل الثغرات: <b>×{mv:g}</b>.", self.build_service_panel_keyboard("THUGURAT"))
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>2</code>):")

                        elif self.awaiting_input == "THUGURAT_DELAY":
                            try:
                                dv = float(text)
                                if 0.0 <= dv <= 10.0:
                                    self.thugurat_entry_delay = dv
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(f"✅ تأخير دخول الثغرات: <b>+{dv:g}ث</b>.", self.build_service_panel_keyboard("THUGURAT"))
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا (مثال: <code>0.5</code>):")

                        elif self.awaiting_input == "THUGURAT_CHAT_ID":
                            clean_ch = text.strip()
                            if clean_ch:
                                self.thugurat_chat_id = clean_ch
                                self.reset_thugurat_session("تغيير قناة الثغرات")
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم تحديث قناة الثغرات إلى <code>{self.thugurat_chat_id}</code> وإعادة ضبط الجلسة.", self.build_service_panel_keyboard("THUGURAT"))
                            continue

                        elif self.awaiting_input == "FUTURE_CHANNEL_ID":
                            clean_ch = text.strip()
                            if clean_ch:
                                self.future_channel_id = clean_ch
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم تحديث قناة المستقبلية إلى <code>{self.future_channel_id}</code>.", self.build_service_panel_keyboard("FUTURE"))
                            continue

                        elif self.awaiting_input == "J1M_CONCURRENT":
                            try:
                                cv = int(float(text))
                                if 1 <= cv <= 10:
                                    self.jocker1m_max_concurrent = cv
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(f"✅ عدد الدخول المتزامن لجوكر 1 دقيقة: <b>{cv}</b>.", self.build_service_panel_keyboard("JOCKER1M"))
                                else:
                                    await self.send_admin("⚠️ أدخل رقمًا بين 1 و 10:")
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>5</code>):")

                        elif self.awaiting_input in ("WIN_TARGET_JOCKER15M", "WIN_TARGET_JOCKER1M", "WIN_TARGET_THUGURAT"):
                            code = self.awaiting_input.replace("WIN_TARGET_", "")
                            try:
                                tv = int(float(text))
                                self.set_service_win_target(code, tv)
                                self.awaiting_input = None
                                await self.send_admin(f"✅ هدف الرابحة لخدمة <b>{SERVICE_TITLES.get(code, code)}</b>: <b>{tv}</b> صفقة.", self.build_service_panel_keyboard(code))
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>4</code>):")

                        elif self.awaiting_input == "SET_DEMO_AUTH":
                            ok, uid = self.update_active_account_single_mode(text, target_is_demo=True)
                            if ok:
                                self.awaiting_input = None
                                self.full_reset_to_scanning("تحديث جلسة الديمو")
                                await self.send_admin(
                                    f"✅ <b>تم تحديث جلسة الديمو (Demo) بنجاح!</b> (UID: <code>{uid}</code>)",
                                    self.build_main_keyboard()
                                )
                                if self.ws and self.is_demo_mode:
                                    await self.ws.close()
                            else:
                                await self.send_admin('⚠️ صيغة غير صحيحة. أرسل كود الجلسة الذي يبدأ بـ <code>42["auth",</code>:')

                        elif self.awaiting_input == "SET_LIVE_AUTH":
                            ok, uid = self.update_active_account_single_mode(text, target_is_demo=False)
                            if ok:
                                self.awaiting_input = None
                                self.full_reset_to_scanning("تحديث جلسة الحقيقي")
                                await self.send_admin(
                                    f"🔥 <b>تم تحديث جلسة الحساب الحقيقي (Live) بنجاح!</b> (UID: <code>{uid}</code>)\n"
                                    f"يمكنك الآن التبديل إلى الحساب الحقيقي من القائمة الرئيسية.",
                                    self.build_main_keyboard()
                                )
                                if self.ws and not self.is_demo_mode:
                                    await self.ws.close()
                            else:
                                await self.send_admin('⚠️ صيغة غير صحيحة. أرسل كود الجلسة الذي يبدأ بـ <code>42["auth",</code>:')

                        elif self.awaiting_input == "ADD_ACC_NAME":
                            self.temp_new_acc_name = text[:30]
                            self.awaiting_input = "ADD_ACC_DEMO"
                            await self.send_admin(
                                f"🧪 <b>إضافة حساب ({html.escape(self.temp_new_acc_name)}) — الخطوة 2 من 3:</b>\n"
                                f'أرسل الآن كود جلسة <b>الديمو (Demo)</b> (<code>42["auth",...]</code>):'
                            )

                        elif self.awaiting_input == "ADD_ACC_DEMO":
                            parsed = parse_auth_frame(text)
                            if parsed is not None and parsed.get("session"):
                                self.temp_new_acc_demo_frame = text.strip()
                                self.awaiting_input = "ADD_ACC_LIVE"
                                await self.send_admin(
                                    f"🔥 <b>إضافة حساب ({html.escape(self.temp_new_acc_name)}) — الخطوة 3 من 3:</b>\n"
                                    f'أرسل الآن كود جلسة <b>الحقيقي (Live)</b> (<code>42["auth",...]</code>) أو اضغط تخطي:',
                                    {
                                        "inline_keyboard": [
                                            [{"text": "⏭ تخطي الحقيقي الآن (حفظ الديمو فقط)", "callback_data": "add_acc_skip_live"}]
                                        ]
                                    }
                                )
                            else:
                                await self.send_admin('⚠️ صيغة غير صحيحة. تأكد أنها تبدأ بـ <code>42["auth",</code> وأعد إرسالها:')

                        elif self.awaiting_input == "ADD_ACC_LIVE":
                            parsed_live = parse_auth_frame(text)
                            parsed_demo = parse_auth_frame(self.temp_new_acc_demo_frame) or {}
                            if parsed_live is not None and parsed_live.get("session"):
                                uid = str(parsed_live.get("uid") or parsed_demo.get("uid") or "Unknown")
                                demo_s = str(parsed_demo.get("session", ""))
                                live_s = str(parsed_live.get("session", ""))
                                new_acc = self.register_captured_account(self.temp_new_acc_name, uid, demo_s, live_s)
                                self.awaiting_input = None
                                self.full_reset_to_scanning("إضافة حساب جديد (Demo+Live)")
                                await self.send_admin(
                                    f"✅ <b>تم حفظ وتفعيل الحساب بالكامل (Demo + Live)!</b>\n"
                                    f"👤 <b>الاسم:</b> {html.escape(new_acc['name'])} | 🆔 <code>{uid}</code>",
                                    self.build_main_keyboard()
                                )
                                if self.ws:
                                    await self.ws.close()
                            else:
                                await self.send_admin('⚠️ صيغة غير صحيحة. تأكد أنها تبدأ بـ <code>42["auth",</code> وأعد إرسالها:')

                        elif self.awaiting_input == "PROFIT_LIMIT":
                            try:
                                val = float(text.replace("$", ""))
                                if val >= 0:
                                    self.profit_limit = val
                                    if self.limits_enabled and self.is_running and self.limit_start_balance is None and not self.active_trades:
                                        self.capture_start_balance_on_run()
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(
                                        f"✅ تم ضبط <b>حد الربح</b> إلى <b>+${val:g}</b>.",
                                        self.build_limits_keyboard()
                                    )
                                    if self.account_balance is not None and not self.active_trades:
                                        self.check_and_enforce_limits(float(self.account_balance))
                                else:
                                    await self.send_admin("⚠️ أدخل رقمًا أكبر من أو يساوي 0:")
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>50</code>):")

                        elif self.awaiting_input == "LOSS_LIMIT":
                            try:
                                val = float(text.replace("$", ""))
                                if val >= 0:
                                    self.loss_limit = val
                                    if self.limits_enabled and self.is_running and self.limit_start_balance is None and not self.active_trades:
                                        self.capture_start_balance_on_run()
                                    self._save_bot_state()
                                    self.awaiting_input = None
                                    await self.send_admin(
                                        f"✅ تم ضبط <b>حد الخسارة</b> إلى <b>-${val:g}</b>.",
                                        self.build_limits_keyboard()
                                    )
                                    if self.account_balance is not None and not self.active_trades:
                                        self.check_and_enforce_limits(float(self.account_balance))
                                else:
                                    await self.send_admin("⚠️ أدخل رقمًا أكبر من أو يساوي 0:")
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>50</code>):")

                        elif self.awaiting_input == "BOOST_WINS":
                            try:
                                w_cnt = int(text)
                                if 1 <= w_cnt <= 50:
                                    self.boost_target_wins = w_cnt
                                    self.awaiting_input = None
                                    await self.send_admin(
                                        f"✅ تم ضبط هدف التعزيز إلى <b>{w_cnt} صفقات ناجحة</b> قبل العودة للمبلغ الأساسي.",
                                        self.build_boost_keyboard()
                                    )
                                else:
                                    await self.send_admin("⚠️ أدخل عددًا بين 1 و 50 (مثال: <code>5</code>):")
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>5</code>):")

                        elif self.awaiting_input == "IND_BB_ZONE":
                            try:
                                pct_val = float(text.replace("%", ""))
                                if 40 <= pct_val <= 110:
                                    self.ind_bb_zone = pct_val / 100.0
                                    self.awaiting_input = None
                                    await self.send_admin(
                                        f"✅ تم ضبط حساسية البولينجر باند إلى <b>{int(pct_val)}%</b>.",
                                        self.build_indicators_keyboard()
                                    )
                                else:
                                    await self.send_admin("⚠️ أدخل نسبة بين 40 و 110 (مثال: <code>70</code>):")
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقم النسبة فقط (مثال: <code>70</code>):")

                        elif self.awaiting_input == "IND_RSI_LEVELS":
                            try:
                                clean_parts = text.replace("-", " ").replace("/", " ").split()
                                if len(clean_parts) == 2:
                                    os_val = float(clean_parts[0])
                                    ob_val = float(clean_parts[1])
                                    if 10 <= os_val < ob_val <= 90:
                                        self.ind_rsi_oversold = os_val
                                        self.ind_rsi_overbought = ob_val
                                        self.awaiting_input = None
                                        await self.send_admin(
                                            f"✅ تم ضبط مستويات RSI إلى: شراء ≤ <b>{int(os_val)}</b> | بيع ≥ <b>{int(ob_val)}</b>.",
                                            self.build_indicators_keyboard()
                                        )
                                    else:
                                        await self.send_admin("⚠️ تأكد أن الرقم الأول أصغر من الثاني (مثال: <code>38 62</code>):")
                                else:
                                    await self.send_admin("⚠️ أرسل رقمين مفصولين بمسافة (مثال: <code>38 62</code>):")
                            except ValueError:
                                await self.send_admin("⚠️ صيغة غير صحيحة. أرسل رقمين مثل: <code>38 62</code>:")

                        elif self.awaiting_input == "DUAL_PAIRS":
                            try:
                                cnt = int(text)
                                if 1 <= cnt <= 10:
                                    self.max_locked_pairs = cnt
                                    note = ""
                                    if self.max_concurrent_trades > cnt:
                                        self.max_concurrent_trades = cnt
                                        note = f"\n🎯 تم ضبط عدد الصفقات المتزامنة تلقائيًا إلى <b>{cnt}</b> ليتوافق مع عدد العملات."
                                    self.awaiting_input = None
                                    desc = "عملة واحدة (الوضع الفردي)" if cnt == 1 else f"مراقبة حتى <b>{cnt} عملات</b> معًا"
                                    await self.send_admin(
                                        f"✅ تم ضبط المزدوج إلى: {desc}.{note}",
                                        self.build_main_keyboard()
                                    )
                                else:
                                    await self.send_admin("⚠️ أدخل عددًا بين 1 و 10:")
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>3</code>):")

                        elif self.awaiting_input == "CONCURRENT_TRADES":
                            try:
                                t_cnt = int(text)
                                if t_cnt < 1:
                                    await self.send_admin("⚠️ الحد الأدنى هو صفقة واحدة (1). أعد الإرسال:")
                                elif t_cnt > self.max_locked_pairs:
                                    await self.send_admin(
                                        f"⚠️ <b>خطأ:</b> عدد الصفقات (<code>{t_cnt}</code>) يجب أن يكون <b>أقل أو يساوي</b> "
                                        f"عدد العملات الممسوكة في المزدوج (<code>{self.max_locked_pairs}</code>).\n"
                                        f"أرسل رقمًا من <code>1</code> إلى <code>{self.max_locked_pairs}</code>:"
                                    )
                                else:
                                    self.max_concurrent_trades = t_cnt
                                    self.awaiting_input = None
                                    await self.send_admin(
                                        f"✅ تم ضبط عدد الصفقات المتزامنة إلى <b>{t_cnt} صفقات</b> (من أصل {self.max_locked_pairs} عملات ممسوكة).",
                                        self.build_main_keyboard()
                                    )
                            except ValueError:
                                await self.send_admin(f"⚠️ أرسل رقمًا صحيحًا بين 1 و {self.max_locked_pairs}:")

                        elif self.awaiting_input == "BASE_AMOUNT":
                            try:
                                val = float(text)
                                if val >= 1:
                                    self.base_amount = val
                                    if self.in_boost_recovery:
                                        self.effective_base_amount = val + self.boost_increment
                                    else:
                                        self.effective_base_amount = val
                                    self.awaiting_input = None
                                    await self.send_admin(
                                        f"✅ تم ضبط المبلغ الأساسي إلى <b>${val:g}</b>.\n"
                                        f"🌐 السلم: <code>{' ⬅️ '.join(f'${x}' for x in self.get_trade_ladder(source='CHESS'))}</code>",
                                        self.build_main_keyboard()
                                    )
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>10</code>):")

                        elif self.awaiting_input == "BOOST_INC":
                            try:
                                inc = float(text)
                                if inc >= 1:
                                    self.boost_increment = inc
                                    if self.in_boost_recovery:
                                        self.effective_base_amount = self.get_current_entry_base()
                                    self.awaiting_input = None
                                    await self.send_admin(
                                        f"✅ تم ضبط زيادة التعزيز الواحدة إلى <b>+${inc:g}</b> للصفقات الجديدة عند الخسارة.",
                                        self.build_boost_keyboard()
                                    )
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>2</code> أو <code>10</code>):")

                        elif self.awaiting_input == "GLOBAL_STEPS":
                            try:
                                steps = int(text)
                                if 1 <= steps <= 12:
                                    self.global_steps = steps
                                    if self.global_step_index >= steps:
                                        self.global_step_index = 0
                                    self.awaiting_input = None
                                    await self.send_admin(
                                        f"✅ تم ضبط التدبيل العام إلى <b>{steps} خطوات</b>.\n"
                                        f"🌐 السلم: <code>{' ⬅️ '.join(f'${x}' for x in self.get_trade_ladder(source='CHESS'))}</code>",
                                        self.build_main_keyboard()
                                    )
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>6</code>):")

                        elif self.awaiting_input == "PAIR_STEPS":
                            try:
                                p_steps = int(text)
                                if 1 <= p_steps <= 12:
                                    self.pair_steps = p_steps
                                    self.awaiting_input = None
                                    await self.send_admin(
                                        f"✅ تم ضبط تدبيل الزوج الواحد إلى <b>{p_steps} محاولات</b>.",
                                        self.build_main_keyboard()
                                    )
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>4</code>):")

                        elif self.awaiting_input == "PAYOUT":
                            try:
                                p = int(float(text.replace("%", "")))
                                if 50 <= p <= 100:
                                    self.min_payout = p
                                    self.awaiting_input = None
                                    await self.send_admin(
                                        f"✅ تم ضبط نسبة العائد المطلوبة إلى <b>≥ {p}%</b>.",
                                        self.build_main_keyboard()
                                    )
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقم النسبة فقط (مثال: <code>90</code>):")

                        elif self.awaiting_input == "LEAD_TIME":
                            try:
                                lt = float(text)
                                if -1.0 <= lt <= 3.0:
                                    self.entry_lead_seconds = lt
                                    self.awaiting_input = None
                                    await self.send_admin(
                                        f"✅ تم ضبط الفحص والدخول قبل الإغلاق إلى <b>{lt} ثانية</b>.",
                                        self.build_main_keyboard()
                                    )
                                else:
                                    await self.send_admin("⚠️ أدخل قيمة بين -1.0 و 3.0 ثانية:")
                            except ValueError:
                                await self.send_admin("⚠️ أرسل رقمًا عشريًا (مثال: <code>0.1</code>):")

            except Exception as e:
                log("TG_POLL_WARN", f"إعادة تنشيط حلقة تليجرام: {type(e).__name__}")
                await asyncio.sleep(2)

    # ==========================================
    # تصنيف الأصول، نسب العائد، والشموع
    # ==========================================
    def update_assets_payouts(self, assets_list: list):
        curr_list, crypto_list, stocks_list = [], [], []
        crypto_keys = (
            "BTC", "ETH", "LTC", "XRP", "SOL", "BNB", "DOGE", "ADA",
            "DOT", "AVAX", "LINK", "MATIC", "TON", "TRON", "TRX", "DASH", "BITB"
        )

        for item in assets_list:
            if not isinstance(item, list) or len(item) < 6:
                continue

            symbol = str(item[1])
            disp_name = str(item[2]).strip() if len(item) > 2 and item[2] else symbol
            asset_type = str(item[3]).strip().lower() if len(item) > 3 else ""

            try:
                payout = int(float(item[5]))
            except (ValueError, TypeError):
                continue

            is_open = bool(item[14]) if len(item) > 14 else True
            self.payouts[symbol] = payout
            self.asset_display_names[symbol] = disp_name

            if is_open:
                self.open_assets.add(symbol)
            else:
                self.open_assets.discard(symbol)
                continue

            upper_sym = symbol.upper()
            upper_name = disp_name.upper()

            if "crypto" in asset_type or any(upper_sym.startswith(k) or k in upper_name for k in crypto_keys):
                crypto_list.append(symbol)
            elif "stock" in asset_type or symbol.startswith("#") or "MARA" in upper_sym:
                stocks_list.append(symbol)
            elif "currency" in asset_type or (symbol.endswith("_otc") and len(symbol) == 10) or len(symbol) == 6:
                curr_list.append(symbol)

        if curr_list:
            self.assets_by_cat["CURRENCIES"] = curr_list
        if crypto_list:
            self.assets_by_cat["CRYPTO"] = crypto_list
        if stocks_list:
            self.assets_by_cat["STOCKS"] = stocks_list

        log(
            "ASSETS",
            f"الأصول المفتوحة => العملات: {len(self.assets_by_cat['CURRENCIES'])} | "
            f"الكريبتو: {len(self.assets_by_cat['CRYPTO'])} | الأسهم: {len(self.assets_by_cat['STOCKS'])}"
        )

    def pair_gate_reason(self, asset: str, service_name: str) -> str | None:
        """يرجع سبب رفض الزوج بوضوح، أو None إن كان مسموحًا (بدون رفض صامت)."""
        payout = self.payouts.get(asset)
        if payout is None:
            return None  # نسبة العائد غير معروفة بعد — لا نُسقط الإشارة
        if self.open_assets and asset not in self.open_assets:
            return f"الزوج غير متاح للتداول الآن (متاح: {len(self.open_assets)} أصل)"
        if self.svc_payout_filter_enabled.get(service_name, False):
            req = int(self.svc_min_payout.get(service_name, self.min_payout))
            if payout < req:
                return f"نسبة العائد {payout}% أقل من الشرط {req}%"
        return None

    def build_service_signal_card(self, code: str, item: dict) -> str:
        dur_lbl = item.get("duration_label") or ("1M" if code == "JOCKER1M" else "15M")
        title = "جوكر 1 دقيقة (1M)" if code == "JOCKER1M" else "Jocker15M (15M)"
        asset = self.resolve_signal_asset(item["base_code"], item["is_otc"])
        sym = self.format_signal_symbol(asset)
        dir_line = "┃ 🔴 <b>PUT DOWN 📉</b>" if item["direction"] == "put" else "┃ 🟢 <b>CALL UP 📈</b>"
        return (
            f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
            f"┃ 🃏 <b>{title}</b>\n"
            f"┃ 🏛 <code>{sym}</code>\n"
            f"┃ ⏰ Entry  <code>{item['entry_time_utc3_str']}</code> [UTC+3]\n"
            f"┃ ⏱ Expiry  {dur_lbl}\n"
            f"{dir_line}\n"
            f"╰━━━━━━━━━━━━━━━╯"
        )

    def enqueue_service_signal(self, code: str, item: dict, source: str = "live") -> bool:
        """ينشر بطاقة الإشارة فور وصولها ويجدولها للتنفيذ في وقتها (بدون تكرار)."""
        queue = self.jocker_pending_queue if code == "JOCKER15M" else self.jocker1m_pending_queue

        if code == "JOCKER1M":
            # منع التكرار بمعرّف رسالة القناة فقط (chat_id + message_id)
            key = item.get("msg_key")
            if key:
                if key in self.j1m_seen_keys:
                    self._svc_stat(code, "received", note="مكررة (نفس الرسالة)")
                    self.diag("DUP", f"JOCKER1M {item.get('raw_pair')} {item.get('entry_time_utc3_str')} — نفس رسالة القناة")
                    return False
                self.j1m_seen_keys.add(key)
                self.j1m_seen_order.append(key)
                while len(self.j1m_seen_keys) > 1200 and self.j1m_seen_order:
                    old = self.j1m_seen_order.popleft()
                    self.j1m_seen_keys.discard(old)
        else:
            for q in queue:
                if (q.get("base_code") == item["base_code"] and q.get("is_otc") == item["is_otc"]
                        and q.get("direction") == item["direction"]
                        and abs(float(q.get("entry_epoch_utc", 0)) - float(item["entry_epoch_utc"])) < 2.0):
                    self.diag("DUP", f"{code} {item['raw_pair']} {item['entry_time_utc3_str']} — مكررة (نفس الاتجاه والوقت)")
                    return False

        # تصحيح فرق الساعة: نحوّل وقت الدخول إلى ساعة الجهاز حتى لا يُرفض كمتأخر
        if self.tg_clock_skew:
            item["entry_epoch_utc"] = float(item["entry_epoch_utc"]) - float(self.tg_clock_skew)

        if not item.get("asset"):
            item["asset"] = self.resolve_signal_asset(item.get("base_code", ""), bool(item.get("is_otc")))
        uid = self.enqueue_new_signal(self.build_service_signal_card(code, item))
        item["signal_uid"] = uid
        item["received_from"] = source
        queue.append(item)
        queue.sort(key=lambda x: x["entry_epoch_utc"])
        self.refresh_mode_state()

        self._svc_stat(code, "received", note="")
        self.svc_stats[code]["last_msg_ts"] = time.time()
        self.svc_stats[code]["last_msg_txt"] = f"{item.get('raw_pair', '')} {item.get('entry_time_utc3_str', '')}"

        if code == "JOCKER1M":
            # مؤقت مستقل لكل إشارة (لا حلقة مشتركة)
            task = asyncio.create_task(self._j1m_schedule_signal(item))
            self.j1m_tasks[id(item)] = task
            task.add_done_callback(lambda _t, k=id(item): self.j1m_tasks.pop(k, None))

        self.diag(
            "QUEUED",
            f"{code} {item['raw_pair']} {item['direction'].upper()} | {item['entry_time_utc3_str']} | نُشرت وجُدولت ({source})"
        )
        return True

    # ==========================================
    # مسار تنفيذ جوكر 1 دقيقة: مؤقت مستقل لكل إشارة
    # ==========================================
    async def _j1m_pre_entry(self, item: dict) -> tuple[bool, str]:
        """قبل الدخول: تأكد من الاتصال والاشتراك ووجود سعر لحظي (يعيد المحاولة فورًا)."""
        asset = item["asset"]
        deadline = float(item["entry_epoch_utc"]) + 3.0
        reason = "لا يوجد سعر لحظي للزوج"
        while time.time() <= deadline:
            if not self.ws or not self.authenticated:
                reason = "اتصال السوق غير جاهز"
                await asyncio.sleep(0.15)
                continue
            await self.ensure_subscribed(asset)
            if self.latest_prices.get(asset) is not None:
                return True, ""
            try:
                await self.ws.send(f'42["changeSymbol",{{"asset":"{asset}","period":60}}]')
            except Exception:
                reason = "تعذر طلب السعر من السوق"
            await asyncio.sleep(0.2)
        return (self.latest_prices.get(asset) is not None), reason

    async def _j1m_acquire_slot(self, entry_epoch: float) -> tuple[bool, str]:
        """حد عمليات الدخول المتزامنة: إن امتلأ ننتظر جزءًا من الثانية ولا نُسقط الإشارة."""
        limit = max(1, min(10, int(self.jocker1m_max_concurrent or 5)))
        deadline = float(entry_epoch) + float(self.j1m_exec_window)
        while True:
            if self.j1m_inflight < limit:
                self.j1m_inflight += 1
                return True, ""
            if time.time() > deadline:
                return False, "انتهت نافذة الدخول بسبب حد التزامن"
            await asyncio.sleep(0.02)

    async def _j1m_schedule_signal(self, item: dict):
        """مؤقت مستقل: ينتظر وقت الدخول، يجري الفحوصات، ثم ينفّذ ويبلّغ بالنتيجة."""
        asset = item.get("asset") or item.get("base_code")
        try:
            entry = float(item["entry_epoch_utc"])
            # فحص مبكر قبل الدخول بـ 2.5 ثانية
            wake = entry - 2.5 - float(self.jocker1m_entry_delay)
            wait = wake - time.time()
            if wait > 0:
                await asyncio.sleep(wait)

            if not self.is_running or not self.svc_enabled.get("JOCKER1M", False):
                await self._j1m_report_not_executed(item, "الخدمة متوقفة")
                return

            ok, reason = await self._j1m_pre_entry(item)
            if not ok:
                await self._j1m_report_not_executed(item, reason)
                return

            # انتظار لحظة الدخول + تأخير الإعداد
            wait2 = (entry + float(self.jocker1m_entry_delay)) - time.time()
            if wait2 > 0:
                await asyncio.sleep(wait2)

            got, reason2 = await self._j1m_acquire_slot(entry)
            if not got:
                await self._j1m_report_not_executed(item, reason2)
                return
            try:
                trade = await self._j1m_enter(item)
            finally:
                self.j1m_inflight = max(0, self.j1m_inflight - 1)

            if trade is None:
                await self._j1m_report_not_executed(item, self._last_skip_reason or "تعذر إرسال أمر الدخول")
                return

            delay = max(0.0, time.time() - (entry + float(self.jocker1m_entry_delay)))
            self.j1m_max_delay = max(float(self.j1m_max_delay), delay)
            self._svc_stat("JOCKER1M", "executed")
            self.diag("J1_EXEC", f"{item['raw_pair']} {item['direction'].upper()} | تأخر {delay:.2f}ث | إجمالي اليوم {self.svc_stats['JOCKER1M']['executed']}")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self._svc_stat("JOCKER1M", "failed", note=f"خطأ: {str(e)[:30]}")
            self.diag("J1_ERR", f"{asset}: {str(e)[:60]}")
            await self._j1m_report_not_executed(item, "خطأ داخلي أثناء التنفيذ")
        finally:
            self.j1m_tasks.pop(id(item), None)
            for _q in list(self.jocker1m_pending_queue):
                if _q is item:
                    self.jocker1m_pending_queue.remove(_q)
                    break
            self.refresh_mode_state()

    async def _j1m_enter(self, item: dict):
        """يفتح الصفقة ويعيد كائنها (أو None مع تسجيل سبب التخطي)."""
        self._last_skip_reason = ""
        asset = item["asset"]
        if self.ws is None or not self.authenticated:
            self._last_skip_reason = "اتصال السوق غير جاهز"
            return None
        if not self.is_running:
            self._last_skip_reason = "البوت متوقف"
            return None
        if self.check_and_enforce_limits():
            self._last_skip_reason = "تم الوصول إلى حد الربح/الخسارة"
            return None
        gate = self.pair_gate_reason(asset, "JOCKER1M")
        if gate:
            self._last_skip_reason = gate
            return None
        exact_candle_start = (int(float(item["entry_epoch_utc"]) // 60) * 60) + int(round(self.server_hour_shift))
        trade = await self.open_trade(
            asset,
            item["direction"],
            g_idx=0,
            p_idx=0,
            trade_minute=exact_candle_start,
            signal_uid=item.get("signal_uid"),
            cycle_base=self.get_current_entry_base(source="JOCKER1M"),
            trade_source="JOCKER1M",
            duration_sec=int(item.get("duration_sec") or 60)
        )
        if trade is None and not self._last_skip_reason:
            self._last_skip_reason = "تعذر إرسال أمر الدخول"
        return trade

    async def _j1m_report_not_executed(self, item: dict, reason: str):
        """نشر تحذير تحت البطاقة + عدّاد غير المنفذة (لا خسارة)."""
        self.service_not_executed["JOCKER1M"] = int(self.service_not_executed.get("JOCKER1M", 0)) + 1
        self._svc_stat("JOCKER1M", "failed", note=reason)
        self._save_bot_state()
        sym = self.format_signal_symbol(item.get("asset") or item.get("base_code"))
        entry_str = item.get("entry_time_utc3_str", "—")
        text = (
            f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
            f"┃ 🃏 <b>جوكر 1 دقيقة</b>\n"
            f"┃ 🏛 <code>{sym}</code> | ⏰ <code>{entry_str}</code> [UTC+3]\n"
            f"┃ ⚠️ <b>لم يتم التنفيذ — {reason}</b>\n"
            f"╰━━━━━━━━━━━━━━━╯"
        )
        self.enqueue_signal_reply(item.get("signal_uid"), text)
        self.diag("J1_NOT_EXEC", f"{sym} {entry_str} — {reason}")

    def _trade_entry_str(self, trade: dict) -> str:
        try:
            tm = int(trade.get("trade_minute") or 0)
            if tm > 0:
                return datetime.fromtimestamp(tm - self.server_hour_shift, tz=TZ_UTC3).strftime("%H:%M")
            close_ts = float(trade.get("close_ts") or 0)
            dur = int(trade.get("duration_sec") or 60)
            return datetime.fromtimestamp(close_ts - dur - MARTINGALE_OFFSET - self.server_hour_shift, tz=TZ_UTC3).strftime("%H:%M")
        except Exception:
            return "—"

    def _service_result_text(self, code: str, sig_sym: str, direction: str,
                             attempt_num: int, is_win: bool, entry_str: str) -> str:
        title = {"JOCKER1M": "جوكر 1 دقيقة", "JOCKER15M": "جوكر 15 دقيقة", "THUGURAT": "الثغرات"}.get(code, code)
        dir_lbl = "CALL ⬆️" if direction == "call" else "PUT ⬇️"
        if is_win:
            if attempt_num <= 1:
                res_line = "┃ ✅ <b>ربح مباشر</b>"
            else:
                words = ["الأولى", "الثانية", "الثالثة", "الرابعة", "الخامسة", "السادسة"]
                nth = words[attempt_num - 2] if attempt_num - 2 < len(words) else f"رقم {attempt_num - 1}"
                res_line = f"┃ ✅{attempt_num - 1}G <b>ربح من التدبيلة {nth}</b>"
        else:
            res_line = "┃ ❌ <b>خسارة</b>"
        return (
            f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
            f"┃ 🃏 <b>{title}</b> — {dir_lbl}\n"
            f"┃ 🏛 <code>{sig_sym}</code> | ⏰ <code>{entry_str}</code> [UTC+3]\n"
            f"{res_line}\n"
            f"╰━━━━━━━━━━━━━━━╯"
        )

    @staticmethod
    def _is_service_result_message(text: str) -> bool:
        t = (text or "").strip()
        if not t:
            return False
        if t[0] in ("✅", "☑", "🗓"):
            return True
        return ("➔" in t) or ("☑️" in t)

    async def _fetch_recent_channel_messages(self, chat_raw, limit: int = 20):
        """آخر رسائل قناة عبر Telethon (يستخدم المستمع المتصل أو اتصالًا مؤقتًا)."""
        if not (TELETHON_AVAILABLE and TG_API_ID and TG_API_HASH and TG_SESSION_STRING):
            return []
        client = self.telethon_client if (self.telethon_connected and self.telethon_client is not None) else None
        temp = None
        try:
            if client is None:
                temp = TelegramClient(StringSession(TG_SESSION_STRING), int(TG_API_ID), TG_API_HASH)
                await temp.connect()
                if not await temp.is_user_authorized():
                    return []
                client = temp
            entity = self.to_telethon_chat(chat_raw)
            if entity is None:
                return []
            out = []
            async for m in client.iter_messages(entity, limit=limit):
                out.append(m)
            return out
        except Exception as e:
            log("CATCHUP_ERR", f"تعذر سحب آخر رسائل القناة ({chat_raw}): {e}")
            return []
        finally:
            if temp is not None:
                try:
                    await temp.disconnect()
                except Exception:
                    pass

    async def catch_up_channel_services(self, code: str | None = None):
        """
        التقاط آخر رسالة عند التشغيل/التفعيل لخدمتي جوكر 1 دقيقة وجوكر 15 دقيقة:
        إذا كانت الأخيرة إشارة ووقتها لم يمضِ → تُنشر بطاقتها فورًا وتُجدول.
        إذا كانت نتيجة → لا شيء، ننتظر إشارة جديدة.
        """
        codes = [code] if code in ("JOCKER1M", "JOCKER15M") else ["JOCKER1M", "JOCKER15M"]
        for c in codes:
            if not self.svc_enabled.get(c, False):
                continue
            chat_raw = self.jocker1m_chat_id if c == "JOCKER1M" else self.jocker_chat_id
            msgs = await self._fetch_recent_channel_messages(chat_raw, 20)
            if not msgs:
                log("CATCHUP", f"[{c}] لا رسائل متاحة للفحص.")
                continue
            handled = False
            for msg in msgs:
                txt = (getattr(msg, "raw_text", "") or "").strip()
                if not txt:
                    continue
                dt_msg = getattr(msg, "date", None)
                when = dt_msg.astimezone(TZ_UTC3).strftime("%m-%d %H:%M") if dt_msg else "—"
                if self._is_service_result_message(txt):
                    log("CATCHUP", f"[{c}] أحدث رسالة ({when}) نتيجة وليست إشارة — ننتظر إشارة جديدة.")
                    handled = True
                    break
                parsed = (parse_jocker1m_signal(txt, datetime.now(tz=TZ_UTC3)) if c == "JOCKER1M"
                          else parse_jocker15m_signal(txt, datetime.now(tz=TZ_UTC3)))
                if not parsed:
                    continue
                left = parsed["entry_epoch_utc"] - time.time()
                if left < -5.0:
                    log("CATCHUP", f"[{c}] الإشارة الأخيرة ({parsed['raw_pair']} {parsed['entry_time_utc3_str']}) انتهى وقتها — تجاهل.")
                else:
                    self.enqueue_service_signal(c, parsed, source="catchup")
                    log("CATCHUP", f"[{c}] التُقطت الإشارة الأخيرة {parsed['raw_pair']} {parsed['direction'].upper()} "
                                  f"الساعة {parsed['entry_time_utc3_str']} (متبقي {int(left)}ث).")
                handled = True
                break
            if not handled:
                log("CATCHUP", f"[{c}] لا إشارة صالحة في آخر الرسائل.")

    def is_pair_tradeable(self, asset: str, service_name: str) -> bool:
        """
        فحص أهلية مرن لخدمات القنوات الجديدة (جوكر 1 دقيقة / الثغرات):
        لا نُسقط الإشارة بسبب نسبة عائد غير معروفة بعد، ونتحقق فقط عندما تتوفر البيانات.
        """
        return self.pair_gate_reason(asset, service_name) is None

    def is_pair_eligible(self, asset: str, service_name: str | None = None) -> tuple[bool, int]:
        payout = self.payouts.get(asset)
        if payout is None:
            return False, 0
        if self.open_assets and asset not in self.open_assets:
            return False, payout
        svc = service_name or self.selected_service_view or self.bot_engine_mode
        if svc in self.svc_payout_filter_enabled:
            if not self.svc_payout_filter_enabled[svc]:
                return True, payout
            req_p = self.svc_min_payout.get(svc, self.min_payout)
            return (payout >= req_p), payout
        return (payout >= self.min_payout), payout

    def update_candle_from_history(self, asset: str, rows: list):
        if not rows:
            return
        if asset not in self.candles:
            self.candles[asset] = {}

        valid_rows = [r for r in rows if isinstance(r, (list, dict))]
        if valid_rows and isinstance(valid_rows[0], list):
            valid_rows.sort(key=lambda x: normalize_ts(x[0]))

        tick_buckets = {}
        for row in valid_rows:
            if isinstance(row, list):
                if len(row) >= 3:
                    ts = normalize_ts(row[0])
                    minute_ts = (int(ts) // 60) * 60
                    o_p, c_p = float(row[1]), float(row[2])
                    h_p = float(row[3]) if len(row) >= 5 else max(o_p, c_p)
                    l_p = float(row[4]) if len(row) >= 5 else min(o_p, c_p)
                    self.candles[asset][minute_ts] = {"open": o_p, "close": c_p, "high": h_p, "low": l_p}
                elif len(row) == 2:
                    ts = normalize_ts(row[0])
                    price = float(row[1])
                    minute_ts = (int(ts) // 60) * 60
                    if minute_ts not in tick_buckets:
                        tick_buckets[minute_ts] = {"open": price, "close": price, "high": price, "low": price}
                    else:
                        tick_buckets[minute_ts]["close"] = price
                        tick_buckets[minute_ts]["high"] = max(tick_buckets[minute_ts]["high"], price)
                        tick_buckets[minute_ts]["low"] = min(tick_buckets[minute_ts]["low"], price)
            elif isinstance(row, dict) and "time" in row:
                ts = normalize_ts(row["time"])
                minute_ts = (int(ts) // 60) * 60
                o_p, c_p = float(row["open"]), float(row["close"])
                h_p = float(row.get("high", max(o_p, c_p)))
                l_p = float(row.get("low", min(o_p, c_p)))
                self.candles[asset][minute_ts] = {"open": o_p, "close": c_p, "high": h_p, "low": l_p}

        for m_ts, ohlc in tick_buckets.items():
            if m_ts in self.candles[asset]:
                self.candles[asset][m_ts]["open"] = ohlc["open"]
                self.candles[asset][m_ts]["high"] = max(self.candles[asset][m_ts].get("high", ohlc["high"]), ohlc["high"])
                self.candles[asset][m_ts]["low"] = min(self.candles[asset][m_ts].get("low", ohlc["low"]), ohlc["low"])
            else:
                self.candles[asset][m_ts] = ohlc

    def update_candle_from_tick(self, asset: str, raw_ts, price: float):
        if asset not in self.candles:
            self.candles[asset] = {}
        ts = normalize_ts(raw_ts)

        raw_diff = ts - time.time()
        self.server_hour_shift = round(raw_diff / 3600.0) * 3600.0

        self.latest_prices[asset] = price

        minute_ts = (int(ts) // 60) * 60
        bucket = self.candles[asset].get(minute_ts)
        if bucket is None:
            self.candles[asset][minute_ts] = {"open": price, "close": price, "high": price, "low": price}
        else:
            bucket["close"] = price
            bucket["high"] = max(bucket.get("high", price), price)
            bucket["low"] = min(bucket.get("low", price), price)

        if len(self.candles[asset]) > 140:
            oldest_keys = sorted(self.candles[asset].keys())[:-120]
            for k in oldest_keys:
                del self.candles[asset][k]

    def get_last_five(self, asset: str):
        pair_candles = self.candles.get(asset, {})
        sorted_minutes = sorted(pair_candles.keys())
        if len(sorted_minutes) < 5:
            return None

        m4, m3, m2, m1, m_open = sorted_minutes[-5:]
        c4 = candle_color(pair_candles[m4]["open"], pair_candles[m4]["close"])
        c3 = candle_color(pair_candles[m3]["open"], pair_candles[m3]["close"])
        c2 = candle_color(pair_candles[m2]["open"], pair_candles[m2]["close"])
        c1 = candle_color(pair_candles[m1]["open"], pair_candles[m1]["close"])
        c_open = candle_color(pair_candles[m_open]["open"], pair_candles[m_open]["close"])
        return (m4, m3, m2, m1, m_open), (c4, c3, c2, c1, c_open)

    def get_last_six(self, asset: str):
        pair_candles = self.candles.get(asset, {})
        sorted_minutes = sorted(pair_candles.keys())
        if len(sorted_minutes) < 6:
            return None

        m5, m4, m3, m2, m1, m_open = sorted_minutes[-6:]
        c5 = candle_color(pair_candles[m5]["open"], pair_candles[m5]["close"])
        c4 = candle_color(pair_candles[m4]["open"], pair_candles[m4]["close"])
        c3 = candle_color(pair_candles[m3]["open"], pair_candles[m3]["close"])
        c2 = candle_color(pair_candles[m2]["open"], pair_candles[m2]["close"])
        c1 = candle_color(pair_candles[m1]["open"], pair_candles[m1]["close"])
        c_open = candle_color(pair_candles[m_open]["open"], pair_candles[m_open]["close"])
        return (m5, m4, m3, m2, m1, m_open), (c5, c4, c3, c2, c1, c_open)

    def print_five_candles(self, asset: str, force: bool = False):
        if self.bot_engine_mode != "CHESS":
            return

        if self.sixth_candle_enabled:
            data6 = self.get_last_six(asset)
            if data6 is None:
                return
            (m5, m4, m3, m2, m1, m_open), (c5, c4, c3, c2, c1, c_open) = data6
            payout = self.payouts.get(asset, 0)
            state_signature = ("6C", m_open, c5, c4, c3, c2, c1, c_open, payout)
            if not force and self.last_logged_state.get(asset) == state_signature:
                return
            self.last_logged_state[asset] = state_signature

            shift = self.server_hour_shift
            t5 = datetime.fromtimestamp(m5 - shift, tz=TZ_UTC3).strftime("%H:%M")
            t4 = datetime.fromtimestamp(m4 - shift, tz=TZ_UTC3).strftime("%H:%M")
            t3 = datetime.fromtimestamp(m3 - shift, tz=TZ_UTC3).strftime("%H:%M")
            t2 = datetime.fromtimestamp(m2 - shift, tz=TZ_UTC3).strftime("%H:%M")
            t1 = datetime.fromtimestamp(m1 - shift, tz=TZ_UTC3).strftime("%H:%M")
            t_open = datetime.fromtimestamp(m_open - shift, tz=TZ_UTC3).strftime("%H:%M")

            log(
                "6-CANDLES",
                f"{asset} ({payout}%) => "
                f"[1({t5}): {color_label(c5)}] | "
                f"[2({t4}): {color_label(c4)}] | "
                f"[3({t3}): {color_label(c3)}] | "
                f"[4({t2}): {color_label(c2)}] | "
                f"[5({t1}): {color_label(c1)}] || "
                f"[6-المفتوحة({t_open}): {color_label(c_open)}]"
            )
            return

        data = self.get_last_five(asset)
        if data is None:
            return

        (m4, m3, m2, m1, m_open), (c4, c3, c2, c1, c_open) = data
        payout = self.payouts.get(asset, 0)
        state_signature = ("5C", m_open, c4, c3, c2, c1, c_open, payout)
        if not force and self.last_logged_state.get(asset) == state_signature:
            return
        self.last_logged_state[asset] = state_signature

        shift = self.server_hour_shift
        t4 = datetime.fromtimestamp(m4 - shift, tz=TZ_UTC3).strftime("%H:%M")
        t3 = datetime.fromtimestamp(m3 - shift, tz=TZ_UTC3).strftime("%H:%M")
        t2 = datetime.fromtimestamp(m2 - shift, tz=TZ_UTC3).strftime("%H:%M")
        t1 = datetime.fromtimestamp(m1 - shift, tz=TZ_UTC3).strftime("%H:%M")
        t_open = datetime.fromtimestamp(m_open - shift, tz=TZ_UTC3).strftime("%H:%M")

        log(
            "5-CANDLES",
            f"{asset} ({payout}%) => "
            f"[1({t4}): {color_label(c4)}] | "
            f"[2({t3}): {color_label(c3)}] | "
            f"[3({t2}): {color_label(c2)}] | "
            f"[4({t1}): {color_label(c1)}] || "
            f"[5-المفتوحة({t_open}): {color_label(c_open)}]"
        )

    # ==========================================
    # التنفيذ الفوري في بداية الشمعة بالملي ثانية + التقييد الذكي للحدود
    # ==========================================
    async def open_trade(
        self,
        asset: str,
        direction: str,
        g_idx: int,
        p_idx: int,
        trade_minute: int,
        signal_uid: int | None,
        is_draw_retry: bool = False,
        is_cont_entry: bool = False,
        cycle_base: float | None = None,
        trade_source: str = "CHESS",
        duration_sec: int = TRADE_DURATION
    ):
        if not self.ws or not self.authenticated or not self.is_running:
            if trade_source in ("FUTURE", "JOCKER15M", "JOCKER1M", "THUGURAT"):
                log(
                    "TRADE_SKIP",
                    f"لم تُنفّذ صفقة [{trade_source}] على {asset}: "
                    f"اتصال السوق={'جاهز' if self.ws else 'غير متصل'} | "
                    f"مصادقة={'نعم' if self.authenticated else 'لا'} | "
                    f"البوت={'يعمل' if self.is_running else 'متوقف'}"
                )
            return

        if self.check_and_enforce_limits():
            if trade_source in ("FUTURE", "JOCKER15M", "JOCKER1M", "THUGURAT"):
                log("TRADE_SKIP", f"لم تُنفّذ صفقة [{trade_source}] على {asset}: تم الوصول إلى حد الربح/الخسارة")
            return

        if cycle_base is None:
            cycle_base = self.get_current_entry_base(source=trade_source)

        ladder = self.get_trade_ladder(custom_base=cycle_base, source=trade_source)
        if trade_source == "CHESS" and not self.martingale_enabled:
            g_idx = 0
        else:
            g_idx = g_idx % len(ladder)

        amount = ladder[g_idx]

        # حماية حد الخسارة قبل التنفيذ
        rem_loss = self.get_remaining_loss_allowance()
        if rem_loss is not None and rem_loss > 0 and amount > (rem_loss + 1e-6):
            log("LIMIT_GUARD", f"🛑 إيقاف الدخول لأن مبلغ الصفقة (${amount}) يتجاوز المتبقي من حد الخسارة (${rem_loss:.2f})")
            self.is_running = False
            self.full_reset_to_scanning("تجاوز مبلغ الصفقة لحد الخسارة المتبقي")
            asyncio.create_task(self.send_admin(
                f"🛑 <b>تم إيقاف التداول تلقائيًا لحماية حد الخسارة ⚠️</b>\n"
                f"مبلغ الدخول القادم (<code>${amount}</code>) يتجاوز المتبقي من حد الخسارة (<code>${rem_loss:.2f}</code>).",
                self.build_main_keyboard()
            ))
            return

        await self.ensure_subscribed(asset)

        self.trade_seq += 1
        entry_price = self.latest_prices.get(asset)
        now_srv = self.get_server_now()
        if trade_minute > 0:
            close_ts = float(trade_minute + duration_sec) + SERVER_CLOCK_OFFSET
        else:
            close_ts = now_srv + duration_sec + MARTINGALE_OFFSET

        sig_sym = self.format_signal_symbol(asset)
        dir_text = "🟢 CALL UP 📈" if direction == "call" else "🔴 PUT DOWN 📉"

        if is_cont_entry:
            cont_msg = (
                f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
                f"┃ 🔄 <b>مواصلة النموذج (دخول عكسي)</b>\n"
                f"┃ 🏛 <code>{sig_sym}</code>\n"
                f"┃ ⏱ Expiry  M1\n"
                f"┃ {dir_text}\n"
                f"╰━━━━━━━━━━━━━━━╯"
            )
            signal_uid = self.enqueue_new_signal(cont_msg)
        elif p_idx == 0 and not is_draw_retry and trade_source not in ("FUTURE", "JOCKER15M", "JOCKER1M", "THUGURAT"):
            confirm_msg = (
                f"🚀 <b>تم تأكيد الدخول في الصفقة ✅</b>\n"
                f"🏛 <code>{sig_sym}</code> | {dir_text}"
            )
            self.enqueue_signal_reply(signal_uid, confirm_msg)

        trade_obj = {
            "trade_id": self.trade_seq,
            "asset": asset,
            "direction": direction,
            "g_idx": g_idx,
            "p_idx": p_idx,
            "trade_minute": trade_minute,
            "close_ts": close_ts,
            "entry_price": entry_price,
            "price_confirmed": False,
            "amount": amount,
            "cycle_base": cycle_base,
            "signal_uid": signal_uid,
            "is_cont": is_cont_entry,
            "source": trade_source,
            "duration_sec": duration_sec,
            # --- تأكيد الدخول من المنصة ---
            "req_id": None,
            "order_confirmed": False,
            "order_id": None,
            "order_failed": False,
            "fail_reason": "",
            "retry_count": 0,
            "entry_srv": now_srv,
            "is_service": trade_source in ("FUTURE", "JOCKER15M", "JOCKER1M", "THUGURAT"),
        }
        self.active_trades.append(trade_obj)
        self.refresh_mode_state()

        if trade_source == "FUTURE":
            self.future_total_turnover += amount
        elif trade_source == "JOCKER15M":
            self.jocker_total_turnover += amount
        elif trade_source == "JOCKER1M":
            self.jocker1m_total_turnover += amount
        elif trade_source == "THUGURAT":
            self.thugurat_total_turnover += amount
        else:
            self.total_turnover += amount
        self.current_cycle_spent += amount
        self._save_bot_state()

        await self._send_order(trade_obj)

        mode_tag = "DEMO" if self.is_demo_mode else "LIVE"
        src_tag = trade_source
        tag_note = " (إعادة بعد تعادل ⚖️)" if is_draw_retry else (" (مواصلة النموذج 🔄)" if is_cont_entry else "")
        log(
            "TRADE_EXEC",
            f"⚡ تنفيذ [{src_tag}|{mode_tag}]{tag_note} | {sig_sym} | {dir_text} | المبلغ: ${amount} | "
            f"سعر الفتح: {entry_price} | [محاولة {g_idx + 1}/{len(ladder)}]"
        )
        return trade_obj

    def _trade_alive(self, trade: dict) -> bool:
        return any(t is trade for t in self.active_trades)

    async def _send_order(self, trade: dict):
        """يرسل أمر الفتح للمنصة (يُستخدم أيضًا في إعادة المحاولة)."""
        self.trade_seq += 1
        trade["req_id"] = int(time.time() * 1000) + self.trade_seq
        trade["order_sent_at"] = time.time()
        payload = {
            "asset": trade["asset"],
            "amount": trade["amount"],
            "action": trade["direction"],
            "isDemo": 1 if self.is_demo_mode else 0,
            "requestId": trade["req_id"],
            "optionType": 100,
            "time": int(trade.get("duration_sec") or TRADE_DURATION),
        }
        await self.ws.send(f'42["openOrder",{json.dumps(payload)}]')

    async def _retry_entry(self, trade: dict):
        """إعادة محاولة الدخول عدة مرات خلال أول ~15 ثانية إذا رفضت المنصة الأمر."""
        if not self.entry_retry_enabled:
            return
        if id(trade) in self._retrying_trades:
            return
        self._retrying_trades.add(id(trade))
        try:
            deadline = float(trade.get("entry_srv") or 0) + float(self.entry_retry_window)
            while self._trade_alive(trade) and not trade.get("order_confirmed") and self.is_running:
                if self.get_server_now() > deadline:
                    break
                if int(trade.get("retry_count", 0)) >= 10:
                    break
                await asyncio.sleep(float(self.entry_retry_interval))
                if not self._trade_alive(trade) or trade.get("order_confirmed"):
                    break
                if not self.ws or not self.authenticated:
                    break
                trade["retry_count"] = int(trade.get("retry_count", 0)) + 1
                try:
                    await self._send_order(trade)
                    self.diag("ORDER_RETRY", f"محاولة {trade['retry_count']} لإعادة دخول {trade['asset']}")
                except Exception as e:
                    self.diag("ORDER_RETRY_ERR", f"{trade['asset']}: {str(e)[:60]}")
                    break
        finally:
            self._retrying_trades.discard(id(trade))

    def _on_order_failed(self, data: dict):
        """عند رفض المنصة للدخول: لا نحتسبها خسارة، ونعيد المحاولة إن كان الإعداد مفعّلًا."""
        try:
            data = data or {}
            req = data.get("requestId") or data.get("request_id") or data.get("requestID")
            asset = data.get("asset")
            trade = None
            if req is not None:
                for t in reversed(self.active_trades):
                    if str(t.get("req_id")) == str(req):
                        trade = t
                        break
            if trade is None and asset:
                for t in reversed(self.active_trades):
                    if t["asset"] == asset and not t.get("order_confirmed"):
                        trade = t
                        break
            reason = data.get("error") or data.get("message") or data.get("description") or "رفض من المنصة"
            if trade is None:
                self.diag("ORDER_FAIL", f"رفض دخول بدون صفقة مطابقة: {str(data)[:70]}")
                return
            trade["order_failed"] = True
            trade["fail_reason"] = str(reason)[:120]
            self.diag("ORDER_FAIL", f"{trade['asset']} | {trade['fail_reason']}")
            if trade.get("is_service"):
                asyncio.create_task(self._retry_entry(trade))
        except Exception as e:
            self.diag("ORDER_FAIL_ERR", str(e)[:80])

    async def _finalize_not_executed(self, trade: dict, reason: str):
        """إنهاء صفقة لم تُفتح فعلًا: لا نتيجة خسارة، وعدّاد «غير منفذة»، وإشعار في القناة."""
        if self._trade_alive(trade):
            self.active_trades.remove(trade)
        src = trade.get("source", "CHESS")
        if src in self.service_not_executed:
            self.service_not_executed[src] = int(self.service_not_executed.get(src, 0)) + 1
        amount = float(trade.get("amount") or 0)
        if src == "FUTURE":
            self.future_total_turnover = max(0.0, self.future_total_turnover - amount)
        elif src == "JOCKER15M":
            self.jocker_total_turnover = max(0.0, self.jocker_total_turnover - amount)
        elif src == "JOCKER1M":
            self.jocker1m_total_turnover = max(0.0, self.jocker1m_total_turnover - amount)
        elif src == "THUGURAT":
            self.thugurat_total_turnover = max(0.0, self.thugurat_total_turnover - amount)
        self.current_cycle_spent = max(0.0, self.current_cycle_spent - amount)
        self._save_bot_state()
        sym = self.format_signal_symbol(trade["asset"])
        entry_str = self._trade_entry_str(trade)
        title = {"FUTURE": "الإشارات المستقبلية", "JOCKER1M": "جوكر 1 دقيقة",
                 "JOCKER15M": "جوكر 15 دقيقة", "THUGURAT": "الثغرات"}.get(src, src)
        text = (
            f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
            f"┃ 🃏 <b>{title}</b>\n"
            f"┃ 🏛 <code>{sym}</code> | ⏰ <code>{entry_str}</code> [UTC+3]\n"
            f"┃ ⚠️ <b>لم يتم التنفيذ — {reason}</b>\n"
            f"╰━━━━━━━━━━━━━━━╯"
        )
        self.enqueue_signal_reply(trade.get("signal_uid"), text)
        self.diag("NOT_EXEC", f"{sym} {entry_str} — {reason}")

    def evaluate_trade_result(self, trade: dict) -> str:
        asset = trade["asset"]
        direction = trade["direction"]
        current_price = self.latest_prices.get(asset)
        entry_price = trade["entry_price"]

        if current_price is not None and entry_price is not None:
            if current_price == entry_price:
                return "DRAW"
            if direction == "put":
                return "WIN" if current_price < entry_price else "LOSS"
            else:
                return "WIN" if current_price > entry_price else "LOSS"

        candle = self.candles.get(asset, {}).get(trade["trade_minute"])
        if candle is not None:
            if candle["close"] == candle["open"]:
                return "DRAW"
            if direction == "put":
                return "WIN" if candle["close"] < candle["open"] else "LOSS"
            else:
                return "WIN" if candle["close"] > candle["open"] else "LOSS"

        return "LOSS"

    async def precision_entry_watcher(self):
        while True:
            if not self.is_running or (not self.locked_candidates and not self.active_trades and not self.future_pending_queue and not self.jocker_pending_queue and not self.jocker1m_pending_queue and not self.thugurat_pending_queue):
                await asyncio.sleep(0.02)
                continue

            if self.check_and_enforce_limits():
                await asyncio.sleep(0.02)
                continue

            now_utc = time.time()
            server_now = self.get_server_now()

            # 2.0) صفقات خدمة لم يتأكد دخولها من المنصة → «لم يتم التنفيذ» (ليست خسارة)
            for _tr in list(self.active_trades):
                if not _tr.get("is_service"):
                    continue
                if _tr.get("order_confirmed") or _tr.get("price_confirmed"):
                    continue
                if not (_tr.get("order_failed") or _tr.get("entry_price") is None):
                    continue
                _deadline = float(_tr.get("entry_srv") or 0) + float(self.entry_retry_window)
                if self.get_server_now() > _deadline:
                    await self._finalize_not_executed(_tr, "السوق مغلق / خطأ المنصة")

            deadlines = []
            if self.active_trades:
                deadlines.append(min((t["close_ts"] - self.entry_lead_seconds) - server_now for t in self.active_trades))
            if self.locked_candidates:
                earliest_minute = min(c["target_minute"] for c in self.locked_candidates)
                deadlines.append((earliest_minute + 60.0 + SERVER_CLOCK_OFFSET - self.entry_lead_seconds) - server_now)
            if self.future_pending_queue:
                earliest_fut = min(f["entry_epoch_utc"] + self.future_entry_delay for f in self.future_pending_queue)
                deadlines.append(earliest_fut - now_utc)
            if self.jocker_pending_queue:
                earliest_joc = min(j["entry_epoch_utc"] + self.jocker_entry_delay for j in self.jocker_pending_queue)
                deadlines.append(earliest_joc - now_utc)
            if self.thugurat_pending_queue:
                earliest_thg = min(t["entry_epoch_utc"] for t in self.thugurat_pending_queue)
                deadlines.append(earliest_thg - now_utc)

            if not deadlines:
                await asyncio.sleep(0.02)
                continue
            min_remaining = min(deadlines)
            if min_remaining > 1.5:
                await asyncio.sleep(0.02)
                continue
            elif min_remaining > self.entry_lead_seconds:
                await asyncio.sleep(0.0005)
                continue

            # ========================================================
            # 1) فحص الصفقات النشطة التي حان إغلاقها الآن (للشطرنج وقناة الإشارات)
            # ========================================================
            if self.active_trades:
                due_trades = [t for t in self.active_trades if (t["close_ts"] - server_now) <= self.entry_lead_seconds]

                for trade in due_trades:
                    if not self.is_running:
                        break
                    if trade in self.active_trades:
                        self.active_trades.remove(trade)

                    asset = trade["asset"]
                    sig_sym = self.format_signal_symbol(asset)
                    sig_uid = trade["signal_uid"]
                    direction = trade["direction"]
                    g_idx = trade["g_idx"]
                    p_idx = trade["p_idx"]
                    won_amount = trade["amount"]
                    trade_cycle_base = trade["cycle_base"]
                    is_cont = trade["is_cont"]
                    t_source = trade.get("source", "CHESS")
                    t_dur = int(trade.get("duration_sec", TRADE_DURATION))

                    if trade.get("is_service") and not (trade.get("order_confirmed") or trade.get("price_confirmed")):
                        # صفقة لم يؤكدها السوق: لا تُقيَّم ولا تُحتسب خسارة
                        await self._finalize_not_executed(trade, "السوق مغلق / خطأ المنصة")
                        continue

                    result = self.evaluate_trade_result(trade)
                    attempt_num = g_idx + 1
                    sup_num = to_superscript(attempt_num)
                    curr_p = self.latest_prices.get(asset)
                    next_minute = (trade["trade_minute"] or int(server_now // 60) * 60) + 60
                    ladder = self.get_trade_ladder(custom_base=trade_cycle_base, source=t_source)

                    log(
                        "TRADE_CHECK",
                        f"⏱ فحص الصفقة [{t_source}] قبل الإغلاق | {asset} | "
                        f"دخول: {trade['entry_price']} vs حالي: {curr_p} => {result} "
                        f"[محاولة {attempt_num}/{len(ladder)}]"
                    )

                    # أ) حالة الربح (WIN)
                    if result == "WIN":
                        self.record_trade_outcome(sig_sym, is_win=True, attempt_num=attempt_num, trade_source=t_source)
                        if t_source in self._WIN_PREFIX:
                            self._handle_service_win_goal_step(t_source, is_win=True)
                        if t_source in ("JOCKER1M", "JOCKER15M", "THUGURAT"):
                            win_msg = self._service_result_text(
                                t_source, sig_sym, direction, attempt_num, True, self._trade_entry_str(trade)
                            )
                        else:
                            win_msg = (
                                f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
                                f"┃ 🏛 <code>{sig_sym}</code>\n"
                                f"┃ 🏆 <b>WIN{sup_num} ✅</b>\n"
                                f"╰━━━━━━━━━━━━━━━╯"
                            )
                        self.enqueue_signal_reply(sig_uid, win_msg)

                        if not any(t["g_idx"] > 0 for t in self.active_trades):
                            self.global_step_index = 0
                        self.current_cycle_spent = 0.0

                        if self.boost_enabled and self.in_boost_recovery and self.boost_mode == "TRADES":
                            self.boost_wins_done += 1
                            if self.boost_wins_done >= self.boost_target_wins:
                                orig_b = self.get_current_entry_base(source=t_source)
                                log("BOOST_DONE", f"🎉 اكتملت صفقات التعزيز الناجحة ({self.boost_wins_done}/{self.boost_target_wins})!")
                                self.reset_boost_state(reset_peak=False)
                                asyncio.create_task(self.send_admin(
                                    f"🎉 <b>اكتمل عدد صفقات التعزيز الناجحة ({self.boost_wins_done}/{self.boost_target_wins})!</b>\n"
                                    f"💵 عاد المبلغ الأساسي تلقائيًا إلى <b>${self.get_current_entry_base(source=t_source):g}</b>."
                                ))
                            else:
                                log("BOOST_PROG", f"🛡️ تقدم التعزيز: تم إنجاز {self.boost_wins_done}/{self.boost_target_wins} صفقات ناجحة")

                        if t_source == "CHESS" and self.continuation_enabled and attempt_num == 1 and not is_cont and self.is_running:
                            eligible, _ = self.is_pair_eligible(asset)
                            if eligible:
                                opp_dir = "call" if direction == "put" else "put"
                                log("CONT_EXEC", f"🔄 تفعيل مواصلة النموذج على {sig_sym} — دخول عكسي ({opp_dir.upper()})")
                                await self.open_trade(
                                    asset,
                                    opp_dir,
                                    g_idx=0,
                                    p_idx=0,
                                    trade_minute=next_minute,
                                    signal_uid=None,
                                    is_cont_entry=True,
                                    cycle_base=None,
                                    trade_source="CHESS"
                                )
                        continue

                    # ب) حالة التعادل (DRAW)
                    if result == "DRAW":
                        self.current_cycle_spent -= won_amount
                        log("DRAW", f"⚖️ تعادل على {sig_sym} — إعادة الدخول بنفس المبلغ (${won_amount}) دون تدبيل.")
                        await self.open_trade(
                            asset,
                            direction,
                            g_idx=g_idx,
                            p_idx=p_idx,
                            trade_minute=(int(server_now // 60) * 60),
                            signal_uid=sig_uid,
                            is_draw_retry=True,
                            is_cont_entry=is_cont,
                            cycle_base=trade_cycle_base,
                            trade_source=t_source,
                            duration_sec=t_dur
                        )
                        continue

                    # ج) حالة الخسارة (LOSS)
                    if self.check_and_enforce_limits():
                        break

                    # معالجة خسارة وتدبيل صفقات الخدمات الخارجية (المستقبلية / جوكر 15 / جوكر 1 / الثغرات)
                    if t_source in ("FUTURE", "JOCKER15M", "JOCKER1M", "THUGURAT"):
                        next_g_idx = g_idx + 1
                        if next_g_idx < len(ladder) and self.is_running and self.svc_enabled.get(t_source, True):
                            mtg_start_min = 0 if t_source == "THUGURAT" else ((int(server_now // 60) * 60) if t_dur > 60 else next_minute)
                            await self.open_trade(
                                asset,
                                direction,
                                g_idx=next_g_idx,
                                p_idx=next_g_idx,
                                trade_minute=mtg_start_min,
                                signal_uid=sig_uid,
                                cycle_base=trade_cycle_base,
                                trade_source=t_source,
                                duration_sec=t_dur
                            )
                        else:
                            self.record_trade_outcome(sig_sym, is_win=False, attempt_num=attempt_num, trade_source=t_source)
                            if t_source in self._WIN_PREFIX:
                                self._handle_service_win_goal_step(t_source, is_win=False)
                            if t_source in ("JOCKER1M", "JOCKER15M", "THUGURAT"):
                                loss_msg = self._service_result_text(
                                    t_source, sig_sym, direction, attempt_num, False, self._trade_entry_str(trade)
                                )
                            else:
                                loss_msg = (
                                    f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
                                    f"┃ 🏛 <code>{sig_sym}</code>\n"
                                    f"┃ ❌ <b>LOSS</b>\n"
                                    f"╰━━━━━━━━━━━━━━━╯"
                                )
                            self.enqueue_signal_reply(sig_uid, loss_msg)
                            if self.boost_enabled and not self.in_boost_recovery:
                                self.in_boost_recovery = True
                                self.boost_wins_done = 0
                                if self.peak_balance is None and self.account_balance is not None:
                                    self.peak_balance = float(self.account_balance)
                                orig_b = self.get_current_entry_base(source=t_source)
                                self.effective_base_amount = orig_b + self.boost_increment
                                self._notify_boost_activated()
                            self.current_cycle_spent = 0.0
                        continue

                    # معالجة خسارة وتدبيل استراتيجية الشطرنج (CHESS)
                    if not self.martingale_enabled:
                        self.record_trade_outcome(sig_sym, is_win=False, attempt_num=1, trade_source="CHESS")
                        loss_msg = (
                            f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
                            f"┃ 🏛 <code>{sig_sym}</code>\n"
                            f"┃ ❌ <b>LOSS</b>\n"
                            f"╰━━━━━━━━━━━━━━━╯"
                        )
                        self.enqueue_signal_reply(sig_uid, loss_msg)

                        if self.boost_enabled and not self.in_boost_recovery:
                            self.in_boost_recovery = True
                            self.boost_wins_done = 0
                            if self.peak_balance is None and self.account_balance is not None:
                                self.peak_balance = float(self.account_balance)
                            self.effective_base_amount = self.base_amount + self.boost_increment
                            self._notify_boost_activated()

                        self.current_cycle_spent = 0.0
                        continue

                    next_g_idx = g_idx + 1
                    next_p_idx = p_idx + 1

                    if next_g_idx >= self.global_steps:
                        self.record_trade_outcome(sig_sym, is_win=False, attempt_num=attempt_num, trade_source="CHESS")
                        loss_msg = (
                            f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
                            f"┃ 🏛 <code>{sig_sym}</code>\n"
                            f"┃ ❌ <b>LOSS</b>\n"
                            f"╰━━━━━━━━━━━━━━━╯"
                        )
                        self.enqueue_signal_reply(sig_uid, loss_msg)

                        if self.boost_enabled and not self.in_boost_recovery:
                            self.in_boost_recovery = True
                            self.boost_wins_done = 0
                            if self.peak_balance is None and self.account_balance is not None:
                                self.peak_balance = float(self.account_balance)
                            self.effective_base_amount = self.base_amount + self.boost_increment
                            self._notify_boost_activated()

                        self.current_cycle_spent = 0.0
                        self.global_step_index = 0
                        if next_p_idx < self.pair_steps and self.is_running:
                            await self.open_trade(
                                asset, direction,
                                g_idx=0, p_idx=next_p_idx,
                                trade_minute=next_minute,
                                signal_uid=sig_uid,
                                cycle_base=None,
                                trade_source="CHESS"
                            )
                    else:
                        if next_p_idx < self.pair_steps and self.is_running:
                            self.global_step_index = next_g_idx
                            await self.open_trade(
                                asset, direction,
                                g_idx=next_g_idx, p_idx=next_p_idx,
                                trade_minute=next_minute,
                                signal_uid=sig_uid,
                                is_cont_entry=is_cont,
                                cycle_base=trade_cycle_base,
                                trade_source="CHESS"
                            )
                        else:
                            self.global_step_index = next_g_idx
                            self.pending_martingale_steps.append((next_g_idx, trade_cycle_base))
                            log(
                                "PAIR_SWITCH",
                                f"اكتمال {self.pair_steps} محاولات على {sig_sym} — ترحيل التدبيل إلى الخطوة {next_g_idx + 1}/{self.global_steps} (أساس الدورة: ${trade_cycle_base:g})"
                            )

            # ========================================================
            # 2.8) تنفيذ الإشارات المستقبلية (FUTURE) في وقتها الدقيق (يدعم عدة صفقات في نفس اللحظة)
            # ========================================================
            if self.future_pending_queue and self.is_running and self.svc_enabled.get("FUTURE", False):
                due_futures = [f for f in self.future_pending_queue if now_utc >= (f["entry_epoch_utc"] + self.future_entry_delay)]
                for f_item in due_futures:
                    if f_item in self.future_pending_queue:
                        self.future_pending_queue.remove(f_item)
                    if not self.is_running or self.check_and_enforce_limits():
                        break
                    if (now_utc - f_item["entry_epoch_utc"]) > 8.0:
                        log("FUTURE_LATE", f"تجاهل إشارة مستقبلية متأخرة: {f_item['asset']} ({f_item['entry_time_utc3_str']})")
                        continue

                    asset = self.resolve_signal_asset(f_item["base_code"], f_item["is_otc"])
                    sig_sym_clean = self.format_signal_symbol(asset)
                    dir_line = "┃ 🔴 <b>PUT DOWN 📉</b>" if f_item["direction"] == "put" else "┃ 🟢 <b>CALL UP 📈</b>"
                    fut_card = (
                        f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
                        f"┃ 🗓️ <b>إشارة مستقبلية ({f_item['duration_label']})</b>\n"
                        f"┃ 🏛 <code>{sig_sym_clean}</code>\n"
                        f"┃ ⏰ Entry  <code>{f_item['entry_time_utc3_str']}</code> [UTC+3]\n"
                        f"┃ ⏱ Expiry  M{f_item['duration_sec'] // 60}\n"
                        f"{dir_line}\n"
                        f"╰━━━━━━━━━━━━━━━╯"
                    )
                    posted_uid = self.enqueue_new_signal(fut_card)
                    exact_candle_start = (int(f_item["entry_epoch_utc"] // 60) * 60) + int(round(self.server_hour_shift))
                    log("FUTURE_EXEC", f"🗓️ تنفيذ إشارة مستقبلية {sig_sym_clean} ({f_item['duration_label']}) الساعة {f_item['entry_time_utc3_str']}")
                    await self.open_trade(
                        asset,
                        f_item["direction"],
                        g_idx=0,
                        p_idx=0,
                        trade_minute=exact_candle_start,
                        signal_uid=posted_uid,
                        cycle_base=self.get_current_entry_base(source="FUTURE"),
                        trade_source="FUTURE",
                        duration_sec=f_item["duration_sec"]
                    )
                self.refresh_mode_state()

            # ========================================================
            # 2.9) تنفيذ إشارات قناة Jocker15M (مدة ثابتة 15M — البطاقة نُشرت عند الاستلام)
            # ========================================================
            if self.jocker_pending_queue and self.is_running and self.svc_enabled.get("JOCKER15M", False):
                due_jockers = [j for j in self.jocker_pending_queue if now_utc >= (j["entry_epoch_utc"] + self.jocker_entry_delay)]
                for j_item in due_jockers:
                    if j_item in self.jocker_pending_queue:
                        self.jocker_pending_queue.remove(j_item)
                    if not self.is_running or self.check_and_enforce_limits():
                        break
                    if (now_utc - j_item["entry_epoch_utc"]) > 10.0:
                        log("JOCKER_LATE", f"تجاهل إشارة Jocker15M متأخرة ({j_item['entry_time_utc3_str']}) — تأخر التنفيذ {int(now_utc - j_item['entry_epoch_utc'])}ث")
                        continue

                    asset = self.resolve_signal_asset(j_item["base_code"], j_item["is_otc"])
                    await self.ensure_subscribed(asset)
                    gate = self.pair_gate_reason(asset, "JOCKER15M")
                    if gate:
                        log("JOCKER_GATE", f"رفض إشارة Jocker15M على {asset}: {gate}")
                        continue

                    posted_uid = j_item.get("signal_uid")
                    if posted_uid is None:
                        posted_uid = self.enqueue_new_signal(self.build_service_signal_card("JOCKER15M", j_item))
                    exact_candle_start = (int(j_item["entry_epoch_utc"] // 60) * 60) + int(round(self.server_hour_shift))
                    log("JOCKER_EXEC", f"🃏 تنفيذ إشارة Jocker15M على {self.format_signal_symbol(asset)} الساعة {j_item['entry_time_utc3_str']}")
                    _t15 = await self.open_trade(
                        asset,
                        j_item["direction"],
                        g_idx=0,
                        p_idx=0,
                        trade_minute=exact_candle_start,
                        signal_uid=posted_uid,
                        cycle_base=self.get_current_entry_base(source="JOCKER15M"),
                        trade_source="JOCKER15M",
                        duration_sec=int(j_item.get("duration_sec") or 900)
                    )
                    if _t15 is not None:
                        self._svc_stat("JOCKER15M", "executed")
                self.refresh_mode_state()

            # ========================================================
            # 2.97) تنفيذ إشارات الثغرات (THUGURAT — دخول فوري بمدة الرسالة)
            # ========================================================
            if self.thugurat_pending_queue and self.is_running and self.svc_enabled.get("THUGURAT", False):
                due_thg = [t for t in self.thugurat_pending_queue if now_utc >= t["entry_epoch_utc"]]
                for t_item in due_thg:
                    if t_item in self.thugurat_pending_queue:
                        self.thugurat_pending_queue.remove(t_item)
                    if not self.is_running or self.check_and_enforce_limits():
                        break
                    if (now_utc - t_item["entry_epoch_utc"]) > 20.0:
                        log("THUGURAT_LATE", f"تجاهل إشارة ثغرات متأخرة: {t_item['entry_time_utc3_str']}")
                        continue

                    # السوق الحقيقي فقط: نستخدم رمز الزوج كما هو بلا أي تحويل إلى OTC
                    asset = t_item["base_code"]
                    await self.ensure_subscribed(asset)
                    gate = self.pair_gate_reason(asset, "THUGURAT")
                    if gate:
                        log("THUGURAT_GATE", f"رفض إشارة الثغرات على {asset}: {gate}")
                        continue

                    sig_sym_clean = self.format_signal_symbol(asset)
                    dir_line = "┃ 🔴 <b>PUT DOWN 📉</b>" if t_item["direction"] == "put" else "┃ 🟢 <b>CALL UP 📈</b>"
                    thg_card = (
                        f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
                        f"┃ 🕳️ <b>إشارة الثغرات ({t_item['duration_label']})</b>\n"
                        f"┃ 🏛 <code>{sig_sym_clean}</code>\n"
                        f"┃ ⏰ Entry  <code>{t_item['entry_time_utc3_str']}</code> [UTC+3]\n"
                        f"┃ ⏱ Expiry  {t_item['duration_label']}\n"
                        f"{dir_line}\n"
                        f"╰━━━━━━━━━━━━━━━╯"
                    )
                    posted_uid = self.enqueue_new_signal(thg_card)
                    log("THUGURAT_EXEC", f"🕳️ تنفيذ صفقة الثغرات {sig_sym_clean} ({t_item['duration_label']}) فورًا")
                    _tthg = await self.open_trade(
                        asset,
                        t_item["direction"],
                        g_idx=0,
                        p_idx=0,
                        trade_minute=0,
                        signal_uid=posted_uid,
                        cycle_base=self.get_current_entry_base(source="THUGURAT"),
                        trade_source="THUGURAT",
                        duration_sec=int(t_item["duration_sec"])
                    )
                    if _tthg is not None:
                        self._svc_stat("THUGURAT", "executed")
                self.refresh_mode_state()

            # ========================================================
            # 3) فحص الأزواج المجهّزة في قائمة الانتظار (وضع الشطرنج)
            # ========================================================
            if self.locked_candidates and self.is_running and self.bot_engine_mode == "CHESS":
                if self.check_and_enforce_limits():
                    continue

                earliest_minute = min(c["target_minute"] for c in self.locked_candidates)
                cand_remaining = (earliest_minute + 60.0 + SERVER_CLOCK_OFFSET) - server_now

                if cand_remaining <= self.entry_lead_seconds:
                    due_candidates = [c for c in self.locked_candidates if c["target_minute"] <= earliest_minute]
                    future_candidates = [c for c in self.locked_candidates if c["target_minute"] > earliest_minute]

                    selected_to_enter = []
                    max_to_open = min(self.max_concurrent_trades, self.max_locked_pairs)

                    if self.martingale_enabled and self.pending_martingale_steps:
                        planned_step = self.pending_martingale_steps[0][0]
                        planned_base = self.pending_martingale_steps[0][1]
                    elif self.martingale_enabled and not any(t["g_idx"] > 0 for t in self.active_trades):
                        planned_step = self.global_step_index
                        planned_base = self.get_current_entry_base(source="CHESS")
                    else:
                        planned_step = 0
                        planned_base = self.get_current_entry_base(source="CHESS")

                    planned_ladder = self.get_trade_ladder(custom_base=planned_base, source="CHESS")
                    planned_amt = planned_ladder[planned_step % len(planned_ladder)]

                    rem_profit_needed = self.get_remaining_profit_needed()
                    rem_loss_allowed = self.get_remaining_loss_allowance()
                    accumulated_expected_profit = 0.0
                    accumulated_risk_amount = 0.0

                    for cand in due_candidates:
                        asset = cand["asset"]
                        sig_sym = self.format_signal_symbol(asset)
                        sig_uid = cand["signal_uid"]
                        direction = cand["direction"]
                        target_min = cand["target_minute"]
                        rank = cand["rank"]

                        if rem_profit_needed is not None and rem_profit_needed > 0 and accumulated_expected_profit >= (rem_profit_needed - 1e-6):
                            log("SMART_PROFIT_CAP", f"🎯 إلغاء [#{rank}] {sig_sym}: الصفقات المختارة (${accumulated_expected_profit:.2f} ربح متوقع) تكفي لبلوغ المتبقي للحد (${rem_profit_needed:.2f}).")
                            self.enqueue_signal_reply(
                                sig_uid,
                                f"⚪ <b>تم إلغاء الإشارة (الاكتفاء بالقدر اللازم لبلوغ حد الربح)</b>\n"
                                f"🏛 <code>{sig_sym}</code>"
                            )
                            continue

                        if rem_loss_allowed is not None and (accumulated_risk_amount + planned_amt) > (rem_loss_allowed + 1e-6):
                            log("SMART_LOSS_CAP", f"🛑 إلغاء [#{rank}] {sig_sym}: دخولها (${planned_amt}) سيتجاوز المتبقي من حد الخسارة (${rem_loss_allowed:.2f}).")
                            self.enqueue_signal_reply(
                                sig_uid,
                                f"⚪ <b>تم إلغاء الإشارة (حماية حد الخسارة المتبقي)</b>\n"
                                f"🏛 <code>{sig_sym}</code>"
                            )
                            continue

                        if len(selected_to_enter) >= max_to_open:
                            log("MULTI_LIMIT", f"إلغاء [#{rank}] {sig_sym} لاكتمال الحد المسموح للصفقات المتزامنة ({max_to_open}).")
                            self.enqueue_signal_reply(
                                sig_uid,
                                f"⚪ <b>تم إلغاء الإشارة (اكتمل عدد الصفقات المتزامنة {max_to_open})</b>\n"
                                f"🏛 <code>{sig_sym}</code>"
                            )
                            continue

                        eligible, payout = self.is_pair_eligible(asset)
                        if not eligible:
                            log("SKIP_PAYOUT", f"[#{rank}] انخفض عائد {asset} إلى {payout}% — إلغاء الإشارة")
                            self.enqueue_signal_reply(
                                sig_uid,
                                f"⚪ <b>تم إلغاء الإشارة</b>\n"
                                f"🏛 <code>{sig_sym}</code>"
                            )
                            continue

                        target_candle = self.candles.get(asset, {}).get(target_min)
                        if not target_candle:
                            log("SKIP_DATA", f"[#{rank}] فقدان بيانات شمعة {asset} — إلغاء الإشارة")
                            self.enqueue_signal_reply(
                                sig_uid,
                                f"⚪ <b>تم إلغاء الإشارة</b>\n"
                                f"🏛 <code>{sig_sym}</code>"
                            )
                            continue

                        live_color = candle_color(target_candle["open"], target_candle["close"])
                        condition_met = (
                            (direction == "put" and live_color == "GREEN") or
                            (direction == "call" and live_color == "RED")
                        )

                        ind_ok, ind_reason = (True, "متوقف")
                        if condition_met and self.indicators_enabled:
                            ind_ok, ind_reason = self.check_indicators(asset, direction, is_pre_close=True)

                        log(
                            "PRE_CLOSE",
                            f"⏱ فحص [#{rank}] قبل الإغلاق بـ {max(0.0, cand_remaining):.3f}ث | {asset} | "
                            f"{color_label(live_color)} | المؤشرات: {ind_reason} => "
                            f"{'دخول ✅' if (condition_met and ind_ok) else 'إلغاء ❌'}"
                        )

                        if condition_met and ind_ok:
                            selected_to_enter.append(cand)
                            expected_win_profit = planned_amt * (payout / 100.0)
                            accumulated_expected_profit += expected_win_profit
                            accumulated_risk_amount += planned_amt
                        else:
                            cancel_note = f" ({ind_reason})" if (condition_met and not ind_ok) else ""
                            self.enqueue_signal_reply(
                                sig_uid,
                                f"⚪ <b>تم إلغاء الإشارة{cancel_note}</b>\n"
                                f"🏛 <code>{sig_sym}</code>"
                            )

                    if selected_to_enter:
                        for other in future_candidates:
                            other_sym = self.format_signal_symbol(other["asset"])
                            self.enqueue_signal_reply(
                                other["signal_uid"],
                                f"⚪ <b>تم إلغاء الإشارة</b>\n"
                                f"🏛 <code>{other_sym}</code>"
                            )

                        self.locked_candidates.clear()

                        for cand in selected_to_enter:
                            if not self.is_running:
                                break
                            if self.martingale_enabled:
                                if self.pending_martingale_steps:
                                    step_to_use, carried_base = self.pending_martingale_steps.pop(0)
                                elif not any(t["g_idx"] > 0 for t in self.active_trades):
                                    step_to_use = self.global_step_index
                                    carried_base = None
                                else:
                                    step_to_use = 0
                                    carried_base = None
                            else:
                                step_to_use = 0
                                carried_base = None

                            next_trade_minute = cand["target_minute"] + 60
                            await self.open_trade(
                                cand["asset"],
                                cand["direction"],
                                g_idx=step_to_use,
                                p_idx=0,
                                trade_minute=next_trade_minute,
                                signal_uid=cand["signal_uid"],
                                cycle_base=carried_base,
                                trade_source="CHESS"
                            )
                    else:
                        if future_candidates:
                            self.locked_candidates = future_candidates
                        else:
                            self.locked_candidates.clear()
                            if not self.active_trades:
                                self.switch_pair_keep_global("لم تستوفِ أي من الأزواج الممسوكة الشرط")

            self.refresh_mode_state()

    def _notify_boost_activated(self):
        cur_b = self.get_current_entry_base()
        if self.boost_mode == "CAPITAL":
            peak_txt = f"${format_money(self.peak_balance)}" if self.peak_balance is not None else "غير متاح"
            bal_txt = f"${format_money(self.account_balance)}" if self.account_balance is not None else "—"
            log(
                "BOOST_UP",
                f"🛡️ تفعيل التعزيز للصفقات الجديدة (قمة الرصيد)! الأساسي المعزّز: ${cur_b:g} | الرصيد: {bal_txt} / القمة: {peak_txt}"
            )
            asyncio.create_task(self.send_admin(
                f"🛡️ <b>تم تفعيل التعزيز للصفقات الجديدة (قمة الرصيد)!</b>\n"
                f"💵 المبلغ الأساسي الجديد: <b>${cur_b:g}</b> (يُطبَّق على الصفقات الجديدة فقط)\n"
                f"💰 الرصيد الفعلي: <code>{bal_txt}</code> ⬅️ القمة المستهدفة: <code>{peak_txt}</code>"
            ))
        else:
            log(
                "BOOST_UP",
                f"🛡️ تفعيل التعزيز للصفقات الجديدة (عدد صفقات)! الأساسي المعزّز: ${cur_b:g} | الهدف: {self.boost_target_wins} صفقات ناجحة"
            )
            asyncio.create_task(self.send_admin(
                f"🛡️ <b>تم تفعيل التعزيز للصفقات الجديدة (عدد صفقات)!</b>\n"
                f"💵 المبلغ الأساسي الجديد: <b>${cur_b:g}</b> (يُطبَّق على الصفقات الجديدة فقط)\n"
                f"🏆 المطلوب: <code>{self.boost_target_wins} صفقات ناجحة</code> للعودة للأساسي الأصلي."
            ))

    async def process_market_logic(self, asset: str, force_print: bool = False):
        if not self.is_running or not self.svc_enabled.get("CHESS", False):
            return

        if self.check_and_enforce_limits():
            return

        locked_assets = {c["asset"] for c in self.locked_candidates}
        active_assets = {t["asset"] for t in self.active_trades}
        if asset not in self.get_active_scan_pairs() and asset not in locked_assets and asset not in active_assets:
            return

        eligible, payout = self.is_pair_eligible(asset)
        if not eligible:
            return

        self.print_five_candles(asset, force=force_print)

        can_capture_more = (
            len(self.locked_candidates) < self.max_locked_pairs
            and (self.fast_mode or not self.active_trades)
        )

        if can_capture_more:
            if asset in locked_assets or asset in active_assets:
                return

            if self.sixth_candle_enabled:
                data6 = self.get_last_six(asset)
                if data6 is None:
                    return
                (m5, m4, m3, m2, m1, m_open), (c5, c4, c3, c2, c1, c_open) = data6
                minutes_seq = (m5, m4, m3, m2, m1, m_open)
                is_put_pattern = (c5 == "GREEN" and c4 == "RED" and c3 == "RED" and c2 == "GREEN" and c1 == "RED")
                is_call_pattern = (c5 == "RED" and c4 == "GREEN" and c3 == "GREEN" and c2 == "RED" and c1 == "GREEN")
                candle_tag = " [6 شموع]"
            else:
                data5 = self.get_last_five(asset)
                if data5 is None:
                    return
                (m4, m3, m2, m1, m_open), (c4, c3, c2, c1, c_open) = data5
                minutes_seq = (m4, m3, m2, m1, m_open)
                is_put_pattern = (c4 == "RED" and c3 == "RED" and c2 == "GREEN" and c1 == "RED")
                is_call_pattern = (c4 == "GREEN" and c3 == "GREEN" and c2 == "RED" and c1 == "GREEN")
                candle_tag = ""

            server_now = self.get_server_now()
            if (m_open + 60.0 + SERVER_CLOCK_OFFSET - server_now) <= (self.entry_lead_seconds + 0.5):
                return

            sig_sym = self.format_signal_symbol(asset)
            real_entry_ts = (m_open + 60) - self.server_hour_shift
            entry_time_str = datetime.fromtimestamp(real_entry_ts, tz=TZ_UTC3).strftime("%H:%M:%S")
            rank = len(self.locked_candidates) + 1
            priority_line = f"┃ 🔢 الأولوية  <b>#{rank}</b>\n" if self.max_locked_pairs > 1 else ""

            if is_put_pattern:
                strict_ok, strict_reason = self.check_strict_chess_candles(asset, minutes_seq)
                if not strict_ok:
                    skip_sig = (m_open, "put", "STRICT", strict_reason)
                    if self.last_ind_skip_log.get(asset) != skip_sig:
                        self.last_ind_skip_log[asset] = skip_sig
                        log("STRICT_CHESS", f"⚔️ تخطي نموذج بيع على {sig_sym}: {strict_reason}")
                    return

                if self.indicators_enabled:
                    ind_ok, ind_reason = self.check_indicators(asset, "put", is_pre_close=False)
                    if not ind_ok:
                        skip_sig = (m_open, "put", "IND", ind_reason)
                        if self.last_ind_skip_log.get(asset) != skip_sig:
                            self.last_ind_skip_log[asset] = skip_sig
                            log("IND_FILTER", f"📊 تخطي نموذج بيع على {sig_sym} بسبب المؤشرات: {ind_reason}")
                        return

                signal_msg = (
                    f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
                    f"{priority_line}"
                    f"┃ 🏛 <code>{sig_sym}</code>\n"
                    f"┃ ⏰ Entry  <code>{entry_time_str}</code> [UTC+3]\n"
                    f"┃ ⏱ Expiry  M1\n"
                    f"┃ 🔴 <b>PUT DOWN 📉</b>\n"
                    f"┃ 📌 إذا أغلقت خضراء 🟢 ⬅️ بيع\n"
                    f"┃ ⚠️ إذا أغلقت حمراء 🔴 ⬅️ لا تدخل\n"
                    f"╰━━━━━━━━━━━━━━━╯"
                )
                sig_uid = self.enqueue_new_signal(signal_msg)
                self.locked_candidates.append({
                    "asset": asset,
                    "direction": "put",
                    "target_minute": m_open,
                    "signal_uid": sig_uid,
                    "rank": rank
                })
                self.refresh_mode_state()
                asyncio.create_task(self.ensure_subscribed(asset))
                log(
                    "LOCK",
                    f"🎯 رصد نموذج بيع{candle_tag} [#{rank}/{self.max_locked_pairs}] على {sig_sym} ({payout}%) | الدخول: {entry_time_str} [UTC+3]"
                )

            elif is_call_pattern:
                strict_ok, strict_reason = self.check_strict_chess_candles(asset, minutes_seq)
                if not strict_ok:
                    skip_sig = (m_open, "call", "STRICT", strict_reason)
                    if self.last_ind_skip_log.get(asset) != skip_sig:
                        self.last_ind_skip_log[asset] = skip_sig
                        log("STRICT_CHESS", f"⚔️ تخطي نموذج شراء على {sig_sym}: {strict_reason}")
                    return

                if self.indicators_enabled:
                    ind_ok, ind_reason = self.check_indicators(asset, "call", is_pre_close=False)
                    if not ind_ok:
                        skip_sig = (m_open, "call", "IND", ind_reason)
                        if self.last_ind_skip_log.get(asset) != skip_sig:
                            self.last_ind_skip_log[asset] = skip_sig
                            log("IND_FILTER", f"📊 تخطي نموذج شراء على {sig_sym} بسبب المؤشرات: {ind_reason}")
                        return

                signal_msg = (
                    f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
                    f"{priority_line}"
                    f"┃ 🏛 <code>{sig_sym}</code>\n"
                    f"┃ ⏰ Entry  <code>{entry_time_str}</code> [UTC+3]\n"
                    f"┃ ⏱ Expiry  M1\n"
                    f"┃ 🟢 <b>CALL UP 📈</b>\n"
                    f"┃ 📌 إذا أغلقت حمراء 🔴 ⬅️ شراء\n"
                    f"┃ ⚠️ إذا أغلقت خضراء 🟢 ⬅️ لا تدخل\n"
                    f"╰━━━━━━━━━━━━━━━╯"
                )
                sig_uid = self.enqueue_new_signal(signal_msg)
                self.locked_candidates.append({
                    "asset": asset,
                    "direction": "call",
                    "target_minute": m_open,
                    "signal_uid": sig_uid,
                    "rank": rank
                })
                self.refresh_mode_state()
                asyncio.create_task(self.ensure_subscribed(asset))
                log(
                    "LOCK",
                    f"🎯 رصد نموذج شراء{candle_tag} [#{rank}/{self.max_locked_pairs}] على {sig_sym} ({payout}%) | الدخول: {entry_time_str} [UTC+3]"
                )

    async def handle_payload(self, event_name: str, data):
        _ev = (event_name or "").lower()
        if ("order" in _ev) and (("error" in _ev) or ("fail" in _ev) or ("reject" in _ev)):
            self._on_order_failed(data if isinstance(data, dict) else {})
            return

        if event_name == "successauth":
            self.authenticated = True
            acc = self.get_active_account()
            mode_label = "التجريبي (Demo)" if self.is_demo_mode else "الحقيقي (Live)"
            log("AUTH", f"تم تأكيد المصادقة للحساب [{acc['name']} | {acc['uid']}] في الوضع {mode_label} ✅")
            return

        if event_name == "updateAssets" and isinstance(data, list):
            self.update_assets_payouts(data)
            return

        if event_name == "successupdateBalance" and isinstance(data, dict):
            msg_is_demo = data.get("isDemo")
            if msg_is_demo is None or bool(msg_is_demo) == self.is_demo_mode:
                new_bal = float(data.get("balance", 0))
                mode_label = "الديمو" if self.is_demo_mode else "الحقيقي"
                log("BALANCE", f"رصيد الحساب ({mode_label}) الحالي: ${format_money(new_bal)}")
                self.update_balance_and_peak(new_bal)
            return

        if event_name == "successopenOrder" and isinstance(data, dict):
            order_asset = data.get("asset")
            open_p = data.get("openPrice")
            req = data.get("requestId") or data.get("request_id")
            trade_conf = None
            if req is not None:
                for t in reversed(self.active_trades):
                    if str(t.get("req_id")) == str(req):
                        trade_conf = t
                        break
            if trade_conf is None:
                for t in reversed(self.active_trades):
                    if t["asset"] == order_asset and not t.get("order_confirmed"):
                        trade_conf = t
                        break
            if trade_conf is not None:
                trade_conf["order_confirmed"] = True
                trade_conf["order_id"] = data.get("id")
                trade_conf["order_failed"] = False
                if open_p is not None:
                    trade_conf["entry_price"] = float(open_p)
                    trade_conf["price_confirmed"] = True
                self.diag("ORDER_OK", f"{order_asset} | ID={data.get('id')} | ${data.get('amount')}")
            if open_p is not None:
                matched = trade_conf is not None
                if not matched:
                    for t in reversed(self.active_trades):
                        if t["asset"] == order_asset and not t["price_confirmed"]:
                            t["entry_price"] = float(open_p)
                            t["price_confirmed"] = True
                            matched = True
                            break
                if not matched and self.active_trades:
                    self.active_trades[-1]["entry_price"] = float(open_p)

            log(
                "ORDER_OK",
                f"تأكيد السيرفر | {order_asset} | ID: {data.get('id')} | المبلغ: ${data.get('amount')} | "
                f"سعر الفتح الفعلي: {open_p}"
            )
            return

        if event_name == "updateStream":
            if isinstance(data, list):
                locked_assets = {c["asset"] for c in self.locked_candidates}
                active_assets = {t["asset"] for t in self.active_trades}
                for item in data:
                    if isinstance(item, list) and len(item) >= 3:
                        asset, ts, price = str(item[0]), item[1], float(item[2])
                        self.update_candle_from_tick(asset, ts, price)
                        if self.bot_engine_mode == "CHESS":
                            if self.fast_mode or self.mode == "SCANNING" or asset in locked_assets or asset in active_assets:
                                await self.process_market_logic(asset, force_print=False)
            return

        if isinstance(data, dict):
            asset = data.get("asset", self.active_symbol)
            candles_rows = data.get("candles") or []
            history_rows = data.get("history") or []
            if history_rows:
                self.update_candle_from_history(asset, history_rows)
            if candles_rows:
                self.update_candle_from_history(asset, candles_rows)
            if history_rows or candles_rows:
                await self.process_market_logic(asset, force_print=True)
        elif isinstance(data, list) and len(data) > 0 and event_name in (
            "history", "loadHistoryPeriod", "loadHistoryPeriodFast", "updateHistoryNew", "updateHistoryNewFast"
        ):
            self.update_candle_from_history(self.active_symbol, data)
            await self.process_market_logic(self.active_symbol, force_print=True)

    async def keepalive_heartbeat_loop(self, ws):
        while True:
            await asyncio.sleep(12)
            if not self.authenticated:
                continue
            try:
                await ws.send('42["ps"]')
            except Exception:
                break

    async def scanner_rotation_loop(self, ws):
        for _ in range(30):
            if self.authenticated:
                break
            await asyncio.sleep(0.2)

        if not self.authenticated:
            return

        idx = 0
        focus_idx = 0
        while True:
            if not self.is_running:
                await asyncio.sleep(1)
                continue

            # في وضع الإشارات المستقبلية (FUTURE): الاشتراك المسبق في العملات القادمة خلال 3 دقائق والنشطة
            if self.selected_service_view == "FUTURE":
                now_ep = time.time()
                upcoming_assets = [
                    f["po_symbol"] for f in self.future_pending_queue
                    if -5 <= (f["entry_epoch_utc"] - now_ep) <= 180
                ]
                target_pairs = list(dict.fromkeys(upcoming_assets + [t["asset"] for t in self.active_trades]))
                if target_pairs:
                    pair = target_pairs[focus_idx % len(target_pairs)]
                    focus_idx += 1
                    await self.ensure_subscribed(pair)
                    try:
                        await ws.send(f'42["changeSymbol",{{"asset":"{pair}","period":60}}]')
                    except Exception:
                        break
                    await asyncio.sleep(0.8)
                else:
                    await asyncio.sleep(1.5)
                continue

            # في خدمات القنوات (جوكر 1/15 والثغرات): الاشتراك المسبق في أزواج الصفقات القادمة والنشطة
            if self.selected_service_view in ("JOCKER15M", "JOCKER1M", "THUGURAT"):
                now_ep = time.time()
                upcoming_assets = []
                for _q in (self.jocker_pending_queue + self.jocker1m_pending_queue + self.thugurat_pending_queue):
                    if -5 <= (_q["entry_epoch_utc"] - now_ep) <= 300:
                        upcoming_assets.append(self.resolve_signal_asset(_q["base_code"], bool(_q.get("is_otc"))))
                target_pairs = list(dict.fromkeys(upcoming_assets + [t["asset"] for t in self.active_trades]))
                if target_pairs:
                    pair = target_pairs[focus_idx % len(target_pairs)]
                    focus_idx += 1
                    await self.ensure_subscribed(pair)
                    try:
                        await ws.send(f'42["changeSymbol",{{"asset":"{pair}","period":60}}]')
                    except Exception:
                        break
                    await asyncio.sleep(0.8)
                else:
                    await asyncio.sleep(1.5)
                continue

            if not self.fast_mode and self.active_trades:
                trade_assets = list(dict.fromkeys(t["asset"] for t in self.active_trades))
                pair = trade_assets[focus_idx % len(trade_assets)]
                focus_idx += 1
                self.active_symbol = pair
                try:
                    await ws.send(f'42["changeSymbol",{{"asset":"{pair}","period":60}}]')
                except Exception:
                    break
                await asyncio.sleep(0.8 if len(trade_assets) > 1 else 2.0)
                continue

            if len(self.locked_candidates) >= self.max_locked_pairs:
                cand_assets = [c["asset"] for c in self.locked_candidates]
                pair = cand_assets[focus_idx % len(cand_assets)]
                focus_idx += 1
                self.active_symbol = pair
                try:
                    await ws.send(f'42["changeSymbol",{{"asset":"{pair}","period":60}}]')
                except Exception:
                    break
                await asyncio.sleep(0.8 if len(cand_assets) > 1 else 1.5)
                continue

            active_pairs = self.get_active_scan_pairs()
            if not active_pairs:
                await asyncio.sleep(1)
                continue

            locked_assets = {c["asset"] for c in self.locked_candidates}
            active_assets = {t["asset"] for t in self.active_trades}
            pair = active_pairs[idx % len(active_pairs)]
            idx += 1

            if pair in locked_assets or pair in active_assets:
                await asyncio.sleep(0.05)
                continue

            eligible, payout = self.is_pair_eligible(pair)
            if self.payouts and not eligible:
                await asyncio.sleep(0.05)
                continue

            if pair not in self.subscribed_pairs:
                try:
                    await ws.send(f'42["subfor","{pair}"]')
                    self.subscribed_pairs.add(pair)
                except Exception:
                    break

            self.active_symbol = pair
            self.req_index += 1
            now_ts = int(self.get_server_now())
            try:
                log("SCAN", f"--- فحص [{self.get_scope_label()}]: {pair} ({payout}%) ---")
                await ws.send(f'42["changeSymbol",{{"asset":"{pair}","period":60}}]')
                history_req = {
                    "asset": pair,
                    "index": self.req_index,
                    "time": now_ts,
                    "offset": 3600,
                    "period": 60
                }
                await ws.send(f'42["loadHistoryPeriod",{json.dumps(history_req)}]')
            except Exception:
                break

            await asyncio.sleep(SCAN_INTERVAL_PER_PAIR)
            if self.is_running and len(self.locked_candidates) < self.max_locked_pairs:
                self.print_five_candles(pair, force=True)

    # ==========================================
    # خادم الويب المدمج لإبقاء البوت نشطًا على Render
    # ==========================================
    async def start_keepalive_web_server(self):
        async def health_handler(request):
            status = "RUNNING" if self.is_running else "PAUSED"
            return web.Response(text=f"Abood Auto Trader Bot is alive! Mode: {self.bot_engine_mode} | Status: {status}")

        app = web.Application()
        app.router.add_get("/", health_handler)
        app.router.add_get("/health", health_handler)

        runner = web.AppRunner(app)
        await runner.setup()
        port = int(os.getenv("PORT", "10000"))
        site = web.TCPSite(runner, "0.0.0.0", port)
        await site.start()
        log("WEB", f"تم تشغيل خادم المراقبة على المنفذ {port} ✅")

    async def telethon_channel_listener_loop(self):
        if not TELETHON_AVAILABLE:
            log("TELETHON_WARN", "مكتبة telethon غير مثبتة في البيئة.")
            return
        if not (TG_API_ID and TG_API_HASH and TG_SESSION_STRING):
            log("TELETHON_INFO", "متغيرات TG_API_ID / TG_API_HASH / TG_SESSION_STRING غير مضافة — سيعمل البوت بالبوت العادي فقط.")
            return

        while True:
            client = None
            try:
                api_id_int = int(TG_API_ID)
                client = TelegramClient(StringSession(TG_SESSION_STRING), api_id_int, TG_API_HASH)
                await client.connect()
                if not await client.is_user_authorized():
                    log("TELETHON_ERR", "❌ كود الجلسة TG_SESSION_STRING غير صالح أو منتهي الصلاحية.")
                    self.telethon_connected = False
                    await asyncio.sleep(60)
                    continue

                self.telethon_connected = True
                self.telethon_client = client
                me = await client.get_me()
                log("TELETHON", f"✅ تم اتصال مستمع Telethon بحسابك ({getattr(me, 'first_name', 'User')}) بنجاح! يراقب قنوات الخدمات.")
                asyncio.create_task(self.catch_up_channel_services())

                # التحقق من الوصول لقنوات الخدمات (ثغرات / جوكر 15 / جوكر 1)
                for _lbl, _cid in (("الثغرات", self.thugurat_chat_id), ("جوكر 15", self.jocker_chat_id), ("جوكر 1", self.jocker1m_chat_id)):
                    try:
                        _ent = self.to_telethon_chat(_cid)
                        if _ent is not None:
                            await client.get_entity(_ent)
                            log("TELETHON_CH", f"✅ الوصول لقناة {_lbl}: {_cid}")
                    except Exception as ent_e:
                        log("TELETHON_WARN", f"⚠️ تعذر جلب قناة {_lbl} ({_cid}): {ent_e}")

                @client.on(events.NewMessage())
                @client.on(events.MessageEdited())
                async def on_any_new_msg(event):
                    try:
                        msg = event.message
                        txt = (msg.raw_text or "").strip()
                        self._update_clock_skew(getattr(msg, "date", None))
                        chat = await event.get_chat()
                        cid = str(getattr(chat, "id", ""))
                        clean_cid = cid.replace("-100", "")

                        # ---------- خدمة الثغرات (نصوص + ملصقات) ----------
                        if self.same_channel(cid, self.thugurat_chat_id):
                            self.last_channel_msg["THUGURAT"] = time.time()
                            self.svc_stats["THUGURAT"]["last_msg_ts"] = time.time()
                            self.diag("THG_RX", f"{clean_cid} | {(txt or '<ملصق>')[:40]!r}")
                            if not self.svc_enabled.get("THUGURAT", False):
                                self.diag("THG_SKIP", "الخدمة متوقفة (🔴) — لم تُعالج")
                                await self._notify_service_off("THUGURAT", txt)
                                return
                            sticker = self._extract_sticker_info(msg)
                            if not txt and not sticker:
                                return
                            ukey = f"thg_{clean_cid}_{msg.id}"
                            if ukey in self.thugurat_recent_ids:
                                return
                            self.thugurat_recent_ids.add(ukey)
                            if len(self.thugurat_recent_ids) > 800:
                                self.thugurat_recent_ids.clear()
                            await self.handle_thugurat_message(client, msg, txt, sticker)
                            return

                        # ---------- جوكر 15 دقيقة ----------
                        if self.same_channel(cid, self.jocker_chat_id):
                            if not txt:
                                return
                            self.last_channel_msg["JOCKER15M"] = time.time()
                            self.svc_stats["JOCKER15M"]["last_msg_ts"] = time.time()
                            self.diag("J15_RX", f"{clean_cid} | {txt[:40]!r}")
                            if not self.svc_enabled.get("JOCKER15M", False):
                                self.diag("J15_SKIP", "الخدمة متوقفة (🔴) — لم تُعالج")
                                await self._notify_service_off("JOCKER15M", txt)
                                return
                            j_key = f"joc_{clean_cid}_{msg.id}"
                            if j_key in self.jocker_recent_ids:
                                return
                            self.jocker_recent_ids.add(j_key)
                            if len(self.jocker_recent_ids) > 800:
                                self.jocker_recent_ids.clear()
                            if self._is_service_result_message(txt):
                                self.diag("J15_RESULT", f"رسالة نتيجة — ليست إشارة: {txt[:40]!r}")
                                return
                            j_parsed = parse_jocker15m_signal(txt, datetime.now(tz=TZ_UTC3))
                            if not j_parsed:
                                self.diag("J15_SKIP", f"ليست إشارة 15M (لا زوج/وقت/اتجاه): {txt[:40]!r}")
                                return
                            left = j_parsed["entry_epoch_utc"] - time.time()
                            self.diag("J15_SIG", f"{j_parsed['raw_pair']} {j_parsed['direction'].upper()} | "
                                                 f"دخول {j_parsed['entry_time_utc3_str']} | متبقي {int(left)}ث")
                            if left < -5.0:
                                self._svc_stat("JOCKER15M", "received", note=f"متأخرة {int(-left)}ث")
                                self.diag("J15_LATE", f"انتهى وقت الإشارة (تأخر {int(-left)}ث) — تُهمَل")
                                return
                            j_parsed["msg_key"] = f"{clean_cid}:{msg.id}"
                            self.enqueue_service_signal("JOCKER15M", j_parsed, source="live")
                            return

                        # ---------- جوكر 1 دقيقة ----------
                        if self.same_channel(cid, self.jocker1m_chat_id):
                            if not txt:
                                return
                            self.last_channel_msg["JOCKER1M"] = time.time()
                            self.svc_stats["JOCKER1M"]["last_msg_ts"] = time.time()
                            self.diag("J1_RX", f"{clean_cid} | {txt[:40]!r}")
                            if not self.svc_enabled.get("JOCKER1M", False):
                                self.diag("J1_SKIP", "الخدمة متوقفة (🔴) — لم تُعالج")
                                await self._notify_service_off("JOCKER1M", txt)
                                return
                            j1_key = f"j1m_{clean_cid}_{msg.id}"
                            if j1_key in self.jocker1m_recent_ids:
                                return
                            self.jocker1m_recent_ids.add(j1_key)
                            if len(self.jocker1m_recent_ids) > 800:
                                self.jocker1m_recent_ids.clear()
                            await self.handle_jocker1m_message(txt, msg_key=f"{clean_cid}:{msg.id}")
                            return
                    except Exception as ev_err:
                        log("TELETHON_MSG_ERR", f"خطأ أثناء قراءة رسالة Telethon: {ev_err}")

                await client.run_until_disconnected()
            except Exception as e:
                self.telethon_connected = False
                log("TELETHON_ERR", f"انقطع اتصال Telethon ({e}) — إعادة المحاولة خلال 5 ثوانٍ...")
                await asyncio.sleep(5)
            finally:
                self.telethon_connected = False
                self.telethon_client = None
                if client:
                    try:
                        await client.disconnect()
                    except Exception:
                        pass

    async def future_three_daily_watcher_loop(self):
        """
        يراقب الرسائل الثلاث اليومية في قناة الإشارات المستقبلية (EURUSD 1M / EURGBP-OTC 1M / USDJPY 15M)
        في أيام السوق الحقيقي المفتوح (الإثنين - الجمعة) فقط، ويرسل ملخصها إلى القناة الخاصة (CHANNEL_ID) مرة واحدة يوميًا.
        """
        if not TELETHON_AVAILABLE or not (TG_API_ID and TG_API_HASH and TG_SESSION_STRING):
            return

        while True:
            await asyncio.sleep(60)
            now_utc3 = datetime.now(tz=TZ_UTC3)
            today_str = now_utc3.strftime("%Y-%m-%d")
            if self.future_last_auto_digest_date == today_str:
                continue
            if not self._is_real_market_open_day(now_utc3):
                continue

            client = None
            try:
                client = TelegramClient(StringSession(TG_SESSION_STRING), int(TG_API_ID), TG_API_HASH)
                await client.connect()
                if not await client.is_user_authorized():
                    continue

                raw_cid = self.future_channel_id.strip()
                entity = int(f"-100{raw_cid.replace('-100', '').lstrip('-')}") if raw_cid.lstrip("-").isdigit() else raw_cid.lstrip("@")

                collected = []
                seen_cats = set()
                async for msg in client.iter_messages(entity, limit=80):
                    if not msg or not msg.date:
                        continue
                    m_dt = msg.date.astimezone(TZ_UTC3)
                    if m_dt.strftime("%Y-%m-%d") != today_str:
                        if m_dt < now_utc3.replace(hour=0, minute=0, second=0, microsecond=0):
                            break
                        continue
                    txt = (msg.raw_text or "").strip()
                    if not self._is_target_future_three_msg(txt):
                        continue
                    u_txt = txt.upper()
                    if "EURUSD" in u_txt and "1M" in u_txt:
                        cat_k = "EURUSD_1M"
                    elif "EURGBP" in u_txt and "1M" in u_txt:
                        cat_k = "EURGBP_1M"
                    elif "USDJPY" in u_txt and "15M" in u_txt:
                        cat_k = "USDJPY_15M"
                    else:
                        continue
                    if cat_k not in seen_cats:
                        seen_cats.add(cat_k)
                        collected.append(txt)

                if len(seen_cats) == 3 and CHANNEL_ID and "ضع_" not in str(CHANNEL_ID):
                    self.future_last_auto_digest_date = today_str
                    digest_body = "\n\n━━━━━━━━━━━━━━━\n\n".join(reversed(collected))
                    await self.send_channel(
                        f"🗓️ <b>إشارات المستقبلية اليومية (السوق المفتوح)</b>\n"
                        f"📅 <code>{now_utc3.strftime('%d/%m/%Y')}</code> [UTC+3]\n\n"
                        f"{digest_body}"
                    )
                    log("FUTURE_3_AUTO", f"تم إرسال الرسائل الثلاث اليومية للقناة ليوم {today_str} ✅")
            except Exception:
                pass
            finally:
                if client:
                    try:
                        await client.disconnect()
                    except Exception:
                        pass

    async def run(self):
        headers = {
            "Origin": "https://pocketoption.com",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        await self.start_keepalive_web_server()

        connector = aiohttp.TCPConnector(force_close=True)
        async with aiohttp.ClientSession(connector=connector) as http_session:
            self.http_session = http_session
            asyncio.create_task(self.channel_sender_worker())
            asyncio.create_task(self._supervise(self.telegram_polling_loop, "بوت التلجرام"))
            asyncio.create_task(self._supervise(self.telethon_channel_listener_loop, "مستمع القنوات"))
            asyncio.create_task(self._supervise(self.precision_entry_watcher, "مراقب التنفيذ"))
            asyncio.create_task(self.thugurat_session_watchdog_loop())
            asyncio.create_task(self.daily_midnight_stats_scheduler())
            asyncio.create_task(self.future_three_daily_watcher_loop())

            await self.send_admin(self.format_dashboard_text(), self.build_main_keyboard())

            ws_params = inspect.signature(websockets.connect).parameters
            header_key = "additional_headers" if "additional_headers" in ws_params else "extra_headers"

            while True:
                self.authenticated = False
                self.subscribed_pairs.clear()
                if self.mode in ("LOCKED", "IN_TRADE"):
                    self.switch_pair_keep_global("إعادة الاتصال بالسيرفر")

                ws_url = self.get_ws_url()
                try:
                    log("WS", f"جاري الاتصال بسيرفر السوق: {ws_url}")
                    connect_kwargs = {
                        header_key: headers,
                        "ping_interval": None,
                        "close_timeout": 5
                    }
                    async with websockets.connect(ws_url, **connect_kwargs) as ws:
                        self.ws = ws
                        log("WS", "تم فتح اتصال WebSocket بنجاح...")
                        hb_task = asyncio.create_task(self.keepalive_heartbeat_loop(ws))
                        scan_task = asyncio.create_task(self.scanner_rotation_loop(ws))

                        async for raw_msg in ws:
                            if isinstance(raw_msg, str):
                                if raw_msg.startswith("0"):
                                    await ws.send("40")
                                elif raw_msg.startswith("40"):
                                    await ws.send(self.auth_frame)
                                elif raw_msg == "2":
                                    await ws.send("3")
                                elif raw_msg.startswith("42"):
                                    try:
                                        parsed = json.loads(raw_msg[2:])
                                        if isinstance(parsed, list) and len(parsed) >= 2:
                                            await self.handle_payload(parsed[0], parsed[1])
                                    except Exception:
                                        pass
                                elif raw_msg.startswith("451-"):
                                    try:
                                        header = json.loads(raw_msg[4:])
                                        if isinstance(header, list) and len(header) >= 1:
                                            self.pending_binary_event = header[0]
                                    except Exception:
                                        self.pending_binary_event = None

                            elif isinstance(raw_msg, bytes):
                                event_name = self.pending_binary_event
                                self.pending_binary_event = None
                                if event_name:
                                    try:
                                        text_data = raw_msg.decode("utf-8", errors="ignore")
                                        indices = [i for i in (text_data.find("{"), text_data.find("[")) if i != -1]
                                        if indices:
                                            json_start = min(indices)
                                            data = json.loads(text_data[json_start:])
                                            await self.handle_payload(event_name, data)
                                    except Exception:
                                        pass

                        hb_task.cancel()
                        scan_task.cancel()
                        self.ws = None
                        log("WS_CLOSE", f"أغلق السيرفر الاتصال (Code: {ws.close_code})")

                except Exception as e:
                    self.ws = None
                    log("ERROR", f"انقطع الاتصال ({e}) — إعادة الاتصال الفورية خلال ثانية...")

                await asyncio.sleep(1.5)


if __name__ == "__main__":
    bot = AboodControlBot()
    try:
        asyncio.run(bot.run())
    except KeyboardInterrupt:
        log("STOP", "تم إيقاف البوت يدويًا.")
