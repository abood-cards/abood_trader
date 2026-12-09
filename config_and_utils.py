import asyncio
import html
import inspect
import json
import os
import re
import statistics
import sys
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

# إعدادات قناة الإشارات الخارجية (Pocket option signals / @tarekpocketoptionsignals)
SIGNAL_SOURCE_CHAT_ID = os.getenv("SIGNAL_SOURCE_CHAT_ID", "-1002156663383").strip()
SIGNAL_SOURCE_USERNAME = os.getenv("SIGNAL_SOURCE_USERNAME", "tarekpocketoptionsignals").strip().lstrip("@")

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
# محلل إشارات قناة التوصيات الخارجية (Pocket option signals)
# ==========================================
def parse_external_signal_message(text: str, now_utc3: datetime) -> dict | None:
    """
    يحلل رسائل الإشارات بصيغة:
    ╭─────[ ⭐ @tarekrash3d-PO ]─╮
    │ 📊 CHFJPY  (أو EURUSD-OTC)
    │ ⏰ Entry 17:10:00 [ 🇪🇬 ]
    │ 🕐 Expiry M1
    │ 🔊 CALL UP 🔼 / PUT DOWN 🔽
    """
    if not text:
        return None
    upper_txt = text.upper()
    if "ENTRY" not in upper_txt:
        return None
    if ("CALL" not in upper_txt) and ("PUT" not in upper_txt):
        return None

    direction = "call" if "CALL" in upper_txt else "put"

    time_m = re.search(r'ENTRY\s*[:\-]?\s*(\d{1,2}):(\d{2})(?::(\d{2}))?', upper_txt)
    if not time_m:
        return None
    hh = int(time_m.group(1))
    mm = int(time_m.group(2))
    ss = int(time_m.group(3) or "0")
    if not (0 <= hh <= 23 and 0 <= mm <= 59 and 0 <= ss <= 59):
        return None

    # استخراج الزوج من الأسطر التي تسبق Entry أو من كامل الرسالة
    raw_pair = ""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for ln in lines:
        u_ln = ln.upper()
        if any(skip_k in u_ln for skip_k in ("TAREK", "ENTRY", "EXPIRY", "CALL", "PUT", "CODE:", "VIP", "BONUS", "FREE SIGNAL", "WIN", "LOSS", "MARTINGALE")):
            continue
        m_pair = re.search(r'(#?[A-Z]{2,6}/?[A-Z]{2,6}(?:[\s\-_]*OTC)?)', u_ln)
        if m_pair:
            cand_p = m_pair.group(1)
            if cand_p not in ("PO", "M1", "M5", "VIP", "DVA", "UTC"):
                raw_pair = cand_p
                break

    if not raw_pair:
        m_fallback = re.search(r'\b([A-Z]{6}(?:[\s\-_]*OTC)?)\b', upper_txt)
        if m_fallback:
            raw_pair = m_fallback.group(1)

    if not raw_pair:
        return None

    clean_pair = raw_pair.replace("/", "").replace(" ", "").replace("-", "_")
    is_otc = "OTC" in clean_pair
    base_code = re.sub(r'_?OTC$', '', clean_pair)
    po_symbol = f"{base_code}_otc" if is_otc else base_code

    # تحديد توقيت الإشارة: إذا احتوت الرسالة على علم مصر 🇪🇬 أو EGYPT فهي بتوقيت مصر (UTC+2)
    is_egypt_tz = ("🇪🇬" in text) or ("EGYPT" in upper_txt) or ("UTC+2" in upper_txt)
    src_tz = TZ_EGYPT if is_egypt_tz else TZ_UTC3

    now_in_src = now_utc3.astimezone(src_tz)
    target_dt_src = now_in_src.replace(hour=hh, minute=mm, second=ss, microsecond=0)
    # معالجة عبور منتصف الليل
    if (now_in_src - target_dt_src).total_seconds() > 43200:
        target_dt_src += timedelta(days=1)
    elif (target_dt_src - now_in_src).total_seconds() > 43200:
        target_dt_src -= timedelta(days=1)

    target_dt_utc3 = target_dt_src.astimezone(TZ_UTC3)
    entry_epoch_utc = target_dt_utc3.timestamp()

    return {
        "raw_pair": raw_pair,
        "base_code": base_code,
        "po_symbol": po_symbol,
        "is_otc": is_otc,
        "direction": direction,
        "entry_time_str": f"{hh:02d}:{mm:02d}:{ss:02d}",
        "entry_time_utc3_str": target_dt_utc3.strftime("%H:%M:%S"),
        "entry_epoch_utc": entry_epoch_utc,
        "tz_label": "مصر UTC+2" if is_egypt_tz else "UTC+3"
    }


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


def parse_exploit_signal_step(text: str, now_utc3: datetime) -> dict | None:
    """
    يحلل رسائل جلسة «الثغرات» في السوق الحقيقي (غير OTC):
    - يلتقط اسم الزوج الحقيقي (مثل AUDCHF, USDCAD, CHFJPY, EURGBP, CADCHF) ويتجاهل OTC.
    - يلتقط المدة بالدقائق (مثل 1M, 2M, 3M) أو الوقت HH:MM إن وُجد.
    - يلتقط الاتجاه من النص أو الملصقات (SELL / DOWN / بيع -> put ، CALL / UP / شراء -> call).
    - يتعرف على رسائل إنهاء الجلسة (أنهت جلسة الثغرات / انتهت الجلسة).
    """
    if not text:
        return None
    u = text.upper().strip()

    if any(end_k in u for end_k in ("أنهت جلسة", "انهت جلسة", "انتهت الجلسة", "نهاية الجلسة", "انتهى البث", "SESSION ENDED", "END SESSION")):
        return {"_session_end": True}

    if any(skip_k in u for skip_k in ("إخلاء المسؤولية", "اخلاء المسؤولية", "تحذير المخاطر", "اللهم بارك", "WIN", "LOSS")):
        if not re.search(r'\b[A-Z]{3}[\s/_-]?[A-Z]{3}\b', u) and not re.search(r'\b\d{1,2}\s*M\b', u):
            return None

    pair_m = re.search(r'\b(#?[A-Z]{3}[\s/_-]?[A-Z]{3}(?:[\s\-_]*OTC)?)\b', u)
    raw_pair = ""
    if pair_m:
        cand = pair_m.group(1).upper().replace("/", "").replace(" ", "").replace("-", "_")
        if "OTC" in cand:
            return {"_otc_skipped": True}
        if cand not in ("PUT", "CALL", "SELL", "BUY", "JOKER", "BOT", "UTC", "WIN", "LOSS"):
            if len(cand) == 6 and cand.isalpha():
                raw_pair = cand

    dur_sec = None
    dur_m = re.search(r'(?<!\d)(\d{1,2})\s*M\b', u)
    if dur_m:
        d_mins = int(dur_m.group(1))
        if 1 <= d_mins <= 60:
            dur_sec = d_mins * 60

    time_m = re.search(r'(?<!\d)(\d{1,2}):(\d{2})(?::(\d{2}))?(?!\d)', u)
    entry_epoch = None
    entry_str = ""
    if time_m:
        t_h, t_m, t_s = int(time_m.group(1)), int(time_m.group(2)), int(time_m.group(3) or "0")
        if 0 <= t_h <= 23 and 0 <= t_m <= 59 and 0 <= t_s <= 59:
            target_dt = now_utc3.replace(hour=t_h, minute=t_m, second=t_s, microsecond=0)
            if (now_utc3 - target_dt).total_seconds() > 43200:
                target_dt += timedelta(days=1)
            entry_str = target_dt.strftime("%H:%M:%S")
            entry_epoch = target_dt.timestamp()

    direction = None
    if re.search(r'(?:\bPUT\b|\bSELL\b|بيع|هبوط|DOWN)', u):
        direction = "put"
    elif re.search(r'(?:\bCALL\b|\bBUY\b|شراء|صعود|UP)', u):
        direction = "call"

    if not raw_pair and dur_sec is None and entry_epoch is None and not direction:
        return None

    return {
        "raw_pair": raw_pair,
        "base_code": raw_pair,
        "duration_sec": dur_sec,
        "direction": direction,
        "entry_time_utc3_str": entry_str,
        "entry_epoch_utc": entry_epoch
    }


def parse_jocker1m_signal(text: str, now_utc3: datetime) -> dict | None:
    """
    محلل خدمة Jocker1M المبني على نمط Jocker15M ولكن:
    - مدة ثابتة 1M (60 ثانية).
    - سوق OTC فقط (يفرض _otc).
    - يتجاهل حرف p الأخير في اسم الزوج (مثل AUDCAD-OTCp -> AUDCAD-OTC).
    - دخول دون أي تأخير عند الوقت المحدد.
    """
    if not text:
        return None
    u = text.upper()
    if "PROFIT" in u or re.search(r"\bLOSS\b", u) or "DAILY RES" in u:
        return None
    if "CALL" not in u and "PUT" not in u:
        return None

    direction = "call" if "CALL" in u else "put"

    tm_12 = re.search(r'(?<!\d)(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM)\b', u)
    tm_24 = re.search(r'(?<!\d)(\d{1,2}):(\d{2})(?::(\d{2}))?(?!\d)', u)
    if tm_12:
        hh = int(tm_12.group(1))
        mm = int(tm_12.group(2))
        ss = int(tm_12.group(3) or "0")
        ampm = tm_12.group(4)
        if ampm == "PM" and hh < 12:
            hh += 12
        elif ampm == "AM" and hh == 12:
            hh = 0
    elif tm_24:
        hh = int(tm_24.group(1))
        mm = int(tm_24.group(2))
        ss = int(tm_24.group(3) or "0")
    else:
        return None

    if not (0 <= hh <= 23 and 0 <= mm <= 59 and 0 <= ss <= 59):
        return None

    pair_m = re.search(r'(#?[A-Z]{2,6}/?[A-Z]{2,6}(?:[\s\-_]*OTC(?:P)?)?)', u)
    raw_pair = "EURUSD-OTC"
    if pair_m:
        cand = pair_m.group(1).upper().strip()
        if cand not in ("JOKER", "BOT", "PUT", "CALL", "MINUTES", "MINUTE", "DOWN", "UP", "TRADING", "VIP"):
            raw_pair = cand

    no_p = re.sub(r'(OTC)P$', r'\1', raw_pair.strip(), flags=re.IGNORECASE)
    clean_p = no_p.replace("/", "").replace(" ", "").replace("-", "_")
    base_code = re.sub(r'_?OTC(?:P)?$', '', clean_p, flags=re.IGNORECASE) or "EURUSD"
    # سوق OTC فقط
    is_otc = True
    po_symbol = f"{base_code}_otc"

    target_dt = now_utc3.replace(hour=hh, minute=mm, second=ss, microsecond=0)
    if (now_utc3 - target_dt).total_seconds() > 43200:
        target_dt += timedelta(days=1)
    elif (target_dt - now_utc3).total_seconds() > 43200:
        target_dt -= timedelta(days=1)

    return {
        "raw_pair": f"{base_code}-OTC",
        "base_code": base_code,
        "po_symbol": po_symbol,
        "is_otc": is_otc,
        "direction": direction,
        "duration_sec": 60,
        "duration_label": "1M",
        "entry_time_utc3_str": target_dt.strftime("%H:%M:%S"),
        "entry_epoch_utc": target_dt.timestamp()
    }


def classify_jocker1m_outcome(text: str) -> str | None:
    if not text:
        return None
    u = text.upper()
    if "PROFIT" in u or ("✅" in text and "LOSS" not in u):
        return "WIN"
    if "LOSS" in u or ("✔" in text and "PROFIT" not in u):
        return "LOSS"
    return None


def parse_jocker15m_signal(text: str, now_utc3: datetime) -> dict | None:
    if not text:
        return None
    upper_txt = text.upper()
    if "CALL" not in upper_txt and "PUT" not in upper_txt:
        return None
    time_m = re.search(r'(?<!\d)(\d{1,2}):(\d{2})(?::(\d{2}))?(?!\d)', upper_txt)
    if not time_m:
        return None
    hh = int(time_m.group(1))
    mm = int(time_m.group(2))
    ss = int(time_m.group(3) or "0")
    if not (0 <= hh <= 23 and 0 <= mm <= 59 and 0 <= ss <= 59):
        return None

    direction = "call" if "CALL" in upper_txt else "put"
    pair_m = re.search(r'(#?[A-Z]{2,6}/?[A-Z]{2,6}(?:[\s\-_]*OTC)?)', upper_txt)
    raw_pair = "EURUSD"
    if pair_m:
        cand = pair_m.group(1).upper()
        if cand not in ("JOKER", "BOT", "PUT", "CALL", "MINUTOS", "ESSE", "PAR"):
            raw_pair = cand

    clean_p = raw_pair.replace("/", "").replace(" ", "").replace("-", "_")
    is_otc = "OTC" in clean_p
    base_code = re.sub(r'_?OTC$', '', clean_p) or "EURUSD"

    target_dt = now_utc3.replace(hour=hh, minute=mm, second=ss, microsecond=0)
    if (now_utc3 - target_dt).total_seconds() > 50400:
        target_dt += timedelta(days=1)

    return {
        "raw_pair": raw_pair,
        "base_code": base_code,
        "is_otc": is_otc,
        "direction": direction,
        "duration_sec": 900,
        "duration_label": "15M",
        "entry_time_utc3_str": target_dt.strftime("%H:%M:%S"),
        "entry_epoch_utc": target_dt.timestamp()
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



