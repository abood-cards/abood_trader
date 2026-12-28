import asyncio
import html
import inspect
import json
import math
import tempfile
from collections import OrderedDict
import os
import re
import secrets
import statistics
import sys
import time
import unicodedata
from datetime import datetime, timezone, timedelta
import aiohttp
from aiohttp import web
import websockets

try:
    from telethon import TelegramClient, events, functions as tg_functions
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
OUTPUT_CHANNEL_VARS = {
    'CHESS': 'CHESS_OUTPUT_CHANNEL_ID', 'JOCKER1M_1M': 'JOCKER1M_OUTPUT_CHANNEL_ID',
    'JOCKER5M_AI': 'JOCKER5M_AI_OUTPUT_CHANNEL_ID', 'JOCKER5M': 'JOCKER5M_OUTPUT_CHANNEL_ID', 'JOCKER15M': 'JOCKER15M_OUTPUT_CHANNEL_ID', 'FUTURE': 'FUTURE_OUTPUT_CHANNEL_ID',
    'EXPLOITS': 'MANUAL_OUTPUT_CHANNEL_ID', 'SIGNALS': 'SIGNALS_OUTPUT_CHANNEL_ID',
}
DEFAULT_OUTPUT_CHANNELS = {
    'CHESS':'-1004457492083', 'JOCKER1M_1M':'-1005997698022', 'JOCKER5M_AI':'-1005708304056', 'JOCKER5M':'-1005723849523', 'JOCKER15M':'-1005625117495',
    'FUTURE':'-1005927334996', 'EXPLOITS':'-1005808148907',
}
SignalID = tuple[str, int]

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
DEFAULT_AUTH_FRAME = os.getenv("PO_AUTH_FRAME", "")

# جلسة الحساب الحقيقي الافتراضية (أضف PO_LIVE_AUTH_FRAME في متغيرات البيئة على Render)
DEFAULT_LIVE_AUTH_FRAME = os.getenv(
    "PO_LIVE_AUTH_FRAME",
    ""
)

ACCOUNTS_FILE = "accounts.json"
PREFERENCES_FILE = os.getenv("BOT_PREFERENCES_FILE", "trader_preferences.json")
STATE_FILE = "bot_state.json"
CHANNEL_SETTINGS_FILE = os.getenv("BOT_CHANNEL_SETTINGS_FILE", "trader_channels.json")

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

    if any(skip_k in u for skip_k in ("إخلاء المسؤولية", "اخلاء المسؤولية", "تحذير المخاطر", "بسم الله", "اللهم بارك", "النتائج", "WIN", "LOSS")):
        if not re.search(r'\b[A-Z]{6}\b', u) and not re.search(r'\b\d{1,2}\s*M\b', u):
            return None

    pair_m = re.search(r'\b([A-Z]{6}(?:[\s\-_]*OTC)?)\b', u)
    raw_pair = ""
    if pair_m:
        cand = pair_m.group(1).upper().replace(" ", "").replace("-", "_")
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


_FX_CODES = frozenset("AUD CAD CHF EUR GBP JPY NZD USD AED BDT BRL CLP CNY COP DZD EGP HKD HUF IDR ILS INR IRR KES KRW MAD MXN MYR NGN NOK PEN PHP PKR PLN QAR RON RUB SAR SEK SGD THB TRY TWD UAH VND ZAR".split())
_JOKER_PAIR = re.compile(r"(?<![A-Z0-9])([A-Z]{3})[ /]?([A-Z]{3})(?:[ _-]*OTCP?)?(?![A-Z0-9])")
_JOKER_TIME = re.compile(r"(?<![\d:])(\d{1,2}):(\d{2})(?::(\d{2}))?(?:\s*(AM|PM)\b)?(?![\d:])")


def _parse_joker_signal(text: str, now_utc3: datetime, duration: int) -> dict | None:
    u = (text or "").upper()
    directions = set(re.findall(r"\b(CALL|PUT)\b", u))
    if len(directions) != 1 or re.search(r"\b(?:PROFIT|LOSS|RESULTS?|WIN\d*|DRAW)\b", u):
        return None
    times = list(_JOKER_TIME.finditer(u))
    pairs = [m for m in _JOKER_PAIR.finditer(u) if m[1] in _FX_CODES and m[2] in _FX_CODES and m[1] != m[2]]
    if len(times) != 1 or len(pairs) != 1:
        return None
    m = times[0]
    hh, mm, ss = (int(m[1]), int(m[2]), int(m[3] or 0))
    if m[4]:
        if not 1 <= hh <= 12:
            return None
        hh = hh % 12 + (12 if m[4] == "PM" else 0)
    if hh > 23 or mm > 59 or ss > 59:
        return None
    pair = pairs[0]
    base = pair[1] + pair[2]
    otc = pair[0].endswith(("OTC", "OTCP"))
    target = now_utc3.replace(hour=hh, minute=mm, second=ss, microsecond=0)
    delta = (target - now_utc3).total_seconds()
    if delta < -14 * 3600:
        target += timedelta(days=1)
    elif delta > 14 * 3600:
        target -= timedelta(days=1)
    return {"raw_pair": pair[0], "base_code": base, "po_symbol": f"{base}_otc" if otc else base,
            "is_otc": otc, "direction": next(iter(directions)).lower(), "duration_sec": duration,
            "duration_label": f"{duration // 60}M", "entry_time_utc3_str": target.strftime("%H:%M:%S"),
            "entry_epoch_utc": target.timestamp()}


def parse_jocker1m_signal(text: str, now_utc3: datetime, *, structured_only=False) -> dict | None:
    # Prefer a complete structured entry card. Footer statistics are not part of the signal.
    lines = _card_lines(text)
    start = 1 if lines and re.fullmatch(r'[^\w]*JOKER(?:\s+TRADING)?(?:\s+(?:BOT|VIP|1\s*M))*[^\w]*', lines[0], re.I) else 0
    if len(lines) >= start + 4:
        a, b, c, d = map(_card_field, lines[start:start+4])
        for clock, duration, direction in ((b, c, d), (c, d, b)):
            item = _signal_from_fields(a, clock, duration, direction, now_utc3)
            if item and item['duration_sec'] == 60:
                delta = item['entry_epoch_utc'] - now_utc3.timestamp()
                if delta < -14 * 3600:
                    item['entry_epoch_utc'] += 86400
                elif delta > 14 * 3600:
                    item['entry_epoch_utc'] -= 86400
                return item
    if structured_only:
        return None
    if re.search(r'^\s*(?:[✅✔❌✖]|LOSS\b|WIN\b|PROFIT\b|DRAW\b|RESULTS?\b)', text or '', re.I | re.M):
        return None
    if any(int(v) != 1 for v in re.findall(r'(?<![\w:])([0-9]{1,2})\s*(?:MINUTOS?|MINUTES?|MINS?|M)\b', text or '', re.I)):
        return None
    return _parse_joker_signal(text, now_utc3, 60)


def classify_jocker1m_outcome(text: str) -> str | None:
    if not text:
        return None
    u = text.upper()
    if "PROFIT" in u or ("✅" in text and "LOSS" not in u):
        return "WIN"
    if "LOSS" in u or ("✔" in text and "PROFIT" not in u):
        return "LOSS"
    return None


# Trim leading symbols such as 📊/🟢/🕠 without stripping letters or numbers.
_CARD_ICONS = re.compile(r"^[^\w#]+", re.UNICODE)
_JOKER15_HEAD = re.compile(r"[《》«»‹›\[\]()\s]*JOKER\s+15\s*M[《》«»‹›\[\]()\s]*", re.I)
_CARD_PAIR = re.compile(r"#?([A-Z]{3})[ /]?([A-Z]{3})(?:[ _-]*?(OTCP?))?", re.I)
_CARD_DURATION = re.compile(r"(?:M\s*(\d{1,2})|(\d{1,2})\s*(?:MINUTOS?|MINUTES?|MINS?|M))", re.I)
_CARD_DIRECTION = re.compile(r"(CALL|PUT)(?:\s+(UP|DOWN))?\s*[^\w]*", re.I)
_FUTURE_INLINE = re.compile(
    r"^\s*[^\w#]*?(#?[A-Z]{3}[ /]?[A-Z]{3}(?:[ _-]*OTCP?)?)\s+"
    r"(\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:AM|PM)\b)?)\s+"
    r"((?:\d{1,2}\s*(?:MINUTOS?|MINUTES?|MINS?|M)|M\s*\d{1,2}))"
    r"(?:[ \t]+|[ \t]*\n[ \t]*)[^\w\n]*(CALL|PUT)(?:[ \t]+(UP|DOWN))?\s*[^\w\n]*$", re.I | re.M)


def _signal_from_fields(pair, clock, duration, direction, day_ref):
    p = _CARD_PAIR.fullmatch(pair.upper())
    t = _JOKER_TIME.fullmatch(clock.upper())
    d = _CARD_DURATION.fullmatch(duration.upper())
    side = _CARD_DIRECTION.fullmatch(direction.upper())
    if not (p and t and d and side) or p[1] not in _FX_CODES or p[2] not in _FX_CODES or p[1] == p[2]:
        return None
    minutes = int(d[1] or d[2])
    if not 1 <= minutes <= 60 or (side[2] and side[2] != {'CALL': 'UP', 'PUT': 'DOWN'}[side[1]]):
        return None
    hh, mm, ss = int(t[1]), int(t[2]), int(t[3] or 0)
    if t[4]:
        if not 1 <= hh <= 12:
            return None
        hh = hh % 12 + (12 if t[4] == 'PM' else 0)
    if not (hh <= 23 and mm <= 59 and ss <= 59):
        return None
    target = day_ref.replace(hour=hh, minute=mm, second=ss, microsecond=0)
    base, otc = p[1] + p[2], bool(p[3])
    return {'raw_pair': pair, 'base_code': base, 'po_symbol': base + ('_otc' if otc else ''),
            'is_otc': otc, 'direction': side[1].lower(), 'duration_sec': minutes * 60,
            'duration_label': f'{minutes}M', 'entry_time_utc3_str': target.strftime('%H:%M:%S'),
            'entry_epoch_utc': target.timestamp()}


def _card_lines(text):
    return [line.strip() for line in (text or '').splitlines() if line.strip()]


def _card_field(line):
    return _CARD_ICONS.sub('', line).strip()


def parse_jocker15m_signal(text: str, now_utc3: datetime) -> dict | None:
    lines = _card_lines(text)
    if lines and _JOKER15_HEAD.fullmatch(lines[0]):
        lines = lines[1:]
    if len(lines) < 4:
        return None
    pair, b, c, d = map(_card_field, lines[:4])
    for clock, duration, direction in ((c, d, b), (b, c, d)):
        item = _signal_from_fields(pair, clock, duration, direction, now_utc3)
        if item and item['duration_sec'] == 900:
            delta = item['entry_epoch_utc'] - now_utc3.timestamp()
            if delta < -18 * 3600:
                item['entry_epoch_utc'] += 86400
            elif delta > 18 * 3600:
                item['entry_epoch_utc'] -= 86400
            return item
    return None


def parse_jocker5m_signal(text: str, now: datetime) -> dict | None:
    lines = _card_lines(text)
    if len(lines) < 5 or not re.fullmatch(r'[《》«»\s]*JOKER\s+5\s*M[《》«»\s]*', lines[0], re.I):
        return None
    pair, direction, clock, duration = map(_card_field, lines[1:5])
    item = _signal_from_fields(pair, clock, duration, direction, now)
    if not item or item['po_symbol'] != 'EURUSD' or item['duration_sec'] != 300:
        return None
    delta = item['entry_epoch_utc'] - now.timestamp()
    if delta < -18 * 3600:
        item['entry_epoch_utc'] += 86400
    elif delta > 18 * 3600:
        item['entry_epoch_utc'] -= 86400
    return item


def parse_jocker5ai_signal(text: str, now: datetime) -> dict | None:
    lines = _card_lines(text)
    if len(lines) < 6 or not re.fullmatch(r'╭[─━]+\s*👑\s*Joker\s+Tra?ding\s*[─━]+╮|╭[─━]+\s*👑\s*Joker\s+Tading\s*[─━]+╮', lines[0], re.I):
        return None
    values = []
    for line, label in zip(lines[1:6], ('Platform','Pair','Time','Expiry','Action')):
        m = re.fullmatch(r'│[^\w]*' + label + r'\s*:\s*(.+)', line, re.I)
        if not m:
            return None
        values.append(m[1].strip())
    platform, pair, clock, duration, direction = values
    if platform.casefold() != 'pocket option' or not re.fullmatch(r'5\s+Minute(?:s|\(s\))?', duration, re.I):
        return None
    clock = re.sub(r'\s*\[(?:🇹🇷|TR)\]$', '', clock, flags=re.I)
    item = _signal_from_fields(pair, clock, '5 minutes', direction, now)
    if item:
        delta = item['entry_epoch_utc'] - now.timestamp()
        if delta < -18 * 3600:
            item['entry_epoch_utc'] += 86400
        elif delta > 18 * 3600:
            item['entry_epoch_utc'] -= 86400
    return item


def parse_future_signals_batch(text: str, now_utc3: datetime) -> list[dict]:
    """Accept compact lists and multiline cards; never roll a past time into tomorrow."""
    if not text:
        return []
    lines = _card_lines(text)
    results = []
    for i in range(len(lines) - 3):
        pair, clock, duration, direction = map(_card_field, lines[i:i + 4])
        item = _signal_from_fields(pair, clock, duration, direction, now_utc3)
        if item:
            results.append(item)
    for m in _FUTURE_INLINE.finditer(text):
        side = m[4] + (' ' + m[5] if m[5] else '')
        item = _signal_from_fields(m[1], m[2], m[3], side, now_utc3)
        if item:
            results.append(item)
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
        # وضع التشغيل الرئيسي:
        # "CHESS"   -> استراتيجية الشطرنج
        # "SIGNALS" -> متابعة قناة الإشارات الخارجية
        # "PULSE"   -> محرك القنص السريع المدمج (صفقة تلو الأخرى بعد إتمام التدبيلات ونشر النتيجة)
        self.bot_engine_mode = "CHESS"
        self.pulse_base_amount = 1.0
        self.pulse_mtg_steps = 1  # تدبيلة واحدة افتراضيًا لسرعة الحسم وحماية الحساب
        self.pulse_mtg_multiplier = 2.0
        self.pulse_stats_date = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        self.pulse_daily_records = []
        self.pulse_total_turnover = 0.0
        self.pulse_last_scan_ts = 0.0
        self.pulse_pending_signal = None  # الصفقة المجهزة للدخول عند بداية الشمعة القادمة تماماً

        # إعدادات المؤشرات والقوة والتأخير المخصص لوضع القنص السريع (PULSE)
        self.pulse_strength_level = "HIGH"  # "MEDIUM" | "HIGH" | "ULTRA"
        self.pulse_rsi_14_ob = 67.5
        self.pulse_rsi_14_os = 32.5
        self.pulse_rsi_7_ob = 72.5
        self.pulse_rsi_7_os = 27.5
        self.pulse_bb_zone = 0.80
        self.pulse_stoch_ob = 77.0
        self.pulse_stoch_os = 23.0
        self.pulse_min_body_ratio = 0.33
        self.pulse_entry_extra_delay = 0.35

        # ==========================================
        # إعدادات وضع الإشارات المستقبلية (FUTURE MODE — 1M & 15M)
        # ==========================================
        self.future_base_amount = 1.0
        self.future_mtg_steps = 1  # تدبيلة واحدة افتراضيًا كما طلبت
        self.future_mtg_multiplier = 2.0
        self.future_entry_delay = 0.0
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
        self.future_loss_penalty = 3
        self.jocker_win_limit_enabled = False
        self.jocker_win_target_total = 4
        self.jocker_win_remaining = 4
        self.jocker_loss_penalty = 3
        self.jocker1m_win_limit_enabled = False
        self.jocker1m_win_target_total = 4
        self.jocker1m_win_remaining = 4
        self.jocker1m_loss_penalty = 3
        self.last_future_analyzed_trades = []
        self.last_future_analyzed_range = ""
        self.jocker_range_start_str = "01/11/2026"
        self.jocker_range_end_str = "05/12/2026"

        # التشغيل المتعدد للخدمات (CHESS / SIGNALS / PULSE / FUTURE / JOCKER15M)
        self.selected_service_view = "CHESS"
        self.ui_screen = "GENERAL"
        self.svc_enabled = {
            "CHESS": True,
            "SIGNALS": False,
            "FUTURE": False,
            "JOCKER15M": False, "JOCKER5M": False, "JOCKER5M_AI": False,
            "JOCKER1M_1M": False,
            "EXPLOITS": False,
        }
        self.svc_payout_filter_enabled = {
            "CHESS": True,
                        "FUTURE": False,
            "JOCKER15M": False, "JOCKER5M": False, "JOCKER5M_AI": False,
            "EXPLOITS": True,
        }
        self.svc_min_payout = {
            "CHESS": 90,
                        "FUTURE": 80,
            "JOCKER15M": 80, "JOCKER5M": 80, "JOCKER5M_AI": 80,
            "JOCKER1M_1M": 80,
            "EXPLOITS": 85,
        }
        self.svc_channel_names = {
            "FUTURE": os.getenv("FUTURE_CHANNEL_NAME", "قناة المستقبلية").strip(),
            "JOCKER15M": os.getenv("JOCKER15M_CHANNEL_NAME", "joker Trading 15M").strip(),
            "JOCKER1M_1M": os.getenv("JOCKER1M_1M_CHANNEL_NAME", "joker Trading BOT VIP").strip(),
            "EXPLOITS": os.getenv("EXPLOITS_CHANNEL_NAME", "Joker Trading VIP").strip(),
        }

        # ==========================================
        # خدمة «المحلل» (تحليل أي قناة خارجية عبر إعادة توجيه الإشارة والنتائج والملصقات)
        # ==========================================
        self.analyzer_chat_id = ""
        self.analyzer_signal_sample = {"text": "", "sticker_uid": None}
        self.analyzer_win_direct_sample = {"text": "", "sticker_uid": None}
        self.analyzer_win_mtg1_sample = {"text": "", "sticker_uid": None}
        self.analyzer_loss_sample = {"text": "", "sticker_uid": None}
        self.analyzer_start_str = "01/11/2026"
        self.analyzer_end_str = "09/12/2026"

        # إعدادات خدمة Jocker1M (مدة ثابتة 1M، ايدي القناة الافتراضي 2645182427، تدبيلة واحدة افتراضيًا)
        self.jocker1m_base_amount = 1.0
        self.jocker1m_mtg_steps = 1
        self.jocker1m_mtg_multiplier = 2.0
        self.jocker1m_entry_delay = 0.0
        self.jocker1m_chat_id = os.getenv("JOCKER1M_CHAT_ID", "2645182427").strip()
        self.jocker1m_pending_queue = []
        self.jocker1m_recent_ids = set()
        self.jocker1m_stats_date = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        self.jocker1m_daily_records = []
        self.jocker1m_total_turnover = 0.0
        self.jocker1m_range_start_str = "01/11/2026"
        self.jocker1m_range_end_str = "08/12/2026"

        # إعدادات خدمة Jocker15M (مدة ثابتة 15M، زوج EURUSD، تدبيلة واحدة افتراضيًا)
        self.jocker_base_amount = 1.0
        self.jocker_mtg_steps = 1
        self.jocker_mtg_multiplier = 2.0
        self.jocker_entry_delay = 0.0
        self.jocker_chat_id = os.getenv("JOCKER15M_CHAT_ID", "-1003386981622").strip()
        self.jocker_pending_queue = []
        self.jocker5m_pending_queue = []
        self.jocker5m_chat_id = os.getenv('JOCKER5M_CHAT_ID', '-1005616732949').strip()
        self.jocker5m_base_amount, self.jocker5m_mtg_steps, self.jocker5m_mtg_multiplier = 1.0, 1, 2.0
        self.jocker5m_entry_delay = 0.0
        self.jocker5m_win_limit_enabled = False
        self.jocker5m_win_target_total = self.jocker5m_win_remaining = 4
        self.jocker5m_loss_penalty = 3
        self.jocker5m_stats_date = datetime.now(TZ_UTC3).strftime('%Y-%m-%d')
        self.jocker5m_daily_records = []
        self.jocker5m_total_turnover = 0.0
        self.jocker5ai_pending_queue = []
        self.jocker5ai_chat_id = os.getenv('JOCKER5M_AI_CHAT_ID', '-1005822169376').strip()
        self.jocker5ai_base_amount, self.jocker5ai_mtg_steps, self.jocker5ai_mtg_multiplier = 1.0, 1, 2.0
        self.jocker5ai_entry_delay = 0.0
        self.jocker5ai_win_limit_enabled = False
        self.jocker5ai_win_target_total = self.jocker5ai_win_remaining = 4
        self.jocker5ai_loss_penalty = 3
        self.jocker5ai_stats_date = datetime.now(TZ_UTC3).strftime('%Y-%m-%d')
        self.jocker5ai_daily_records = []
        self.jocker5ai_total_turnover = 0.0
        self._joker_slots = OrderedDict()
        self.jocker_recent_ids = set()
        self.jocker_stats_date = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        self.jocker_daily_records = []
        self.jocker_total_turnover = 0.0

        # إعدادات خدمة «الثغرات» (EXPLOITS — السوق الحقيقي فقط غير OTC، تتوقف عند نهاية الجلسة)
        self.exploit_base_amount = 1.0
        self.manual_panel = None
        self.manual_amount_context = None
        self.manual_pending = {}
        self._risk_note_times = {}
        self._manual_cooldowns = {}
        self._preferences_confirmation = None
        self._manual_tick_wall = {}
        self._manual_panel_refresh = None
        self.exploit_mtg_steps = 1
        self.exploit_mtg_multiplier = 2.0
        self.exploit_entry_delay = 0.0
        self.exploit_chat_id = os.getenv("EXPLOITS_CHAT_ID", "3876033893").strip()
        self.exploit_session_active = False
        self.exploit_draft_signal = {}
        self.exploit_pending_queue = []
        self.exploit_recent_ids = set()
        self.exploit_stats_date = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        self.exploit_daily_records = []
        self.exploit_total_turnover = 0.0

        # الإعدادات الأساسية المشتركة (الحسابات + الحدود الدقيقة + التعزيز الذكي)
        self.is_running = False
        self.base_amount = 1.0
        self.martingale_enabled = True
        self.global_steps = 6
        self.pair_steps = 4
        self.min_payout = 90
        self.entry_lead_seconds = DEFAULT_LEAD_SECONDS

        # ==========================================
        # إعدادات ميزة قناة الإشارات الخارجية المستقلة (SIGNALS MODE)
        # ==========================================
        self.sig_base_amount = 1.0
        self.sig_mtg_steps = 2
        self.sig_mtg_multiplier = 2.0  # يمكن ضبطه إلى ×1 (مبلغ ثابت) أو ×2 أو ×3 أو أي رقم عشري
        self.sig_source_chat_id = SIGNAL_SOURCE_CHAT_ID
        self.sig_source_username = SIGNAL_SOURCE_USERNAME
        self.sig_pending_queue = []
        self.telethon_connected = False
        self.sig_recent_ids = set()
        self.sig_stats_date = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        self.sig_daily_records = []
        self.sig_total_turnover = 0.0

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
        self.config_account_idx = 0
        self.multi_accounts_enabled = False  # Single broker connection; no order mirroring.
        self.sub_ws_clients = {}
        self.sub_ws_auth = {}
        self.sub_ws_balances = {}
        self.sub_ws_start_bal = {}
        self.sub_ws_active_trades = {}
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
        self.effective_base_amount = 1.0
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
        self.channel_queues = {source: asyncio.Queue() for source in OUTPUT_CHANNEL_VARS}
        self.output_channels = self._load_output_channels()
        self._channel_input = None
        self._profile_upload_target = None
        self._joker_status = {}
        self._future_publications = OrderedDict()  # key -> (direction, signal UID)
        self.signal_seq = 0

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
        # Deployment settings take precedence over stale saved source IDs.
        self.future_channel_id = os.getenv("FUTURE_CHANNEL_ID", "").strip() or self.future_channel_id
        self.jocker_chat_id = os.getenv("JOCKER15M_CHAT_ID", "").strip() or self.jocker_chat_id
        self.jocker1m_chat_id = os.getenv("JOCKER1M_CHAT_ID", "").strip() or self.jocker1m_chat_id
        self._load_channel_overrides()
        self._future_history_refresh = asyncio.Event()
        self._future_next_prune = 0.0
        self._joker_accepted = OrderedDict()
        self._joker_listener_since = time.time()
        self._joker_publish_status = {}
        self._seen_order_ids = OrderedDict()
        self._next_order_request_id = 0
        self._connection_auth_frame = None
        self._last_bot_poll = None
        self._boot_monotonic = time.monotonic()

    # ==========================================
    # حفظ واستعادة الإحصائيات والحدود بشكل خفيف
    # ==========================================
    def _load_bot_state(self):
        if not os.path.exists(STATE_FILE):
            return
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                st = json.load(f)
            if isinstance(st, dict):
                today_str = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
                if st.get("stats_date") == today_str:
                    self.stats_date = today_str
                    self.daily_records = list(st.get("daily_records", []))
                    self.total_turnover = float(st.get("total_turnover", 0.0))
                if st.get("sig_stats_date") == today_str:
                    self.sig_stats_date = today_str
                    self.sig_daily_records = list(st.get("sig_daily_records", []))
                    self.sig_total_turnover = float(st.get("sig_total_turnover", 0.0))
                if st.get("pulse_stats_date") == today_str:
                    self.pulse_stats_date = today_str
                    self.pulse_daily_records = list(st.get("pulse_daily_records", []))
                    self.pulse_total_turnover = float(st.get("pulse_total_turnover", 0.0))

                self.pulse_base_amount = float(st.get("pulse_base_amount", 10.0))
                self.pulse_mtg_steps = int(st.get("pulse_mtg_steps", 1))
                self.pulse_mtg_multiplier = float(st.get("pulse_mtg_multiplier", 2.0))
                self.pulse_strength_level = str(st.get("pulse_strength_level", "HIGH")).upper()
                self.pulse_rsi_14_ob = float(st.get("pulse_rsi_14_ob", 67.5))
                self.pulse_rsi_14_os = float(st.get("pulse_rsi_14_os", 32.5))
                self.pulse_rsi_7_ob = float(st.get("pulse_rsi_7_ob", 72.5))
                self.pulse_rsi_7_os = float(st.get("pulse_rsi_7_os", 27.5))
                self.pulse_bb_zone = float(st.get("pulse_bb_zone", 0.80))
                self.pulse_stoch_ob = float(st.get("pulse_stoch_ob", 77.0))
                self.pulse_stoch_os = float(st.get("pulse_stoch_os", 23.0))
                self.pulse_min_body_ratio = float(st.get("pulse_min_body_ratio", 0.33))
                self.pulse_entry_extra_delay = float(st.get("pulse_entry_extra_delay", 0.35))

                if st.get("future_stats_date") == today_str:
                    self.future_stats_date = today_str
                    self.future_daily_records = list(st.get("future_daily_records", []))
                    self.future_total_turnover = float(st.get("future_total_turnover", 0.0))

                self.future_base_amount = float(st.get("future_base_amount", 10.0))
                self.future_mtg_steps = int(st.get("future_mtg_steps", 1))
                self.future_mtg_multiplier = float(st.get("future_mtg_multiplier", 2.0))
                self.future_entry_delay = float(st.get("future_entry_delay", 0.0))
                self.future_win_limit_enabled = bool(st.get("future_win_limit_enabled", False))
                self.future_win_target_total = int(st.get("future_win_target_total", 4))
                self.future_win_remaining = int(st.get("future_win_remaining", self.future_win_target_total))
                self.future_loss_penalty = int(st.get("future_loss_penalty", 3))
                self.jocker_win_limit_enabled = bool(st.get("jocker_win_limit_enabled", False))
                self.jocker_win_target_total = int(st.get("jocker_win_target_total", 4))
                self.jocker_win_remaining = int(st.get("jocker_win_remaining", self.jocker_win_target_total))
                self.jocker_loss_penalty = int(st.get("jocker_loss_penalty", 3))
                self.jocker1m_win_limit_enabled = bool(st.get("jocker1m_win_limit_enabled", False))
                self.jocker1m_win_target_total = int(st.get("jocker1m_win_target_total", 4))
                self.jocker1m_win_remaining = int(st.get("jocker1m_win_remaining", self.jocker1m_win_target_total))
                self.jocker1m_loss_penalty = int(st.get("jocker1m_loss_penalty", 3))
                if st.get("future_channel_id"):
                    self.future_channel_id = str(st["future_channel_id"]).strip()
                if st.get("future_range_start_str"):
                    self.future_range_start_str = str(st["future_range_start_str"]).strip()
                if st.get("future_range_end_str"):
                    self.future_range_end_str = str(st["future_range_end_str"]).strip()

                saved_engine = str(st.get("bot_engine_mode", "CHESS")).upper()
                self.bot_engine_mode = saved_engine if saved_engine in ("CHESS", "SIGNALS", "FUTURE") else "CHESS"
                self.sig_base_amount = float(st.get("sig_base_amount", 10.0))
                self.sig_mtg_steps = int(st.get("sig_mtg_steps", 2))
                self.sig_mtg_multiplier = float(st.get("sig_mtg_multiplier", 2.0))
                if st.get("sig_source_chat_id"):
                    self.sig_source_chat_id = str(st["sig_source_chat_id"]).strip()

                self.limits_enabled = bool(st.get("limits_enabled", False))
                self.profit_limit = float(st.get("profit_limit", 50.0))
                self.loss_limit = float(st.get("loss_limit", 50.0))
                self.strict_chess_enabled = bool(st.get("strict_chess_enabled", False))
                self.sixth_candle_enabled = bool(st.get("sixth_candle_enabled", False))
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
                self.jocker_base_amount = float(st.get("jocker_base_amount", 10.0))
                self.jocker_mtg_steps = int(st.get("jocker_mtg_steps", 1))
                self.jocker_mtg_multiplier = float(st.get("jocker_mtg_multiplier", 2.0))
                self.jocker_entry_delay = float(st.get("jocker_entry_delay", 0.0))
                if st.get("jocker_chat_id"):
                    self.jocker_chat_id = str(st["jocker_chat_id"]).strip()
                self.jocker1m_base_amount = float(st.get("jocker1m_base_amount", 10.0))
                self.jocker1m_mtg_steps = int(st.get("jocker1m_mtg_steps", 1))
                self.jocker1m_mtg_multiplier = float(st.get("jocker1m_mtg_multiplier", 2.0))
                self.jocker1m_entry_delay = float(st.get("jocker1m_entry_delay", 0.0))
                if st.get("jocker1m_chat_id"):
                    self.jocker1m_chat_id = str(st["jocker1m_chat_id"]).strip()
                if st.get("jocker1m_stats_date") == today_str:
                    self.jocker1m_stats_date = today_str
                    self.jocker1m_daily_records = list(st.get("jocker1m_daily_records", []))
                    self.jocker1m_total_turnover = float(st.get("jocker1m_total_turnover", 0.0))
                if st.get("exploit_chat_id"):
                    self.exploit_chat_id = str(st["exploit_chat_id"]).strip()
                if isinstance(st.get("svc_channel_names"), dict):
                    for k, v in st["svc_channel_names"].items():
                        if k in self.svc_channel_names and str(v).strip():
                            self.svc_channel_names[k] = str(v).strip()
                if st.get("jocker_stats_date") == today_str:
                    self.jocker_stats_date = today_str
                    self.jocker_daily_records = list(st.get("jocker_daily_records", []))
                    self.jocker_total_turnover = float(st.get("jocker_total_turnover", 0.0))
                for key in ('base_amount', 'global_steps', 'pair_steps', 'max_locked_pairs', 'max_concurrent_trades', 'martingale_enabled', 'fast_mode'):
                    if key in st.get('portable_runtime', {}):
                        setattr(self, key, type(getattr(self, key))(st['portable_runtime'][key]))
                for key, value in st.get('joker5', {}).items():
                    if key in self.JOKER5_STATE and type(value) is type(getattr(self, key)):
                        setattr(self, key, value)
                saved_view = str(st.get("selected_service_view", self.bot_engine_mode)).upper()
                if saved_view in self.svc_enabled:
                    self.selected_service_view = saved_view
        except Exception as e:
            log("STATE_WARN", f"تعذر قراءة ملف الحالة: {e}")

    JOKER5_STATE = ('jocker5m_base_amount','jocker5m_mtg_steps','jocker5m_mtg_multiplier','jocker5m_entry_delay',
                    'jocker5m_win_limit_enabled','jocker5m_win_target_total','jocker5m_win_remaining','jocker5m_loss_penalty',
                    'jocker5m_stats_date','jocker5m_daily_records','jocker5m_total_turnover')

    JOKER5_STATE += tuple(k.replace("jocker5m_", "jocker5ai_") for k in JOKER5_STATE)

    def _save_bot_state(self):
        try:
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                json.dump({
                    "bot_engine_mode": self.bot_engine_mode,
                    "joker5": {k:getattr(self,k) for k in self.JOKER5_STATE},
                    "portable_runtime": {k: getattr(self, k) for k in ('base_amount', 'global_steps', 'pair_steps', 'max_locked_pairs', 'max_concurrent_trades', 'martingale_enabled', 'fast_mode')},
                    "sig_base_amount": self.sig_base_amount,
                    "sig_mtg_steps": self.sig_mtg_steps,
                    "sig_mtg_multiplier": self.sig_mtg_multiplier,
                    "sig_source_chat_id": self.sig_source_chat_id,
                    "stats_date": self.stats_date,
                    "daily_records": self.daily_records,
                    "total_turnover": self.total_turnover,
                    "pulse_base_amount": self.pulse_base_amount,
                    "pulse_mtg_steps": self.pulse_mtg_steps,
                    "pulse_mtg_multiplier": self.pulse_mtg_multiplier,
                    "pulse_strength_level": self.pulse_strength_level,
                    "pulse_rsi_14_ob": self.pulse_rsi_14_ob,
                    "pulse_rsi_14_os": self.pulse_rsi_14_os,
                    "pulse_rsi_7_ob": self.pulse_rsi_7_ob,
                    "pulse_rsi_7_os": self.pulse_rsi_7_os,
                    "pulse_bb_zone": self.pulse_bb_zone,
                    "pulse_stoch_ob": self.pulse_stoch_ob,
                    "pulse_stoch_os": self.pulse_stoch_os,
                    "pulse_min_body_ratio": self.pulse_min_body_ratio,
                    "pulse_entry_extra_delay": self.pulse_entry_extra_delay,
                    "sig_stats_date": self.sig_stats_date,
                    "sig_daily_records": self.sig_daily_records,
                    "sig_total_turnover": self.sig_total_turnover,
                    "future_base_amount": self.future_base_amount,
                    "future_mtg_steps": self.future_mtg_steps,
                    "future_mtg_multiplier": self.future_mtg_multiplier,
                    "future_entry_delay": self.future_entry_delay,
                    "future_win_limit_enabled": self.future_win_limit_enabled,
                    "future_win_target_total": self.future_win_target_total,
                    "future_win_remaining": self.future_win_remaining,
                    "future_loss_penalty": self.future_loss_penalty,
                    "jocker_win_limit_enabled": self.jocker_win_limit_enabled,
                    "jocker_win_target_total": self.jocker_win_target_total,
                    "jocker_win_remaining": self.jocker_win_remaining,
                    "jocker_loss_penalty": self.jocker_loss_penalty,
                    "jocker1m_win_limit_enabled": self.jocker1m_win_limit_enabled,
                    "jocker1m_win_target_total": self.jocker1m_win_target_total,
                    "jocker1m_win_remaining": self.jocker1m_win_remaining,
                    "jocker1m_loss_penalty": self.jocker1m_loss_penalty,
                    "future_channel_id": self.future_channel_id,
                    "future_range_start_str": self.future_range_start_str,
                    "future_range_end_str": self.future_range_end_str,
                    "pulse_stats_date": self.pulse_stats_date,
                    "pulse_daily_records": self.pulse_daily_records,
                    "pulse_total_turnover": self.pulse_total_turnover,
                    "future_stats_date": self.future_stats_date,
                    "future_daily_records": self.future_daily_records,
                    "future_total_turnover": self.future_total_turnover,
                    "limits_enabled": self.limits_enabled,
                    "profit_limit": self.profit_limit,
                    "loss_limit": self.loss_limit,
                    "strict_chess_enabled": self.strict_chess_enabled,
                    "sixth_candle_enabled": self.sixth_candle_enabled,
                    "selected_service_view": self.selected_service_view,
                    "svc_enabled": self.svc_enabled,
                    "svc_payout_filter_enabled": self.svc_payout_filter_enabled,
                    "svc_min_payout": self.svc_min_payout,
                    "jocker_base_amount": self.jocker_base_amount,
                    "jocker_mtg_steps": self.jocker_mtg_steps,
                    "jocker_mtg_multiplier": self.jocker_mtg_multiplier,
                    "jocker_entry_delay": self.jocker_entry_delay,
                    "jocker_chat_id": self.jocker_chat_id,
                    "jocker1m_base_amount": self.jocker1m_base_amount,
                    "jocker1m_mtg_steps": self.jocker1m_mtg_steps,
                    "jocker1m_mtg_multiplier": self.jocker1m_mtg_multiplier,
                    "jocker1m_entry_delay": self.jocker1m_entry_delay,
                    "jocker1m_chat_id": self.jocker1m_chat_id,
                    "jocker1m_stats_date": self.jocker1m_stats_date,
                    "jocker1m_daily_records": self.jocker1m_daily_records,
                    "jocker1m_total_turnover": self.jocker1m_total_turnover,
                    "exploit_chat_id": self.exploit_chat_id,
                    "svc_channel_names": self.svc_channel_names,
                    "jocker_stats_date": self.jocker_stats_date,
                    "jocker_daily_records": self.jocker_daily_records,
                    "jocker_total_turnover": self.jocker_total_turnover,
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
                active_orig_base = self.sig_base_amount if self.bot_engine_mode == "SIGNALS" else self.base_amount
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
                f"🎯 <b>بلغت حد الربح؛ توقفت الأوامر الجديدة. يكفي اليوم، ولا حاجة لصفقة إضافية.</b>\n"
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
                f"🛑 <b>بلغت حد الخسارة؛ توقفت الأوامر الجديدة. خذ استراحة، ولا ترفع المبلغ لتعويض الخسارة.</b>\n"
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
    def _default_acc_settings(self) -> dict:
        return {
            "enabled": False,
            "is_demo": True,
            "base_amounts": {
                "CHESS": 1.0,
                "SIGNALS": 1.0,
                "FUTURE": 1.0,
                "JOCKER15M": 1.0, "JOCKER5M": 1.0, "JOCKER5M_AI": 1.0,
                "JOCKER1M_1M": 1.0,
                "EXPLOITS": 1.0,
            },
            "mtg_steps": {
                "CHESS": 4,
                "SIGNALS": 2,
                "FUTURE": 1,
                "JOCKER15M": 1, "JOCKER5M": 1, "JOCKER5M_AI": 1,
                "EXPLOITS": 1,
            },
            "mtg_mult": {
                "CHESS": 2.0,
                "SIGNALS": 2.0,
                "FUTURE": 2.0,
                "JOCKER15M": 2.0, "JOCKER5M": 2.0, "JOCKER5M_AI": 2.0,
                "EXPLOITS": 2.0,
            },
            "services": {"CHESS": True, "SIGNALS": False, "FUTURE": False,
                         "JOCKER15M": False, "JOCKER5M": False, "JOCKER5M_AI": False, "JOCKER1M_1M": False, "EXPLOITS": False},
            "limits_enabled": False,
            "profit_limit": 50.0,
            "loss_limit": 50.0,
        }

    def _normalize_account_record(self, acc: dict) -> dict:
        base_frame = acc.get("demo_auth_frame") or acc.get("live_auth_frame") or acc.get("auth_frame") or ""
        parsed = parse_auth_frame(base_frame) or {}
        uid = str(acc.get("uid") or parsed.get("uid") or "000000")
        demo_f = acc.get("demo_auth_frame") or acc.get("auth_frame") or ""
        live_f = acc.get("live_auth_frame") or ""
        has_dedicated_live = bool(acc.get("has_dedicated_live", False))
        if live_f and demo_f:
            d_p = parse_auth_frame(demo_f) or {}
            l_p = parse_auth_frame(live_f) or {}
            if l_p.get("session") and l_p.get("session") != d_p.get("session"):
                has_dedicated_live = True
        if not live_f:
            live_f = build_auth_frame_with_mode(demo_f, False)

        defaults = self._default_acc_settings()
        saved_cfg = acc.get("cfg") if isinstance(acc.get("cfg"), dict) else {}
        cfg = {
            "enabled": bool(saved_cfg.get("enabled", defaults["enabled"])),
            "is_demo": bool(saved_cfg.get("is_demo", defaults["is_demo"])),
            "base_amounts": {**defaults["base_amounts"], **(saved_cfg.get("base_amounts") or {})},
            "mtg_steps": {**defaults["mtg_steps"], **(saved_cfg.get("mtg_steps") or {})},
            "mtg_mult": {**defaults["mtg_mult"], **(saved_cfg.get("mtg_mult") or {})},
            "services": {**defaults["services"], **(saved_cfg.get("services") or {})},
            "manual_settings": saved_cfg["manual_settings"] if isinstance(saved_cfg.get("manual_settings"), dict) else {},
            "limits_enabled": bool(saved_cfg.get("limits_enabled", defaults["limits_enabled"])),
            "profit_limit": float(saved_cfg.get("profit_limit", defaults["profit_limit"])),
            "loss_limit": float(saved_cfg.get("loss_limit", defaults["loss_limit"])),
        }

        return {
            "name": acc.get("name", f"حساب {uid}"),
            "uid": uid,
            "demo_auth_frame": demo_f,
            "live_auth_frame": live_f,
            "has_dedicated_live": has_dedicated_live,
            "auth_frame": demo_f,
            "cfg": cfg,
        }

    def _apply_env_default_frames(self):
        # Never write sessions for different UIDs into the same account record.
        for frame, demo in ((DEFAULT_AUTH_FRAME, True), (DEFAULT_LIVE_AUTH_FRAME, False)):
            p = parse_auth_frame(frame)
            if not p or not p.get("session") or not p.get("uid"):
                continue
            uid = str(p["uid"])
            acc = next((a for a in self.accounts if str(a["uid"]) == uid), None)
            if acc is None:
                acc = self._normalize_account_record({"uid": uid, "demo_auth_frame": "", "live_auth_frame": ""})
                acc.update(demo_auth_frame="", live_auth_frame="", auth_frame="", has_dedicated_live=False)
                if len(self.accounts) == 1 and self.accounts[0]["uid"] == "000000":
                    self.accounts[0] = acc
                else:
                    self.accounts.append(acc)
            if demo:
                acc["demo_auth_frame"] = acc["auth_frame"] = build_auth_frame_with_mode(frame, True)
            else:
                acc["live_auth_frame"] = build_auth_frame_with_mode(frame, False)
                acc["has_dedicated_live"] = True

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
            self.is_demo_mode = True
            self.accounts = [self._normalize_account_record({"uid": "000000", "name": "الحساب الافتراضي"})]
            self.active_account_idx = 0

        self._apply_env_default_frames()
        self._save_accounts_storage()
        self._sync_active_auth_frame()

    def _save_accounts_storage(self):
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False,
                                             dir=os.path.dirname(os.path.abspath(ACCOUNTS_FILE))) as f:
                tmp = f.name
                json.dump({"active_idx": self.active_account_idx, "is_demo_mode": self.is_demo_mode,
                           "accounts": self.accounts}, f, ensure_ascii=False, indent=2, allow_nan=False)
            os.replace(tmp, ACCOUNTS_FILE)
        except Exception as e:
            log("ACC_WARN", f"تعذر حفظ الحسابات: {type(e).__name__}")
        finally:
            if tmp and os.path.exists(tmp):
                os.unlink(tmp)

    def _sync_active_auth_frame(self):
        if not self.accounts:
            self.auth_frame = ""
            return
        self.active_account_idx = max(0, min(self.active_account_idx, len(self.accounts) - 1))
        acc = self.accounts[self.active_account_idx]
        field = "demo_auth_frame" if self.is_demo_mode else "live_auth_frame"
        frame = acc.get(field) or ""
        p = parse_auth_frame(frame)
        valid = p and p.get("session") and str(p.get("uid", "")) == str(acc["uid"])
        valid = valid and (self.is_demo_mode or acc.get("has_dedicated_live"))
        self.auth_frame = build_auth_frame_with_mode(frame, self.is_demo_mode) if valid else ""

    def _prepare_account_switch(self, demo: bool):
        self.manual_panel = None
        self.manual_amount_context = None
        self.manual_pending.clear()
        self.is_running = False
        self.authenticated = False
        self.is_demo_mode = demo
        self.get_active_account().setdefault("cfg", self._default_acc_settings())["is_demo"] = demo
        self.account_balance = None
        self.limit_start_balance = None
        self.reset_boost_state(reset_peak=True)
        self.full_reset_to_scanning("تغيير الحساب أو وضع التداول")
        for queue in (self.future_pending_queue, self.jocker1m_pending_queue, self.jocker_pending_queue, self.jocker5m_pending_queue, self.jocker5ai_pending_queue, self.exploit_pending_queue):
            queue.clear()
        self._sync_active_auth_frame()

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
            "auth_frame": demo_frame,
            "cfg": self.accounts[existing_idx].get("cfg", self._default_acc_settings()) if existing_idx is not None else self._default_acc_settings(),
        }

        if existing_idx is not None:
            self.accounts[existing_idx] = record
            self.active_account_idx = existing_idx
        else:
            self.accounts.append(record)
            self.active_account_idx = len(self.accounts) - 1

        self.config_account_idx = self.active_account_idx
        self._prepare_account_switch(True)
        self._sync_global_from_selected_account()
        self._save_accounts_storage()
        return record

    def update_active_account_single_mode(self, raw_frame: str, target_is_demo: bool) -> tuple[bool, str]:
        parsed = parse_auth_frame(raw_frame)
        if parsed is None or not parsed.get("session"):
            return False, "صيغة الجلسة غير صحيحة."

        acc = self.accounts[self.active_account_idx]
        uid = str(parsed.get("uid", acc["uid"]))
        if acc["uid"] != "000000" and uid != str(acc["uid"]):
            return False, "الجلسة تخص حسابًا آخر؛ أضفها كحساب مستقل."
        acc["uid"] = uid
        self.authenticated = False
        self.is_running = False
        self.full_reset_to_scanning("إيقاف لتحديث جلسة الحساب")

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
        self.effective_base_amount = self.sig_base_amount if self.bot_engine_mode == "SIGNALS" else self.base_amount
        if reset_peak:
            self.peak_balance = float(self.account_balance) if self.account_balance is not None else None

    def reset_daily_stats(self, target_scope: str | None = None):
        sc = (target_scope or self.selected_service_view or self.bot_engine_mode).upper()
        today_s = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        if sc == "ALL":
            self.stats_date = self.sig_stats_date = self.pulse_stats_date = self.future_stats_date = self.jocker_stats_date = today_s
            self.daily_records.clear()
            self.sig_daily_records.clear()
            self.pulse_daily_records.clear()
            self.future_daily_records.clear()
            self.jocker_daily_records.clear()
            self.total_turnover = self.sig_total_turnover = self.pulse_total_turnover = self.future_total_turnover = self.jocker_total_turnover = 0.0
        elif sc == "SIGNALS":
            self.sig_stats_date = today_s
            self.sig_daily_records.clear()
            self.sig_total_turnover = 0.0
        elif sc == "PULSE":
            self.pulse_stats_date = today_s
            self.pulse_daily_records.clear()
            self.pulse_total_turnover = 0.0
        elif sc == "FUTURE":
            self.future_stats_date = today_s
            self.future_daily_records.clear()
            self.future_total_turnover = 0.0
        elif sc == "JOCKER5M":
            self.jocker5m_stats_date = today_s
            self.jocker5m_daily_records.clear()
            self.jocker5m_total_turnover = 0.0
        elif sc == "JOCKER5M_AI":
            self.jocker5ai_stats_date = today_s
            self.jocker5ai_daily_records.clear()
            self.jocker5ai_total_turnover = 0.0
        elif sc == "JOCKER15M":
            self.jocker_stats_date = today_s
            self.jocker_daily_records.clear()
            self.jocker_total_turnover = 0.0
        elif sc == "EXPLOITS":
            self.exploit_stats_date = today_s
            self.exploit_daily_records.clear()
            self.exploit_total_turnover = 0.0
        else:
            self.stats_date = today_s
            self.daily_records.clear()
            self.total_turnover = 0.0
        self._save_bot_state()
        log("STATS_RESET", f"تم تصفير إحصائيات [{sc}] 🗑️")

    def record_trade_outcome(self, pair_name: str, is_win: bool, attempt_num: int, trade_source: str = "CHESS"):
        today_str = datetime.now(tz=TZ_UTC3).strftime("%Y-%m-%d")
        if trade_source == "SIGNALS":
            if today_str != self.sig_stats_date:
                self.sig_stats_date = today_str
                self.sig_daily_records.clear()
                self.sig_total_turnover = 0.0
            self.sig_daily_records.append({
                "pair": pair_name,
                "result": "WIN" if is_win else "LOSS",
                "step": attempt_num
            })
        elif trade_source == "PULSE":
            if today_str != self.pulse_stats_date:
                self.pulse_stats_date = today_str
                self.pulse_daily_records.clear()
                self.pulse_total_turnover = 0.0
            self.pulse_daily_records.append({
                "pair": pair_name,
                "result": "WIN" if is_win else "LOSS",
                "step": attempt_num
            })
        elif trade_source == "FUTURE":
            if today_str != self.future_stats_date:
                self.future_stats_date = today_str
                self.future_daily_records.clear()
                self.future_total_turnover = 0.0
            self.future_daily_records.append({
                "pair": pair_name,
                "result": "WIN" if is_win else "LOSS",
                "step": attempt_num
            })
        elif trade_source == "JOCKER5M":
            if today_str != self.jocker5m_stats_date:
                self.jocker5m_stats_date = today_str
                self.jocker5m_daily_records.clear()
                self.jocker5m_total_turnover = 0.0
            self.jocker5m_daily_records.append({
                "pair": pair_name,
                "result": "WIN" if is_win else "LOSS",
                "step": attempt_num
            })
        elif trade_source == "JOCKER5M_AI":
            if today_str != self.jocker5ai_stats_date:
                self.jocker5ai_stats_date = today_str
                self.jocker5ai_daily_records.clear()
                self.jocker5ai_total_turnover = 0.0
            self.jocker5ai_daily_records.append({
                "pair": pair_name,
                "result": "WIN" if is_win else "LOSS",
                "step": attempt_num
            })
        elif trade_source == "JOCKER15M":
            if today_str != self.jocker_stats_date:
                self.jocker_stats_date = today_str
                self.jocker_daily_records.clear()
                self.jocker_total_turnover = 0.0
            self.jocker_daily_records.append({
                "pair": pair_name,
                "result": "WIN" if is_win else "LOSS",
                "step": attempt_num
            })
        elif trade_source == "JOCKER1M_1M":
            if today_str != self.jocker1m_stats_date:
                self.jocker1m_stats_date = today_str
                self.jocker1m_daily_records.clear()
                self.jocker1m_total_turnover = 0.0
            self.jocker1m_daily_records.append({"pair": pair_name, "result": "WIN" if is_win else "LOSS", "step": attempt_num})
        elif trade_source == "EXPLOITS":
            if today_str != self.exploit_stats_date:
                self.exploit_stats_date = today_str
                self.exploit_daily_records.clear()
                self.exploit_total_turnover = 0.0
            self.exploit_daily_records.append({
                "pair": pair_name,
                "result": "WIN" if is_win else "LOSS",
                "step": attempt_num
            })
        else:
            if today_str != self.stats_date:
                self.stats_date = today_str
                self.daily_records.clear()
                self.total_turnover = 0.0
            self.daily_records.append({
                "pair": pair_name,
                "result": "WIN" if is_win else "LOSS",
                "step": attempt_num
            })
        self._save_bot_state()

    def format_daily_stats_report(self, force_source: str | None = None) -> str:
        src = force_source or self.selected_service_view or self.bot_engine_mode
        if src == "ALL":
            records = (
                self.daily_records
                + self.sig_daily_records
                + self.pulse_daily_records
                + self.future_daily_records
                + self.jocker_daily_records
            )
            turnover_val = (
                self.total_turnover
                + self.sig_total_turnover
                + self.pulse_total_turnover
                + self.future_total_turnover
                + self.jocker_total_turnover
            )
            title_badge = "🌐 الإحصائيات الشاملة (جميع الخدمات)"
        elif src == "SIGNALS":
            records = self.sig_daily_records
            turnover_val = self.sig_total_turnover
            title_badge = "📡 إحصائيات قناة الإشارات (Signals)"
        elif src == "PULSE":
            records = self.pulse_daily_records
            turnover_val = self.pulse_total_turnover
            title_badge = "⚡ إحصائيات القنص السريع (Pulse Sniper)"
        elif src == "FUTURE":
            records = self.future_daily_records
            turnover_val = self.future_total_turnover
            title_badge = "🗓️ إحصائيات الإشارات المستقبلية (Future)"
        elif src == "JOCKER5M":
            records = self.jocker5m_daily_records
            turnover_val = self.jocker5m_total_turnover
            title_badge = "🃏 إحصائيات Jocker5M"
        elif src == "JOCKER5M_AI":
            records = self.jocker5ai_daily_records
            turnover_val = self.jocker5ai_total_turnover
            title_badge = "🤖 إحصائيات Jocker5M AI"
        elif src == "JOCKER15M":
            records = self.jocker_daily_records
            turnover_val = self.jocker_total_turnover
            title_badge = "🃏 إحصائيات Jocker15M"
        elif src == "EXPLOITS":
            records = self.exploit_daily_records
            turnover_val = self.exploit_total_turnover
            title_badge = "🕳️ إحصائيات الثغرات (السوق الحقيقي)"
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

        return (
            f"╭━━━[ 🛡 <b>عبود تريدينج</b> ]━━━╮\n"
            f"┃ 📊 <b>{title_badge}</b>\n"
            f"┃ 📅 <code>{date_header}</code>\n"
            f"┃ ⏱ POCKET OPTION • M1\n"
            f"┣━━━━━━━━━━━━━━━━━━━━━━━┫\n"
            f"┃ 🎯 <b>WIN RATE:</b> <b>{win_rate:.1f}%</b>  |  📡 <b>SIGNALS:</b> <b>{total_signals}</b>\n"
            f"┃ 🟢 <b>{win_count} WINS</b>      🔴 <b>{loss_count} LOSSES</b>\n"
            f"┃ 💵 <b>عائد التداول:</b> <b>${turnover_str}</b>\n"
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
        if src == "SIGNALS":
            orig = self.sig_base_amount
        elif src == "PULSE":
            orig = self.pulse_base_amount
        elif src == "FUTURE":
            orig = self.future_base_amount
        elif src == "JOCKER5M":
            orig = self.jocker5m_base_amount
        elif src == "JOCKER5M_AI":
            orig = self.jocker5ai_base_amount
        elif src == "JOCKER15M":
            orig = self.jocker_base_amount
        elif src == "JOCKER1M_1M":
            orig = self.jocker1m_base_amount
        elif src == "EXPLOITS":
            orig = self.exploit_base_amount
        else:
            orig = self.base_amount
        if self.boost_enabled and self.in_boost_recovery:
            return orig + self.boost_increment
        return orig

    def get_trade_ladder(self, custom_base: float | None = None, source: str | None = None) -> list[float]:
        src = source or self.bot_engine_mode
        active_base = custom_base if custom_base is not None else self.get_current_entry_base(source=src)
        if src in ("SIGNALS", "PULSE", "FUTURE", "JOCKER5M", "JOCKER5M_AI", "JOCKER15M", "JOCKER1M_1M", "EXPLOITS"):
            if src == "SIGNALS":
                steps_cfg, mult_cfg = self.sig_mtg_steps, self.sig_mtg_multiplier
            elif src == "PULSE":
                steps_cfg, mult_cfg = self.pulse_mtg_steps, self.pulse_mtg_multiplier
            elif src == "FUTURE":
                steps_cfg, mult_cfg = self.future_mtg_steps, self.future_mtg_multiplier
            elif src == "JOCKER5M":
                steps_cfg, mult_cfg = self.jocker5m_mtg_steps, self.jocker5m_mtg_multiplier
            elif src == "JOCKER5M_AI":
                steps_cfg, mult_cfg = self.jocker5ai_mtg_steps, self.jocker5ai_mtg_multiplier
            elif src == "JOCKER15M":
                steps_cfg, mult_cfg = self.jocker_mtg_steps, self.jocker_mtg_multiplier
            elif src == "JOCKER1M_1M":
                steps_cfg, mult_cfg = self.jocker1m_mtg_steps, self.jocker1m_mtg_multiplier
            else:
                steps_cfg, mult_cfg = self.exploit_mtg_steps, self.exploit_mtg_multiplier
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
        alt = base_code if is_otc else f"{base_code}_otc"
        if not self.open_assets:
            return exact
        if exact in self.open_assets:
            return exact
        if alt in self.open_assets:
            return alt
        return exact

    def get_ws_url(self) -> str:
        if self.is_demo_mode:
            return "wss://demo-api-eu.po.market/socket.io/?EIO=4&transport=websocket"
        return "wss://api-eu.po.market/socket.io/?EIO=4&transport=websocket"

    def get_server_now(self) -> float:
        return time.time() + self.server_hour_shift

    def refresh_mode_state(self):
        if self.active_trades:
            self.mode = "IN_TRADE"
        elif self.locked_candidates or self.sig_pending_queue or self.pulse_pending_signal or self.future_pending_queue or self.jocker_pending_queue or self.jocker5m_pending_queue or self.jocker5ai_pending_queue or self.jocker1m_pending_queue:
            self.mode = "LOCKED"
        else:
            self.mode = "SCANNING"

    @staticmethod
    def _load_output_channels():
        destinations = {}
        for source, var in OUTPUT_CHANNEL_VARS.items():
            value = os.getenv(var, '').strip()
            if source == 'CHESS' and not value:
                value = os.getenv('CHANNEL_ID', '').strip()
            value = value or DEFAULT_OUTPUT_CHANNELS.get(source, '')
            if re.fullmatch(r'-100[0-9]+', value):
                destinations[source] = value
            elif value:
                log('CHANNEL_CONFIG', f'{var}: يلزم معرّف رقمي يبدأ بـ -100')
        invalid = {v for v in destinations.values() if list(destinations.values()).count(v) > 1}
        if invalid:
            log('CHANNEL_CONFIG', 'توجد وجهات مكررة؛ عُطّل النشر إلى الوجهات المشتركة')
        return {k:v for k,v in destinations.items() if v not in invalid}

    CHANNEL_LABELS = {'CHESS':'الشطرنج', 'JOCKER1M_1M':'الجوكر 1M', 'JOCKER5M':'الجوكر 5M', 'JOCKER5M_AI':'الجوكر 5M AI', 'JOCKER15M':'الجوكر 15M',
                      'FUTURE':'المستقبلية', 'EXPLOITS':'الدخول اليدوي', 'SIGNALS':'الإشارات الخارجية'}
    FIVE_SERVICES = {"JOCKER5M":"jocker5m_", "JOCKER5M_AI":"jocker5ai_"}
    JOKER_SOURCES = {'JOCKER1M_1M':'jocker1m_chat_id', 'JOCKER15M':'jocker_chat_id', 'JOCKER5M':'jocker5m_chat_id', 'JOCKER5M_AI':'jocker5ai_chat_id'}

    @staticmethod
    def _channel_ref(raw, *, output=False):
        raw = str(raw or '').strip()
        link = re.fullmatch(r'https?://(?:www\.)?t\.me/([A-Za-z][A-Za-z0-9_]{3,31})/?', raw, re.I)
        if link:
            raw = '@' + link[1]
        if re.fullmatch(r'@[A-Za-z][A-Za-z0-9_]{3,31}', raw):
            return raw.lower()
        if re.fullmatch(r'-100[1-9][0-9]{2,14}', raw):
            return raw
        if not output and re.fullmatch(r'[1-9][0-9]{2,14}', raw):
            return '-100' + raw
        raise ValueError('channel reference')

    def _load_channel_overrides(self):
        self._channel_overrides = {'out': {}, 'in': {}}
        try:
            with open(CHANNEL_SETTINGS_FILE, encoding='utf-8') as f:
                data = json.loads(f.read(16384))
            for mode, valid in (('out', OUTPUT_CHANNEL_VARS), ('in', self.JOKER_SOURCES)):
                for key, raw in data.get(mode, {}).items():
                    if key in valid:
                        self._channel_overrides[mode][key] = self._channel_ref(raw, output=True)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, AttributeError):
            log('CHANNEL_CONFIG', 'تعذر قراءة بعض إعدادات القنوات المحفوظة')
        self.output_channels.update(self._channel_overrides['out'])
        for key, value in self._channel_overrides['in'].items():
            setattr(self, self.JOKER_SOURCES[key], value)
        counts = list(self.output_channels.values())
        self.output_channels = {k:v for k,v in self.output_channels.items() if counts.count(v) == 1}

    def _commit_channel(self, mode, source, value):
        data = {k: dict(v) for k,v in self._channel_overrides.items()}
        data[mode][source] = value
        temp = None
        try:
            directory = os.path.dirname(os.path.abspath(CHANNEL_SETTINGS_FILE))
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=directory, delete=False) as f:
                temp = f.name
                json.dump(data, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp, CHANNEL_SETTINGS_FILE)
        finally:
            if temp and os.path.exists(temp):
                os.unlink(temp)
        self._channel_overrides = data
        if mode == 'out':
            self.output_channels[source] = value
        else:
            setattr(self, self.JOKER_SOURCES[source], value)
            queue = self._joker_queue(source)
            queue.clear()
            self.refresh_mode_state()

    def _channels_panel(self):
        lines = ['📡 <b>قنوات النشر والمصادر</b>', 'اختر الخدمة ثم أرسل المعرّف أو @اسم_القناة أو وجّه منشورًا منها.']
        rows = []
        for key, label in self.CHANNEL_LABELS.items():
            configured = self.output_channels.get(key, 'غير مضبوطة')
            lines.append(f'{label}: <code>{html.escape(configured)}</code>')
            row = [{'text': f'📤 {label}', 'callback_data': f'chan:out:{key}'}]
            if key in self.JOKER_SOURCES:
                lines.append(f'↳ المصدر: <code>{html.escape(getattr(self, self.JOKER_SOURCES[key]))}</code> · التنفيذ {"مفعّل" if self.svc_enabled.get(key) else "متوقف"}')
                lines.append('↳ آخر إشارة: ' + html.escape(self._joker_status.get(key, 'لا يوجد منذ بدء العملية')))
                lines.append('↳ النشر: ' + html.escape(self._joker_publish_status.get(key, 'لا يوجد تأكيد بعد')))
                row.append({'text':'📥 المصدر', 'callback_data':f'chan:in:{key}'})
                row.append({'text':'⏸ إيقاف' if self.svc_enabled.get(key) else '▶ تفعيل', 'callback_data':f'chanflip:{key}'})
            rows.append(row)
        lines += ['', f'تداول: {"مفعّل" if self.is_running else "متوقف"} · الوسيط: {"متصل" if self.authenticated else "غير مصادق"} · Telethon: {"متصل" if self.telethon_connected else "غير متصل"}']
        rows.append([{'text':'↩ الرئيسية', 'callback_data':'cmd_status'}])
        return '\n'.join(lines), {'inline_keyboard': rows}

    async def _handle_channel_input(self, text, forwarded):
        mode, source = self._channel_input
        try:
            ref = self._channel_ref(forwarded.get('id') if forwarded and forwarded.get('type') == 'channel' else text, output=(mode=='out'))
        except ValueError:
            await self.send_admin('معرّف غير صالح. أرسل معرّف قناة يبدأ بـ -100 أو @اسم_القناة أو وجّه منشورًا منها.')
            return
        # For private sources the user session may have access even if the Bot API doesn't.
        res = await self.tg_api('getChat', {'chat_id':ref}, req_timeout=5, retries=1)
        if res and res.get('ok'):
            chat = res.get('result', {})
            if chat.get('type') != 'channel':
                await self.send_admin('اختر قناة بث، لا مجموعة أو حسابًا شخصيًا.')
                return
            ref = str(chat['id'])
        elif mode == 'out' or ref.startswith('@'):
            await self.send_admin('تعذّر التحقق من القناة. أضف البوت للقناة؛ للمصدر الخاص عبر Telethon استخدم المعرّف الرقمي أو وجّه منشورًا منها.')
            return
        other_inputs = [getattr(self, attr) for k,attr in self.JOKER_SOURCES.items() if mode != 'in' or k != source]
        other_inputs.extend([self.future_channel_id, self.sig_source_chat_id])
        ref_key = self._normalize_chat_id_key(ref)
        if (mode == 'in' and self._is_output_channel(ref)) or any(ref_key == self._normalize_chat_id_key(v) for v in other_inputs):
            await self.send_admin('تتداخل القناة مع مصدر أو وجهة أخرى. اختر قناة منفصلة لكل مسار.')
            return
        if mode == 'out':
            if any(k != source and self._normalize_chat_id_key(v) == ref_key for k,v in self.output_channels.items()):
                await self.send_admin('قناة النشر مستخدمة لخدمة أخرى.')
                return
            test = await self.tg_api('sendMessage', {'chat_id':ref, 'text':'✅ اختبار النشر — ' + self.CHANNEL_LABELS[source]}, req_timeout=6, retries=1)
            if not test or not test.get('ok'):
                await self.send_admin('لم يصل اختبار النشر. أعطِ البوت صلاحية نشر الرسائل ثم أعد المحاولة.')
                return
        try:
            self._commit_channel(mode, source, ref)
        except OSError:
            await self.send_admin('لم يُحفظ المعرّف: راجع صلاحية الكتابة في مجلد إعدادات القنوات.')
            return
        self.awaiting_input = self._channel_input = None
        panel, keys = self._channels_panel()
        note = 'تم الحفظ واجتاز النشر الاختبار.' if mode == 'out' else 'حُفظ المصدر؛ اختبر وصول منشور جديد. الحفظ لا يشغّل التداول.'
        await self.send_admin(note + '\n\n' + panel, keys)

    def _is_output_channel(self, chat_id):
        channel = self._normalize_chat_id_key(chat_id)
        return bool(channel) and any(channel == self._normalize_chat_id_key(v) for v in self.output_channels.values())

    def enqueue_new_signal(self, text: str, *, source: str = 'CHESS') -> SignalID:
        self.signal_seq += 1
        uid = (source, self.signal_seq)
        self.channel_queues[source].put_nowait(('NEW', uid, text))
        return uid

    def enqueue_signal_reply(self, signal_uid: SignalID | None, text: str):
        if signal_uid is None:
            return
        self.channel_queues[signal_uid[0]].put_nowait(('REPLY', signal_uid, text))

    async def ensure_subscribed(self, pair: str):
        ws = self.ws
        if ws and self.authenticated and pair not in self.subscribed_pairs:
            try:
                await ws.send('42' + json.dumps(["subfor", pair]))
                if ws is self.ws and self.authenticated:
                    self.subscribed_pairs.add(pair)
            except Exception as exc:
                log("SUB_WARN", type(exc).__name__)

    def switch_pair_keep_global(self, reason: str):
        log("MODE", f"تغيير الزوج مع استمرار التدبيل العام ({self.global_step_index + 1}/{self.global_steps}) — {reason}")
        self.mode = "SCANNING"
        self.locked_candidates.clear()
        self.active_trades.clear()

    def full_reset_to_scanning(self, reason: str):
        if not self.is_running:
            self.manual_pending.clear()
        log("MODE", f"إعادة ضبط كاملة والعودة للمسح ({reason})")
        self.mode = "SCANNING"
        self.locked_candidates.clear()
        self.sig_pending_queue.clear()
        self.pulse_pending_signal = None
        if "إيقاف" in reason or "حد" in reason:
            for queue in (self.future_pending_queue, self.jocker1m_pending_queue, self.jocker_pending_queue, self.jocker5m_pending_queue, self.jocker5ai_pending_queue, self.exploit_pending_queue):
                queue.clear()
        self.active_trades.clear()
        self.global_step_index = 0
        self.pending_martingale_steps.clear()
        self.waiting_initial_balance = False

    # ==========================================
    # واجهة التحكم (زر جانبي للتبديل بين الشطرنج وقناة الإشارات)
    # ==========================================
    def build_main_keyboard(self, section=None) -> dict:
        toggle_btn = (
            {"text": "⏹ إيقاف البوت", "callback_data": "cmd_stop"}
            if self.is_running
            else {"text": "▶️ تشغيل البوت", "callback_data": "cmd_start"}
        )

        svc_titles = {
            "CHESS": "♟ الشطرنج",
            "SIGNALS": "📡 الإشارات الخارجية",
            "FUTURE": "🗓️ المستقبلية",
            "JOCKER5M": "🃏 Jocker5M", "JOCKER5M_AI": "🤖 Jocker5M AI", "JOCKER15M": "🃏 Jocker15M",
            "JOCKER1M_1M": "🃏 Jocker1M",
            "EXPLOITS": "🕳️ الثغرات",
        }
        acc = self._get_target_cfg_account()
        acc_sv = self.svc_enabled if acc is self.get_active_account() else acc.get("cfg", {}).get("services", {})

        mk_svc_btn = lambda code: {
            "text": f"{'🟢' if acc_sv.get(code, self.svc_enabled.get(code)) else '🔴'} {'▶ ' if self.selected_service_view == code else ''}{svc_titles[code]}",
            "callback_data": f"select_svc_view_{code}"
        }

        cur_view = self.selected_service_view if self.selected_service_view in svc_titles else "CHESS"
        cur_amt, cur_stp, cur_mlt, cur_svc_on = self._get_acc_svc_config_snapshot(acc, cur_view)
        cur_svc_toggle = {
            "text": f"{'⏹ إيقاف' if cur_svc_on else '▶️ تشغيل'} {svc_titles[cur_view]}",
            "callback_data": f"toggle_svc_run_{cur_view}"
        }

        p_filt_on = self.svc_payout_filter_enabled.get(cur_view, False)
        p_filt_val = self.svc_min_payout.get(cur_view, self.min_payout)
        p_filt_toggle_btn = {
            "text": f"📈 شرط النسبة ({p_filt_val}%): {'🟢' if p_filt_on else '🔴'}",
            "callback_data": f"toggle_svc_payout_{cur_view}"
        }
        p_filt_set_btn = {
            "text": "🎚 تعديل النسبة",
            "callback_data": f"set_svc_payout_{cur_view}"
        }

        mode_btn = (
            {"text": "🧪 الوضع: تجريبي (Demo)", "callback_data": "toggle_account_mode"}
            if self.is_demo_mode
            else {"text": "💵 الوضع: حقيقي (Live) 🔥", "callback_data": "toggle_account_mode"}
        )
        active_multi_cnt = sum(1 for i, a in enumerate(self.accounts) if i == self.active_account_idx or a.get("cfg", {}).get("enabled"))
        accounts_btn = {
            "text": f"👥 إدارة الحسابات ({active_multi_cnt}/{len(self.accounts)})",
            "callback_data": "menu_accounts"
        }
        limits_btn = {
            "text": f"🎯 الحدود: {'🟢' if self.limits_enabled else '🔴'}",
            "callback_data": "menu_limits"
        }
        boost_btn = {
            "text": f"🛡️ التعزيز: {'🟢' if self.boost_enabled else '🔴'}",
            "callback_data": "menu_boost"
        }

        if cur_view in self.FIVE_SERVICES:
            prefix = self.FIVE_SERVICES[cur_view]
            def get(key): return getattr(self, prefix + key)
            def button(label, action): return {'text':label, 'callback_data':f'five:{cur_view}:{action}'}
            svc_specific_rows = [
                [button(f'💵 المبلغ (${cur_amt:g})','amount'), button(f'🔁 التدبيلات ({cur_stp})','steps')],
                [button(f'✖️ المضاعف (×{cur_mlt:g})','mult'), button(f'⏱ التأخير (+{get("entry_delay"):g}ث)','delay')],
                [button(f'🎯 هدف الرابحة: {"🟢" if get("win_limit_enabled") else "🔴"} ({get("win_remaining")}/{get("win_target_total")})','toggle'),
                 button(f'🔢 الهدف ({get("win_target_total")}) / +{get("loss_penalty")}','goal')],
                [{'text': '📢 قناة المصدر','callback_data':f'chan:in:{cur_view}'}, button(f'📋 المجدولة ({len(self._joker_queue(cur_view))})','queue')],
                [button('📊 تحليل فترة الخدمة','period')],
            ]
        elif cur_view == "JOCKER15M":
            jmult_lbl = f"×{cur_mlt:g}" + (" (ثابت)" if cur_mlt == 1 else "")
            svc_specific_rows = [
                [
                    {"text": f"💵 المبلغ (${cur_amt:g})", "callback_data": "set_jocker_amount"},
                    {"text": f"🔁 التدبيلات ({cur_stp})", "callback_data": "set_jocker_steps"}
                ],
                [
                    {"text": f"✖️ المضاعف ({jmult_lbl})", "callback_data": "set_jocker_mult"},
                    {"text": f"⏱ التأخير (+{self.jocker_entry_delay:g}ث)", "callback_data": "set_jocker_delay"}
                ],
                [
                    {
                        "text": f"🎯 هدف الرابحة: {'🟢' if self.jocker_win_limit_enabled else '🔴'} ({self.jocker_win_remaining}/{self.jocker_win_target_total})",
                        "callback_data": "toggle_jocker_win_limit"
                    },
                    {
                        "text": f"🔢 الهدف ({self.jocker_win_target_total}) / +{self.jocker_loss_penalty}",
                        "callback_data": "set_jocker_win_target"
                    }
                ],
                [
                    {"text": "📢 قناة Jocker15M", "callback_data": "set_jocker_chat"},
                    {"text": f"📋 المجدولة ({len(self.jocker_pending_queue)})", "callback_data": "jocker_view_queue"}
                ],
                [
                    {"text": "📊 تحليل فترة Jocker15M", "callback_data": "jocker_analyze_period"}
                ]
            ]
        elif cur_view == "JOCKER1M_1M":
            j1mult_lbl = f"×{cur_mlt:g}" + (" (ثابت)" if cur_mlt == 1 else "")
            svc_specific_rows = [
                [
                    {"text": f"💵 المبلغ (${cur_amt:g})", "callback_data": "set_jocker1m_amount"},
                    {"text": f"🔁 التدبيلات ({cur_stp})", "callback_data": "set_jocker1m_steps"}
                ],
                [
                    {"text": f"✖️ المضاعف ({j1mult_lbl})", "callback_data": "set_jocker1m_mult"},
                    {"text": f"⏱ التأخير (+{self.jocker1m_entry_delay:g}ث)", "callback_data": "set_jocker1m_delay"}
                ],
                [
                    {
                        "text": f"🎯 هدف الرابحة: {'🟢' if self.jocker1m_win_limit_enabled else '🔴'} ({self.jocker1m_win_remaining}/{self.jocker1m_win_target_total})",
                        "callback_data": "toggle_jocker1m_win_limit"
                    },
                    {
                        "text": f"🔢 الهدف ({self.jocker1m_win_target_total}) / +{self.jocker1m_loss_penalty}",
                        "callback_data": "set_jocker1m_win_target"
                    }
                ],
                [
                    {"text": "📢 قناة Jocker1M", "callback_data": "set_jocker1m_chat"},
                    {"text": f"📋 المجدولة ({len(self.jocker1m_pending_queue)})", "callback_data": "jocker1m_view_queue"}
                ],
                [
                    {"text": "📊 تحليل فترة Jocker1M", "callback_data": "jocker1m_analyze_period"}
                ]
            ]
        elif cur_view == "EXPLOITS":
            svc_specific_rows = [[{"text": "🎛 فتح لوحة الدخول اليدوي", "callback_data": "manual_open"}]]
        elif cur_view == "FUTURE":
            fmult_lbl = f"×{cur_mlt:g}" + (" (ثابت)" if cur_mlt == 1 else "")
            svc_specific_rows = [
                [
                    {"text": "📥 إضافة إشارات مستقبلية", "callback_data": "future_add_batch"},
                    {"text": f"📋 المجدولة ({len(self.future_pending_queue)})", "callback_data": "future_view_queue"}
                ],
                [
                    {"text": f"💵 المبلغ (${cur_amt:g})", "callback_data": "set_future_amount"},
                    {"text": f"🔁 التدبيلات ({cur_stp})", "callback_data": "set_future_steps"}
                ],
                [
                    {"text": f"✖️ المضاعف ({fmult_lbl})", "callback_data": "set_future_mult"},
                    {"text": f"⏱ التأخير (+{self.future_entry_delay:g}ث)", "callback_data": "set_future_delay"}
                ],
                [
                    {
                        "text": f"🎯 هدف الرابحة: {'🟢' if self.future_win_limit_enabled else '🔴'} ({self.future_win_remaining}/{self.future_win_target_total})",
                        "callback_data": "toggle_future_win_limit"
                    },
                    {
                        "text": f"🔢 الهدف ({self.future_win_target_total}) / +{self.future_loss_penalty}",
                        "callback_data": "set_future_win_target"
                    }
                ],
                [
                    {"text": "📊 تحليل فترة", "callback_data": "future_analyze_period"},
                    {"text": "🗑️ مسح الجدول", "callback_data": "future_clear_queue"}
                ]
            ]
        else:
            strict_chess_btn = {
                "text": f"⚔️ الشطرنج الشديد: {'🟢' if self.strict_chess_enabled else '🔴'}",
                "callback_data": "toggle_strict_chess"
            }
            sixth_btn = {
                "text": f"🕯️ الشمعة السادسة: {'🟢' if self.sixth_candle_enabled else '🔴'}",
                "callback_data": "toggle_sixth_candle"
            }
            ind_master_btn = {
                "text": f"📊 المؤشرات: {'🟢' if self.indicators_enabled else '🔴'}",
                "callback_data": "menu_indicators"
            }
            fast_btn = {
                "text": f"⚡ السريع: {'🟢' if self.fast_mode else '🔴'}",
                "callback_data": "toggle_fast_mode"
            }
            cont_btn = {
                "text": f"🔄 المواصلة: {'🟢' if self.continuation_enabled else '🔴'}",
                "callback_data": "toggle_cont"
            }
            mtg_toggle_btn = {
                "text": f"🔁 التدبيل: {'🟢' if self.martingale_enabled else '🔴'}",
                "callback_data": "toggle_martingale"
            }
            svc_specific_rows = [
                [strict_chess_btn, sixth_btn],
                [{"text": f"🔭 المسح: {self.get_scope_label()}", "callback_data": "menu_scope"}, ind_master_btn],
                [
                    {"text": f"👯 المزدوج ({self.max_locked_pairs})", "callback_data": "set_dual_pairs"},
                    {"text": f"🎯 الصفقات ({self.max_concurrent_trades}/{self.max_locked_pairs})", "callback_data": "set_concurrent_trades"}
                ],
                [fast_btn, cont_btn],
                [{"text": f"💵 المبلغ (${cur_amt:g})", "callback_data": "set_amount"}, mtg_toggle_btn],
                [
                    {"text": f"🌐 العام ({cur_stp})", "callback_data": "set_global_steps"},
                    {"text": f"🏛 الزوج ({self.pair_steps})", "callback_data": "set_pair_steps"}
                ],
                [{"text": f"⏱ التقديم ({self.entry_lead_seconds}ث)", "callback_data": "set_lead"}]
            ]

        back = [{"text": "↩ الرئيسية", "callback_data": "cmd_status"}]
        if section == 'services':
            rows = [[mk_svc_btn("CHESS"), mk_svc_btn("FUTURE")],
                    [mk_svc_btn("JOCKER1M_1M"), mk_svc_btn("JOCKER15M")], [mk_svc_btn("JOCKER5M"), mk_svc_btn("JOCKER5M_AI")], [mk_svc_btn("SIGNALS")], back]
        elif section == 'reports':
            rows = [[{"text": f"📊 {svc_titles[cur_view]}", "callback_data": f"stats_view_{cur_view}"},
                     {"text": "🌐 الإحصائيات الشاملة", "callback_data": "stats_view_ALL"}],
                    [{"text": "🔬 المحلل", "callback_data": "menu_analyzer"}, {"text": "📢 نشر التقرير", "callback_data": "stats_publish"}],
                    [{"text": "🗑 تصفير إحصائيات الخدمة", "callback_data": f"stats_reset_{cur_view}"}], back]
        elif section == 'control':
            rows = [[accounts_btn, mode_btn], [limits_btn, boost_btn], [{"text": "💾 حفظ واستعادة الإعدادات", "callback_data": "prefs_menu"}], back]
        elif section == 'service':
            rows = [[cur_svc_toggle], *svc_specific_rows, [p_filt_toggle_btn, p_filt_set_btn],
                    [{"text": "↩ الخدمات", "callback_data": "compact_services"}]]
        else:
            rows = [[toggle_btn, {"text": "↻ تحديث", "callback_data": "cmd_status"}],
                    [{"text": "🎛 دخول يدوي", "callback_data": "manual_open"}, {"text": "📡 قنوات النشر والمصادر", "callback_data": "channels_menu"}],
                    [{"text": "🧩 الخدمات", "callback_data": "compact_services"},
                     {"text": "⚙ الحساب والمخاطر", "callback_data": "compact_control"}],
                    [{"text": "📊 التقارير والمحلل", "callback_data": "compact_reports"},
                     {"text": "🔧 إعدادات الخدمة", "callback_data": "compact_service"}]]
        if section == 'service' and cur_view in self.JOKER_SOURCES:
            rows.insert(1, [{'text':'📋 لصق بطاقة فائتة','callback_data':f'jokerpaste:{cur_view}'}])
        return {"inline_keyboard": rows}

    def _queue_future_signals(self, text, now=None, posted_at=None, *, schedule=True):
        now = now or datetime.now(tz=TZ_UTC3)
        if posted_at is not None:
            post = posted_at.astimezone(TZ_UTC3) if isinstance(posted_at, datetime) else datetime.fromtimestamp(posted_at, TZ_UTC3)
            if post.date() != now.date():
                return 0, 0, 0
        items = parse_future_signals_batch(text, now)
        added = past = 0
        keys = {(q['po_symbol'], q['entry_epoch_utc'], q['duration_sec']): q['direction'] for q in self.future_pending_queue}
        for item in items:
            if item['entry_epoch_utc'] <= now.timestamp():
                past += 1
                continue
            key = item['po_symbol'], item['entry_epoch_utc'], item['duration_sec']
            if key in keys:
                if keys[key] != item['direction']:
                    log("FUTURE_CONFLICT", f"{key[0]} {item['entry_time_utc3_str']}: اتجاه متعارض؛ لم يُضف أمر آخر")
                continue
            previous = self._future_publications.get(key)
            if previous and previous[0] != item['direction']:
                log('FUTURE_CONFLICT', f"{key[0]}: اتجاه مختلف عن البطاقة المنشورة؛ لم يُجدول")
                continue
            uid = self._publish_future_card(item, key, schedule=schedule)
            if not schedule:
                continue
            keys[key] = item['direction']
            item['signal_uid'] = uid
            self.future_pending_queue.append(item)
            added += 1
        if added:
            self.future_pending_queue.sort(key=lambda q: q['entry_epoch_utc'])
            self.refresh_mode_state()
        return added, past, len(items)

    def _publish_future_card(self, item, key, *, schedule):
        previous = self._future_publications.get(key)
        if previous is not None:
            return previous[1]
        note = 'مجدولة لوقت الإشارة' if schedule else 'للنشر فقط؛ خدمة المستقبلية متوقفة'
        if schedule and not self.is_running:
            note = 'أُضيفت للجدول؛ التداول متوقف حاليًا'
        card = (f"🗓️ <b>إشارة مستقبلية {item['duration_label']}</b>\n"
                f"📊 <code>{html.escape(item['po_symbol'])}</code>\n"
                f"⏰ <code>{item['entry_time_utc3_str']}</code> [UTC+3]\n"
                f"🎯 {item['direction'].upper()}\n<i>{note}</i>")
        uid = self.enqueue_new_signal(card, source='FUTURE')
        self._future_publications[key] = (item['direction'], uid)
        if len(self._future_publications) > 4096:
            self._future_publications.popitem(last=False)
        return uid

    async def ingest_future_signals_text(self, text: str):
        added, past, parsed = self._queue_future_signals(text)
        if not parsed:
            await self.send_admin("⚠️ لم أجد إشارة مستقبلية صالحة. مثال: <code>EURUSD 14:01 1M CALL</code>، أو بطاقة متعددة الأسطر.")
            return
        await self.send_admin(
            f"📋 المستقبلية | المضاف: <code>{added}</code> | المتجاوز لفوات الوقت: <code>{past}</code> | في الجدول: <code>{len(self.future_pending_queue)}</code>",
            self.build_main_keyboard(),
        )

    def _source_channel_matches(self, target, chat_id, username=None):
        target = str(target or '').strip()
        if target.lstrip('-').isdigit():
            return bool(chat_id) and self._normalize_chat_id_key(target) == self._normalize_chat_id_key(chat_id)
        return bool(target and username) and target.lstrip('@').casefold() == username.lstrip('@').casefold()

    def _ingest_future_post(self, text, chat_id, username, posted_at):
        if posted_at is None or self._is_output_channel(chat_id) or not self._source_channel_matches(self.future_channel_id, chat_id, username):
            return 0
        added, _, _ = self._queue_future_signals(text, posted_at=posted_at, schedule=self.svc_enabled.get("FUTURE", False))
        if added:
            log('FUTURE_LIVE', f'تمت جدولة {added} من منشور جديد')
        return added

    async def _recover_future_today(self, client):
        target = self.future_channel_id
        if not self.svc_enabled.get('FUTURE') or not target:
            return 0
        entity_key = int('-100' + self._normalize_chat_id_key(target)) if target.lstrip('-').isdigit() else target.lstrip('@')
        try:
            try:
                entity = await client.get_input_entity(entity_key)
            except (ValueError, TypeError):
                entity = None
                # A fresh Telethon StringSession may not have cached a private channel's access hash.
                async for dialog in client.iter_dialogs():
                    if getattr(dialog, 'is_channel', False) and self._source_channel_matches(target, dialog.id, getattr(dialog.entity, 'username', None)):
                        entity = dialog.input_entity
                        break
                if entity is None:
                    raise ValueError('future channel not found')
            if self._is_output_channel(getattr(entity, 'channel_id', None) or target):
                log('CHANNEL_CONFIG', 'قناة مصدر المستقبلية تطابق قناة نشر؛ تم تجاهل السجل')
                return 0
            today = datetime.now(TZ_UTC3).date()
            posts = []
            async for msg in client.iter_messages(entity, limit=None):
                if not self.svc_enabled.get('FUTURE') or self.future_channel_id != target:
                    return 0
                if not msg.date:
                    continue
                date = msg.date.astimezone(TZ_UTC3).date()
                if date < today:
                    break
                if date == today:
                    posts.append(msg)
            added = 0
            for msg in reversed(posts):
                added += self._queue_future_signals(msg.raw_text or '', posted_at=msg.date)[0]
            log('FUTURE_HISTORY', f'تم فحص {len(posts)} من منشورات اليوم وجدولة {added} إشارة متبقية')
            return added
        except Exception as exc:
            log('FUTURE_HISTORY_ERR', f'{type(exc).__name__}؛ تأكّد من اشتراك جلسة Telethon في قناة المستقبلية وصحة المعرّف')
            return 0

    async def _future_history_worker(self, client):
        while True:
            await self._future_history_refresh.wait()
            self._future_history_refresh.clear()
            await self._recover_future_today(client)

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
                f"📢 <b>القناة:</b> <b>{html.escape(self.svc_channel_names.get('FUTURE', self.future_channel_id))}</b> (<code>{self.future_channel_id}</code>)\n"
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

    @staticmethod
    def _extract_msg_fingerprint(msg_obj) -> dict:
        if not msg_obj:
            return {"text": "", "sticker_uid": None}
        txt = (msg_obj.get("text") or msg_obj.get("caption") or "").strip()
        stk = msg_obj.get("sticker") or {}
        stk_uid = stk.get("file_unique_id") or stk.get("file_id") or None
        return {"text": txt, "sticker_uid": stk_uid}

    @staticmethod
    def _is_sig_like_text(txt: str) -> bool:
        if not txt:
            return False
        u = txt.upper()
        has_pair = bool(re.search(r'#?[A-Z]{2,6}/?[A-Z]{2,6}(?:[\s\-_]*OTC(?:P)?)?', u))
        has_dir = ("CALL" in u or "PUT" in u or "UP" in u or "DOWN" in u)
        return has_pair and has_dir

    @classmethod
    def _matches_sample_rule(cls, msg, sample_cfg: dict, kind: str) -> bool:
        if not sample_cfg:
            return False
        s_txt = (sample_cfg.get("text") or "").strip()
        s_stk = sample_cfg.get("sticker_uid")
        m_txt = (getattr(msg, "raw_text", None) or "").strip()
        m_stk_uid = None
        if getattr(msg, "sticker", None):
            m_stk_uid = getattr(msg.sticker, "file_unique_id", None) or getattr(msg.sticker, "id", None)

        if s_stk and m_stk_uid and str(s_stk) == str(m_stk_uid):
            return True

        if s_txt and m_txt:
            u_s = s_txt.upper()
            u_m = m_txt.upper()
            if kind == "SIGNAL":
                return cls._is_sig_like_text(m_txt)
            tokens = [tok for tok in re.findall(r'[A-Z0-9]+|[✅❌✔✖✓✗]+', u_s) if len(tok) >= 2 or tok in ("✅", "❌", "✔", "✖", "✓", "✗")]
            if tokens:
                return all(tok in u_m for tok in tokens)
            return u_s in u_m or u_m in u_s
        return False

    async def run_custom_channel_analyzer(self, start_str: str, end_str: str) -> str:
        start_dt = self._parse_dmy_date(start_str)
        end_dt = self._parse_dmy_date(end_str)
        if not start_dt or not end_dt:
            return "⚠️ صيغة التاريخ غير صحيحة. استخدم الصيغة: <code>1/11/2026</code> إلى <code>9/12/2026</code>"

        if start_dt > end_dt:
            start_dt, end_dt = end_dt, start_dt

        start_bound = start_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        end_bound = end_dt.replace(hour=23, minute=59, second=59, microsecond=0)

        if not TELETHON_AVAILABLE or not (TG_API_ID and TG_API_HASH and TG_SESSION_STRING):
            return (
                "⚠️ <b>تحليل القنوات الخارجية يتطلب ضبط متغيرات Telethon</b> "
                "(<code>TG_API_ID</code> / <code>TG_API_HASH</code> / <code>TG_SESSION_STRING</code>)."
            )

        raw_cid = (self.analyzer_chat_id or "").strip()
        if not raw_cid:
            return "⚠️ لم يتم تحديد آيدي القناة للمحلل بعد."

        client = None
        day_stats = {}
        scanned_msgs = 0

        try:
            client = TelegramClient(StringSession(TG_SESSION_STRING), int(TG_API_ID), TG_API_HASH)
            await client.connect()
            if not await client.is_user_authorized():
                return "❌ جلسة Telethon غير مصرح بها لقراءة القناة."

            if raw_cid.lstrip("-").isdigit():
                clean_num = raw_cid.replace("-100", "").lstrip("-")
                entity = int(f"-100{clean_num}")
            else:
                entity = raw_cid.lstrip("@")

            msgs_list = []
            async for msg in client.iter_messages(entity, limit=8000):
                if not msg or not msg.date:
                    continue
                msg_dt_utc3 = msg.date.astimezone(TZ_UTC3)
                if msg_dt_utc3 < start_bound:
                    break
                if msg_dt_utc3 > end_bound:
                    continue
                scanned_msgs += 1
                msgs_list.append((msg_dt_utc3, msg))

            msgs_list.sort(key=lambda x: x[0])

            pending_sig_day = None
            for m_dt, msg in msgs_list:
                d_key = m_dt.strftime("%d/%m/%Y")
                if d_key not in day_stats:
                    day_stats[d_key] = {"direct": 0, "mtg1": 0, "loss": 0}

                if self._matches_sample_rule(msg, self.analyzer_signal_sample, "SIGNAL"):
                    pending_sig_day = d_key
                    continue

                target_d = pending_sig_day or d_key

                if self._matches_sample_rule(msg, self.analyzer_win_mtg1_sample, "MTG1"):
                    day_stats.setdefault(target_d, {"direct": 0, "mtg1": 0, "loss": 0})["mtg1"] += 1
                    pending_sig_day = None
                elif self._matches_sample_rule(msg, self.analyzer_win_direct_sample, "DIRECT"):
                    day_stats.setdefault(target_d, {"direct": 0, "mtg1": 0, "loss": 0})["direct"] += 1
                    pending_sig_day = None
                elif self._matches_sample_rule(msg, self.analyzer_loss_sample, "LOSS"):
                    day_stats.setdefault(target_d, {"direct": 0, "mtg1": 0, "loss": 0})["loss"] += 1
                    pending_sig_day = None

        except Exception as e:
            return f"⚠️ تعذر قراءة سجل القناة (<code>{html.escape(raw_cid)}</code>): <code>{html.escape(str(e))}</code>"
        finally:
            if client:
                try:
                    await client.disconnect()
                except Exception:
                    pass

        day_stats = {k: v for k, v in day_stats.items() if (v["direct"] + v["mtg1"] + v["loss"]) > 0}
        if not day_stats:
            return (
                f"🔬 <b>نتيجة المحلل للقناة <code>{html.escape(raw_cid)}</code></b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"📅 <b>الفترة:</b> <code>{start_dt.strftime('%d/%m/%Y')}</code> ⬅️ <code>{end_dt.strftime('%d/%m/%Y')}</code>\n"
                f"ℹ️ لم يتم العثور على صفقات مطابقة للعينات المحددة ضمن هذه الفترة (تم فحص {scanned_msgs} رسالة)."
            )

        sorted_days = sorted(day_stats.keys(), key=lambda d_s: datetime.strptime(d_s, "%d/%m/%Y"))
        tot_direct = sum(day_stats[d]["direct"] for d in sorted_days)
        tot_mtg1 = sum(day_stats[d]["mtg1"] for d in sorted_days)
        tot_wins = tot_direct + tot_mtg1
        tot_loss = sum(day_stats[d]["loss"] for d in sorted_days)
        tot_all = tot_wins + tot_loss
        win_pct = (tot_wins / tot_all * 100.0) if tot_all > 0 else 0.0

        day_lines = []
        for d_s in sorted_days:
            dd = day_stats[d_s]["direct"]
            dm = day_stats[d_s]["mtg1"]
            dw = dd + dm
            dl = day_stats[d_s]["loss"]
            day_lines.append(
                f"• <code>{d_s}</code>: 🟢 ربح <b>{dw}</b> (مباشر: <b>{dd}</b> | تدبيلة 1: <b>{dm}</b>) | 🔴 خسارة <b>{dl}</b>"
            )

        return (
            f"🔬 <b>تقرير المحلل للقناة <code>{html.escape(raw_cid)}</code></b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📅 <b>الفترة:</b> <code>{start_dt.strftime('%d/%m/%Y')}</code> ⬅️ <code>{end_dt.strftime('%d/%m/%Y')}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🗓️ <b>التفصيل اليومي:</b>\n" + "\n".join(day_lines) + "\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📈 <b>الإجمالي الكلي للفترة:</b>\n"
            f"• 🟢 إجمالي الرابحة: <b>{tot_wins}</b> (مباشرة: <b>{tot_direct}</b> | تدبيلة 1: <b>{tot_mtg1}</b>)\n"
            f"• 🔴 إجمالي الخاسرة: <b>{tot_loss}</b>\n"
            f"• 📊 مجموع الصفقات: <b>{tot_all}</b> (نسبة النجاح: <b>{win_pct:.1f}%</b>)"
        )

    async def analyze_jocker1m_channel_period(self, start_str: str, end_str: str) -> str:
        start_dt = self._parse_dmy_date(start_str)
        end_dt = self._parse_dmy_date(end_str)
        if not start_dt or not end_dt:
            return "⚠️ صيغة التاريخ غير صحيحة. استخدم الصيغة: <code>1/11/2026</code> إلى <code>8/12/2026</code>"

        if start_dt > end_dt:
            start_dt, end_dt = end_dt, start_dt

        start_bound = start_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        end_bound = end_dt.replace(hour=23, minute=59, second=59, microsecond=0)

        if not TELETHON_AVAILABLE or not (TG_API_ID and TG_API_HASH and TG_SESSION_STRING):
            return (
                "⚠️ <b>تحليل سجل قناة Jocker1M يتطلب ربط حساب Telethon</b> "
                "(<code>TG_API_ID</code> / <code>TG_API_HASH</code> / <code>TG_SESSION_STRING</code>)."
            )

        client = None
        day_stats = {}  # "DD/MM/YYYY" -> {"win": int, "loss": int}
        scanned_msgs = 0

        try:
            client = TelegramClient(StringSession(TG_SESSION_STRING), int(TG_API_ID), TG_API_HASH)
            await client.connect()
            if not await client.is_user_authorized():
                return "❌ جلسة Telethon غير مصرح بها لقراءة القناة."

            raw_cid = self.jocker1m_chat_id.strip()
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
                oc = classify_jocker1m_outcome(txt)
                if oc:
                    d_key = msg_dt_utc3.strftime("%d/%m/%Y")
                    if d_key not in day_stats:
                        day_stats[d_key] = {"win": 0, "loss": 0}
                    if oc == "WIN":
                        day_stats[d_key]["win"] += 1
                    elif oc == "LOSS":
                        day_stats[d_key]["loss"] += 1
        except Exception as e:
            return f"⚠️ تعذر قراءة سجل قناة Jocker1M (<code>{self.jocker1m_chat_id}</code>): <code>{html.escape(str(e))}</code>"
        finally:
            if client:
                try:
                    await client.disconnect()
                except Exception:
                    pass

        if not day_stats:
            return (
                f"📊 <b>تحليل قناة Jocker1M (1 دقيقة)</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"📢 <b>القناة:</b> <b>{html.escape(self.svc_channel_names.get('JOCKER1M_1M', 'joker Trading BOT VIP'))}</b> (<code>{self.jocker1m_chat_id}</code>)\n"
                f"📅 <b>الفترة:</b> <code>{start_dt.strftime('%d/%m/%Y')}</code> ⬅️ <code>{end_dt.strftime('%d/%m/%Y')}</code>\n"
                f"ℹ️ لم يتم العثور على نتائج صفقات ضمن هذه الفترة (تم فحص {scanned_msgs} رسالة)."
            )

        sorted_days = sorted(
            day_stats.keys(),
            key=lambda d_s: datetime.strptime(d_s, "%d/%m/%Y")
        )
        tot_w = sum(day_stats[d]["win"] for d in sorted_days)
        tot_l = sum(day_stats[d]["loss"] for d in sorted_days)
        tot_all = tot_w + tot_l
        win_pct = (tot_w / tot_all * 100.0) if tot_all > 0 else 0.0

        day_lines = []
        for d_s in sorted_days:
            dw = day_stats[d_s]["win"]
            dl = day_stats[d_s]["loss"]
            day_lines.append(f"• <code>{d_s}</code>: 🟢 رابحة <b>{dw}</b> | 🔴 خاسرة <b>{dl}</b>")

        return (
            f"🃏 <b>إحصائيات Jocker1M الدقيقة (1 دقيقة)</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📢 <b>القناة:</b> <b>{html.escape(self.svc_channel_names.get('JOCKER1M_1M', 'joker Trading BOT VIP'))}</b> (<code>{self.jocker1m_chat_id}</code>)\n"
            f"📅 <b>الفترة:</b> <code>{start_dt.strftime('%d/%m/%Y')}</code> ⬅️ <code>{end_dt.strftime('%d/%m/%Y')}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🗓️ <b>في كل يوم:</b>\n" + "\n".join(day_lines) + "\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📈 <b>إجمالي الفترة:</b>\n"
            f"• 🟢 إجمالي الرابحة: <b>{tot_w}</b>\n"
            f"• 🔴 إجمالي الخاسرة: <b>{tot_l}</b>\n"
            f"• 📊 مجموع الصفقات: <b>{tot_all}</b> (نسبة النجاح: <b>{win_pct:.1f}%</b>)"
        )

    async def analyze_jocker15m_channel_period(self, start_str: str, end_str: str, *, source="JOCKER15M") -> str:
        source_id = getattr(self,self.JOKER_SOURCES[source])
        label = html.escape(self.CHANNEL_LABELS[source])
        minutes = 15 if source == 'JOCKER15M' else 5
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
                f"⚠️ <b>تحليل سجل قناة {label} يتطلب ربط حساب Telethon</b> "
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

            raw_cid = source_id.strip()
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
            return f"⚠️ تعذر قراءة سجل قناة {label} (<code>{source_id}</code>): <code>{html.escape(str(e))}</code>"
        finally:
            if client:
                try:
                    await client.disconnect()
                except Exception:
                    pass

        if not day_stats:
            return (
                f"📊 <b>تحليل قناة {label} ({minutes} دقيقة)</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"📢 <b>القناة:</b> <code>{source_id}</code>\n"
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
            f"🃏 <b>إحصائيات {label} الدقيقة ({minutes} دقيقة)</b>\n"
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
                content_type="application/json" if filename.endswith(".json") else "text/html; charset=utf-8"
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
        active_orig_base = self.sig_base_amount if self.bot_engine_mode == "SIGNALS" else self.base_amount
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

    def format_accounts_menu_text(self) -> str:
        c_idx = max(0, min(self.config_account_idx, len(self.accounts) - 1))
        sel_acc = self.accounts[c_idx]
        cfg = sel_acc.get("cfg", {})
        uid = str(sel_acc["uid"])
        is_primary = (c_idx == self.active_account_idx)
        acc_enabled = True if is_primary else bool(cfg.get("enabled", False))
        acc_demo = self.is_demo_mode if is_primary else bool(cfg.get("is_demo", True))
        bal_val = self.account_balance if is_primary else self.sub_ws_balances.get(uid)
        bal_txt = f"${format_money(bal_val)}" if bal_val is not None else "—"
        live_st = "مضبوطة ✅" if sel_acc.get("has_dedicated_live") else "غير مضبوطة ⚠️"

        return (
            f"👥 <b>إدارة الحسابات</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🔹 <b>الحساب المحدد:</b> <b>{html.escape(sel_acc['name'])}</b> (<code>{uid}</code>)\n"
            f"📡 <b>حالة التشغيل:</b> {'🟢 مفعّل' if acc_enabled else '🔴 متوقف'}\n"
            f"🎛 <b>وضع الحساب:</b> {'🧪 تجريبي (Demo)' if acc_demo else '💵 حقيقي (Live) 🔥'} | 💰 <b>الرصيد:</b> <code>{bal_txt}</code>\n"
            f"🔑 <b>جلسة الحقيقي:</b> {live_st}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"💡 <i>اختر الحساب ثم اضغط <b>«⚙️ إعداد الحساب»</b> للعودة للرئيسية وضبط خدماته وإعداداته.</i>"
        )

    def build_accounts_keyboard(self) -> dict:
        c_idx = max(0, min(self.config_account_idx, len(self.accounts) - 1))
        sel_acc = self.accounts[c_idx]
        cfg = sel_acc.get("cfg", {})
        is_primary = (c_idx == self.active_account_idx)
        acc_enabled = True if is_primary else bool(cfg.get("enabled", False))
        acc_demo = self.is_demo_mode if is_primary else bool(cfg.get("is_demo", True))

        rows = []
        for idx, acc in enumerate(self.accounts):
            a_cfg = acc.get("cfg", {})
            st_ic = "🟢" if (idx == self.active_account_idx or a_cfg.get("enabled")) else "🔴"
            sel_mark = "▶ " if idx == c_idx else ""
            m_tag = "Demo" if (self.is_demo_mode if idx == self.active_account_idx else a_cfg.get("is_demo", True)) else "Live"
            rows.append([{
                "text": f"{sel_mark}{st_ic} {acc['name']} ({acc['uid']}) [{m_tag}]",
                "callback_data": f"cfg_acc_pick_{idx}"
            }])

        rows.append([
            {
                "text": "👑 الحساب الرئيسي (نشط)" if is_primary else ("▶️ تشغيل هذا الحساب" if not acc_enabled else "⏹ إيقاف هذا الحساب"),
                "callback_data": f"cfg_acc_toggle_run_{c_idx}"
            },
            {
                "text": "⚙️ إعداد الحساب",
                "callback_data": f"cfg_acc_setup_home_{c_idx}"
            }
        ])
        rows.append([
            {
                "text": f"🎛 وضع الحساب: {'🧪 تجريبي' if acc_demo else '💵 حقيقي 🔥'}",
                "callback_data": f"cfg_acc_toggle_mode_{c_idx}"
            },
            {
                "text": "⭐ تعيين كحساب رئيسي",
                "callback_data": f"select_acc_{c_idx}"
            }
        ])
        rows.append([
            {"text": "🔑 تحديث الديمو", "callback_data": "set_demo_auth"},
            {"text": "🔥 تحديث الحقيقي", "callback_data": "set_live_auth"}
        ])
        rows.append([{"text": "🌐 تسجيل الدخول على موقع الوسيط", "url": "https://m.pocketoption.com/en/login/"}])
        rows.append([
            {"text": "➕ إضافة حساب جديد · ربط الجلسة", "callback_data": "add_account_start"},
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

    def _get_target_cfg_account(self) -> dict:
        idx = self.config_account_idx if self.ui_screen in ("ACC_SETTINGS", "SERVICE") else self.active_account_idx
        acc = self.accounts[idx] if isinstance(idx, int) and 0 <= idx < len(self.accounts) else self.get_active_account()
        acc.setdefault("cfg", self._default_acc_settings())
        return acc

    def _sync_global_from_selected_account(self):
        acc = self.get_active_account()
        cfg = acc.setdefault("cfg", self._default_acc_settings())
        ba = cfg.get("base_amounts", {})
        ms = cfg.get("mtg_steps", {})
        mm = cfg.get("mtg_mult", {})
        sv = cfg.get("services", {})
        self.base_amount = float(ba.get("CHESS", self.base_amount))
        self.global_steps = int(ms.get("CHESS", self.global_steps))
        self.future_base_amount = float(ba.get("FUTURE", self.future_base_amount))
        self.future_mtg_steps = int(ms.get("FUTURE", self.future_mtg_steps))
        self.future_mtg_multiplier = float(mm.get("FUTURE", self.future_mtg_multiplier))
        self.jocker5ai_base_amount = float(ba.get('JOCKER5M_AI', 1))
        self.jocker5ai_mtg_steps = int(ms.get('JOCKER5M_AI', 1))
        self.jocker5ai_mtg_multiplier = float(mm.get('JOCKER5M_AI', 2))
        self.jocker5m_base_amount = float(ba.get('JOCKER5M', 1))
        self.jocker5m_mtg_steps = int(ms.get('JOCKER5M', 1))
        self.jocker5m_mtg_multiplier = float(mm.get('JOCKER5M', 2))
        self.jocker_base_amount = float(ba.get("JOCKER15M", self.jocker_base_amount))
        self.jocker_mtg_steps = int(ms.get("JOCKER15M", self.jocker_mtg_steps))
        self.jocker_mtg_multiplier = float(mm.get("JOCKER15M", self.jocker_mtg_multiplier))
        self.jocker1m_base_amount = float(ba.get("JOCKER1M_1M", self.jocker1m_base_amount))
        self.jocker1m_mtg_steps = int(ms.get("JOCKER1M_1M", self.jocker1m_mtg_steps))
        self.jocker1m_mtg_multiplier = float(mm.get("JOCKER1M_1M", self.jocker1m_mtg_multiplier))
        self.sig_base_amount = float(ba.get("SIGNALS", self.sig_base_amount))
        self.sig_mtg_steps = int(ms.get("SIGNALS", self.sig_mtg_steps))
        self.sig_mtg_multiplier = float(mm.get("SIGNALS", self.sig_mtg_multiplier))
        self.exploit_base_amount = float(ba.get("EXPLOITS", self.exploit_base_amount))
        self.exploit_mtg_steps = int(ms.get("EXPLOITS", self.exploit_mtg_steps))
        self.exploit_mtg_multiplier = float(mm.get("EXPLOITS", self.exploit_mtg_multiplier))
        for k in ("CHESS", "SIGNALS", "FUTURE", "JOCKER5M", "JOCKER5M_AI", "JOCKER15M", "JOCKER1M_1M", "EXPLOITS"):
            self.svc_enabled[k] = bool(sv.get(k, False))
        self.limits_enabled = bool(cfg.get("limits_enabled", False))
        self.profit_limit = float(cfg.get("profit_limit", 50.0))
        self.loss_limit = float(cfg.get("loss_limit", 50.0))

    def _update_selected_account_svc(self, svc_key: str, *, enabled: bool | None = None, amount: float | None = None, steps: int | None = None, mult: float | None = None):
        acc = self._get_target_cfg_account()
        cfg = acc["cfg"]
        if enabled is not None:
            cfg.setdefault("services", {})[svc_key] = bool(enabled)
            self.svc_enabled[svc_key] = bool(enabled)
        if amount is not None:
            cfg.setdefault("base_amounts", {})[svc_key] = float(amount)
        if steps is not None:
            cfg.setdefault("mtg_steps", {})[svc_key] = int(steps)
        if mult is not None:
            cfg.setdefault("mtg_mult", {})[svc_key] = float(mult)
        self._save_accounts_storage()
        self._save_bot_state()

    def _get_acc_svc_config_snapshot(self, acc: dict, svc_key: str) -> tuple[float, int, float, bool]:
        if svc_key in self.FIVE_SERVICES and acc is self.get_active_account():
            prefix = self.FIVE_SERVICES[svc_key]
            return (*(getattr(self, prefix+k) for k in ('base_amount','mtg_steps','mtg_multiplier')), bool(self.svc_enabled.get(svc_key)))
        cfg = acc.get("cfg", {})
        ba = cfg.get("base_amounts", {})
        ms = cfg.get("mtg_steps", {})
        mm = cfg.get("mtg_mult", {})
        sv = cfg.get("services", {})
        amt = float(ba.get(svc_key, self.base_amount if svc_key == "CHESS" else (self.future_base_amount if svc_key == "FUTURE" else (self.jocker_base_amount if svc_key == "JOCKER15M" else self.exploit_base_amount))))
        steps = int(ms.get(svc_key, self.global_steps if svc_key == "CHESS" else (self.future_mtg_steps if svc_key == "FUTURE" else (self.jocker_mtg_steps if svc_key == "JOCKER15M" else self.exploit_mtg_steps))))
        mult = float(mm.get(svc_key, 2.0 if svc_key == "CHESS" else (self.future_mtg_multiplier if svc_key == "FUTURE" else (self.jocker_mtg_multiplier if svc_key == "JOCKER15M" else self.exploit_mtg_multiplier))))
        on = bool(self.svc_enabled.get(svc_key, False) if acc is self.get_active_account() else sv.get(svc_key, False))
        return amt, steps, mult, on

    def format_dashboard_text(self) -> str:
        svc_titles = {
            "CHESS": "♟ الشطرنج",
            "FUTURE": "🗓️ المستقبلية",
            "JOCKER5M": "🃏 Jocker5M", "JOCKER5M_AI": "🤖 Jocker5M AI", "JOCKER15M": "🃏 Jocker15M",
            "EXPLOITS": "🕳️ الثغرات",
        }
        acc = self._get_target_cfg_account()
        c_idx = max(0, min(getattr(self, "config_account_idx", self.active_account_idx), len(self.accounts) - 1))
        is_primary = (c_idx == self.active_account_idx)
        cfg = acc.get("cfg", {})
        uid = str(acc["uid"])
        safe_acc_name = html.escape(acc["name"])

        acc_is_demo = self.is_demo_mode if is_primary else bool(cfg.get("is_demo", True))
        acc_mode_str = "🧪 تجريبي (Demo)" if acc_is_demo else "💵 حقيقي (Live) 🔥"
        bal_val = self.account_balance if is_primary else self.sub_ws_balances.get(uid)
        bal_str = f"${format_money(bal_val)}" if bal_val is not None else "جاري الجلب..."
        status_icon = "🟢 يعمل الآن" if self.is_running else "🔴 متوقف"
        conn_icon = (
            ("متصل مستقر ✅" if self.authenticated else "جاري الاتصال ⏳")
            if is_primary
            else ("متصل مستقر ✅" if self.sub_ws_auth.get(uid) else ("مفعّل للتداول المتعدد 🟢" if cfg.get("enabled") else "متوقف بالحساب 🔴"))
        )

        chess_amt, chess_stp, chess_mlt, chess_on = self._get_acc_svc_config_snapshot(acc, "CHESS")
        fut_amt, fut_stp, fut_mlt, fut_on = self._get_acc_svc_config_snapshot(acc, "FUTURE")
        joc_amt, joc_stp, joc_mlt, joc_on = self._get_acc_svc_config_snapshot(acc, "JOCKER15M")
        j1m_amt, j1m_stp, j1m_mlt, j1m_on = self._get_acc_svc_config_snapshot(acc, "JOCKER1M_1M")
        five_lines = ''
        for service in self.FIVE_SERVICES:
            amount, steps, mult, on = self._get_acc_svc_config_snapshot(acc, service)
            five_lines += f"🃏 <b>{self.CHANNEL_LABELS[service]}</b> ({'🟢' if on else '🔴'}): <code>${amount:g}</code> | تدبيل: <code>{steps}</code> | مضاعف: <code>×{mult:g}</code>\n"
        exp_amt, exp_stp, exp_mlt, exp_on = self._get_acc_svc_config_snapshot(acc, "EXPLOITS")

        cur_view = self.selected_service_view if self.selected_service_view in svc_titles else "CHESS"
        all_recs = self.daily_records + self.future_daily_records + self.jocker_daily_records + self.exploit_daily_records
        all_w = sum(1 for r in all_recs if r["result"] == "WIN")
        all_t = len(all_recs)
        all_rate = (all_w / all_t * 100.0) if all_t > 0 else 0.0

        return (
            f"🛡️ <b>لوحة التحكم الرئيسية — عبود تريدينج</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⚙️ <b>حالة البوت:</b> {status_icon} | 🌐 <b>السيرفر:</b> {conn_icon}\n"
            f"👤 <b>الحساب الجاري إعداده:</b> <b>{safe_acc_name}</b> (<code>{uid}</code>)\n"
            f"🎛 <b>الوضع:</b> {acc_mode_str} | 💰 <b>الرصيد:</b> <code>{bal_str}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"♟ <b>الشطرنج</b> ({'🟢' if chess_on else '🔴'}): <code>${chess_amt:g}</code> | تدبيل: <code>{chess_stp}</code> | مضاعف: <code>×{chess_mlt:g}</code>\n"
            f"🗓️ <b>المستقبلية</b> ({'🟢' if fut_on else '🔴'}): <code>${fut_amt:g}</code> | تدبيل: <code>{fut_stp}</code> | مضاعف: <code>×{fut_mlt:g}</code>\n"
            f"🃏 <b>Jocker1M</b> ({ '🟢' if j1m_on else '🔴' }): <code>${j1m_amt:g}</code> | تدبيل: <code>{j1m_stp}</code> | مضاعف: <code>×{j1m_mlt:g}</code>\n"
            f"🃏 <b>Jocker15M</b> ({'🟢' if joc_on else '🔴'}): <code>${joc_amt:g}</code> | تدبيل: <code>{joc_stp}</code> | مضاعف: <code>×{joc_mlt:g}</code>\n"
            f"{five_lines}"
            f"🎛 <b>الثغرات · دخول يدوي</b> | مبلغ ثابت: <code>${exp_amt:g}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🎯 <b>الخدمة المفتوحة للضبط الآن:</b> <b>{svc_titles[cur_view]}</b>\n"
            f"📊 <b>الإحصائيات العامة اليوم:</b> <code>{all_w}/{all_t}</code> ({all_rate:.1f}%)"
        )

    MANUAL_MINUTES = (1, 2, 3, 4, 5, 10, 15)
    JOKER1M_LATE_WINDOW = 8.0

    PROFILE_NUMBERS = {
        'base_amount': (1, 1e8), 'sig_base_amount': (1, 1e8), 'future_base_amount': (1, 1e8),
        'jocker_base_amount': (1, 1e8), 'jocker1m_base_amount': (1, 1e8),
        'global_steps': (0, 20), 'pair_steps': (0, 20), 'max_locked_pairs': (1, 10), 'max_concurrent_trades': (1, 10),
        'profit_limit': (0, 1e8), 'loss_limit': (0, 1e8), 'future_entry_delay': (-3, 30),
        'jocker5m_base_amount': (1, 1e8), 'jocker5m_mtg_steps': (0,10), 'jocker5m_mtg_multiplier': (.5,10), 'jocker5m_entry_delay': (0,5), 'jocker_entry_delay': (-3, 30), 'jocker1m_entry_delay': (-3, 30),
        'sig_mtg_steps': (0, 20), 'future_mtg_steps': (0, 20), 'jocker_mtg_steps': (0, 20), 'jocker1m_mtg_steps': (0, 20),
        'sig_mtg_multiplier': (.1, 20), 'future_mtg_multiplier': (.1, 20), 'jocker_mtg_multiplier': (.1, 20), 'jocker1m_mtg_multiplier': (.1, 20),
    }
    PROFILE_NUMBERS.update({k.replace('jocker5m_', 'jocker5ai_'): v for k,v in tuple(PROFILE_NUMBERS.items()) if k.startswith('jocker5m_')})
    PROFILE_FLAGS = ('limits_enabled', 'strict_chess_enabled', 'sixth_candle_enabled', 'martingale_enabled', 'fast_mode')
    PROFILE_SERVICES = ('CHESS', 'SIGNALS', 'FUTURE', 'JOCKER5M', 'JOCKER5M_AI', 'JOCKER15M', 'JOCKER1M_1M', 'EXPLOITS')

    def _validate_preferences(self, doc):
        if not isinstance(doc, dict) or doc.get('version') != 1:
            raise ValueError('profile version')
        settings, manual = doc['settings'], doc['manual']
        def num(value, lo, hi, integer=False):
            if type(value) not in (int, float) or not math.isfinite(value) or not lo <= value <= hi or (integer and int(value) != value):
                raise ValueError('bad preference')
            return int(value) if integer else float(value)
        def flag(value):
            if type(value) is not bool:
                raise ValueError('bad flag')
            return value
        checked = {k: num(settings.get(k, getattr(self,k)) if k.startswith(('jocker5m_', 'jocker5ai_')) else settings[k], *bounds, integer=('_steps' in k or k in ('max_locked_pairs', 'max_concurrent_trades')))
                   for k, bounds in self.PROFILE_NUMBERS.items()}
        if checked['max_concurrent_trades'] > checked['max_locked_pairs']:
            raise ValueError('concurrency')
        checked.update({k: flag(settings[k]) for k in self.PROFILE_FLAGS})
        for field in ('svc_enabled','svc_payout_filter_enabled','svc_min_payout'):
            checked[field] = {key: num(settings[field].get(key, 80) if key in self.FIVE_SERVICES else settings[field][key], 0, 100, integer=True) if field == 'svc_min_payout' else flag(settings[field].get(key, False) if key in self.FIVE_SERVICES else settings[field][key]) for key in self.PROFILE_SERVICES}
        clean_manual = {'amount': num(manual['amount'], 1, 1e8), 'payout': num(manual['payout'], 0, 100, True),
                        'slots': num(manual['slots'], 1, 100, True), 'delay': num(manual['delay'], 0, 30),
                        'filter': flag(manual['filter']), 'cooldown_enabled': flag(manual['cooldown_enabled'])}
        return {'version': 1, 'settings': checked, 'manual': clean_manual}

    def _capture_preferences(self):
        opts = {k: getattr(self, k) for k in (*self.PROFILE_NUMBERS, *self.PROFILE_FLAGS)}
        for field in ('svc_enabled','svc_payout_filter_enabled','svc_min_payout'):
            src = getattr(self, field)
            opts[field] = {k: src.get(k, self.min_payout if field == 'svc_min_payout' else False) for k in self.PROFILE_SERVICES}
        manual = dict(zip(('amount','payout','slots','delay','filter'), self._manual_config()))
        manual['cooldown_enabled'] = self._manual_cooldown_enabled()
        return self._validate_preferences({'version': 1, 'settings': opts, 'manual': manual})

    def _write_preferences(self):
        data = self._capture_preferences()
        folder = os.path.dirname(os.path.abspath(PREFERENCES_FILE))
        temp = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=folder, delete=False) as f:
                temp = f.name
                json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp, PREFERENCES_FILE)
        finally:
            if temp and os.path.exists(temp):
                os.unlink(temp)

    def _restore_preferences(self, doc):
        if self.is_running or self.active_trades or self.manual_pending:
            raise RuntimeError('busy')
        doc = self._validate_preferences(doc)
        opts, manual = doc['settings'], doc['manual']
        for k, value in opts.items():
            if isinstance(value, dict):
                getattr(self, k).update(value)
            else:
                setattr(self, k, value)
        cfg = self.get_active_account()['cfg']
        for service, prefix in (('CHESS',''),('SIGNALS','sig_'),('FUTURE','future_'),('JOCKER5M','jocker5m_'),('JOCKER5M_AI','jocker5ai_'),('JOCKER15M','jocker_'),('JOCKER1M_1M','jocker1m_')):
            cfg['base_amounts'][service] = opts[prefix + 'base_amount']
            cfg['mtg_steps'][service] = opts[prefix + 'mtg_steps'] if prefix else opts['global_steps']
            if prefix:
                cfg['mtg_mult'][service] = opts[prefix + 'mtg_multiplier']
        cfg['base_amounts']['EXPLOITS'] = self.exploit_base_amount = manual['amount']
        cfg['manual_settings'] = {k: v for k, v in manual.items() if k != 'amount'}
        cfg['services'].update(opts['svc_enabled'])
        for k in ('limits_enabled','profit_limit','loss_limit'):
            cfg[k] = opts[k]
        self.manual_panel = self.manual_amount_context = None
        self.awaiting_input = None
        self.full_reset_to_scanning('إيقاف قبل تطبيق الإعدادات المستعادة')
        self._save_accounts_storage()
        self._save_bot_state()

    async def _read_profile_document(self, doc):
        limit = 64 * 1024
        if not self.http_session or not doc.get('file_id') or not str(doc.get('file_name', '')).lower().endswith('.json'):
            raise ValueError('expected JSON document')
        if int(doc.get('file_size') or 0) > limit:
            raise ValueError('large file')
        response = await self.tg_api('getFile', {'file_id':doc['file_id']}, req_timeout=8, retries=1)
        if not response or not response.get('ok'):
            raise OSError('Telegram getFile')
        path = response.get('result', {}).get('file_path', '')
        if not re.fullmatch(r'(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+', path) or any(x in ('.','..') for x in path.split('/')):
            raise ValueError('invalid Telegram path')
        url = f'https://api.telegram.org/file/bot{TELEGRAM_BOT_TOKEN}/{path}'
        async with self.http_session.get(url, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=8)) as resp:
            if resp.status != 200:
                raise OSError('Telegram download')
            body = bytearray()
            async for chunk in resp.content.iter_chunked(8192):
                body.extend(chunk)
                if len(body) > limit:
                    raise ValueError('large file')
        return json.loads(body.decode('utf-8-sig'))

    async def _accept_profile_document(self, doc):
        target = self._profile_upload_target
        if self.awaiting_input != 'PROFILE_UPLOAD' or not target or target[0] != self._manual_risk_key() or time.monotonic() > target[1]:
            self.awaiting_input = self._profile_upload_target = None
            await self.send_admin('انتهى طلب الاستعادة أو تغيّر الحساب. اضغط استعادة مرة أخرى.')
            return
        try:
            if self.is_running or self.active_trades or self.manual_pending:
                raise RuntimeError('busy')
            profile = await self._read_profile_document(doc)
            if target[0] != self._manual_risk_key() or time.monotonic() > target[1]:
                raise ValueError('stale account')
            self._restore_preferences(profile)
        except RuntimeError:
            await self.send_admin('أوقف التداول وانتظر انتهاء الصفقات والأوامر المؤجلة أولًا.')
            return
        except (OSError, aiohttp.ClientError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
            await self.send_admin('لم تُطبّق الإعدادات. أرسل ملف JSON صالحًا صادرًا من البوت، حجمه لا يتجاوز 64 كيلوبايت.')
            return
        self._profile_upload_target = None
        await self.send_admin('✅ طُبّقت الإعدادات على الحساب النشط دون تغيير الجلسة أو القنوات. التداول ما زال متوقفًا.', self.build_main_keyboard())

    async def _preferences_click(self, action, msg_id):
        note = ''
        if action == 'prefs_save':
            try:
                data = json.dumps(self._capture_preferences(), ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8')
                sent = await self.send_admin_document('trader_preferences.json', data, '💾 إعدادات قابلة للنقل بين الحسابات — بلا جلسات أو أرصدة.')
                note = 'أُرسل ملف الإعدادات في الخاص.' if sent else 'تعذّر إرسال الملف إلى تيليجرام.'
            except (ValueError, TypeError, KeyError, OverflowError):
                note = 'تعذّر إنشاء الملف؛ راجع قيم الإعدادات.'
        elif action in ('prefs_restore', 'prefs_restore_confirm'):
            self.awaiting_input = 'PROFILE_UPLOAD'
            self._profile_upload_target = (self._manual_risk_key(), time.monotonic() + 600)
            name = html.escape(str(self.get_active_account().get('name','')))
            note = f'أرسل ملف JSON كمستند خلال 10 دقائق. سيُطبّق على <b>{name}</b> بعد التحقق، بشرط توقف التداول وعدم وجود صفقات أو أوامر مؤجلة.'
        keyboard = [[{'text':'💾 حفظ وإرسال الملف','callback_data':'prefs_save'}],
                    [{'text':'↩ استعادة من ملف','callback_data':'prefs_restore'}],
                    [{'text':'الرئيسية','callback_data':'cmd_status'}]]
        await self.tg_api('editMessageText', {'chat_id':ADMIN_CHAT_ID,'message_id':msg_id,'parse_mode':'HTML',
             'text':'💾 <b>حفظ واستعادة الضبط</b>\n' + note, 'reply_markup':{'inline_keyboard':keyboard}})

    def _risk_note(self, key, text, interval=180):
        key = (*self._manual_risk_key(), key)
        now = time.monotonic()
        if now - self._risk_note_times.get(key, -math.inf) >= interval:
            self._risk_note_times[key] = now
            asyncio.create_task(self.send_admin(text))

    def _manual_risk_key(self):
        return (self.get_active_account().get('uid'), self.is_demo_mode)

    def _manual_cooldown_enabled(self):
        return bool(self.get_active_account().get('cfg', {}).get('manual_settings', {}).get('cooldown_enabled', False))

    def _manual_market_pairs(self):
        return sorted((a for a in self.open_assets if self._is_manual_fx(a)),
                      key=lambda a: (-self.payouts.get(a, -1), a))

    @staticmethod
    def _is_manual_fx(asset):
        return bool(re.fullmatch(r'[A-Z]{6}', asset) and asset[:3] in _FX_CODES
                    and asset[3:] in _FX_CODES and asset[:3] != asset[3:])

    def _manual_context(self):
        return (self.get_active_account().get('uid'), self.is_demo_mode, self.auth_frame, self.ws)

    def _manual_amount(self):
        return float(self.get_active_account().get('cfg', {}).get('base_amounts', {}).get('EXPLOITS', self.exploit_base_amount))

    def _manual_config(self):
        cfg = self.get_active_account().get('cfg', {}).get('manual_settings', {})
        def bounded(key, default, low, high):
            try:
                value = float(cfg.get(key, default))
                return value if math.isfinite(value) and low <= value <= high else default
            except (TypeError, ValueError):
                return default
        return (self._manual_amount(), int(bounded('payout', self.svc_min_payout.get('EXPLOITS', 85), 0, 100)),
                int(bounded('slots', 1, 1, 100)),
                bounded('delay', 0.0, 0, 30), bool(cfg.get('filter', self.svc_payout_filter_enabled.get('EXPLOITS', True))))

    def _manual_error(self, asset, context, *, reserve=False):
        if context != self._manual_context():
            return 'تغيّر الحساب أو الاتصال. افتح اللوحة مجددًا.'
        if not self.is_running or not self.ws or not self.authenticated or self._connection_auth_frame != self.auth_frame:
            return 'ابدأ التداول من الرئيسية وتأكد من اتصال الحساب.'
        remaining_pause = self._manual_cooldowns.get(self._manual_risk_key(), 0) - time.monotonic()
        if remaining_pause > 0:
            return f'استراحة حماية اليدوي: {math.ceil(remaining_pause)} ثانية متبقية.'
        if not self._is_manual_fx(asset) or asset not in self.open_assets:
            return 'الزوج غير متاح الآن في السوق العادي.'
        _, payout, slots, _, filtered = self._manual_config()
        if filtered and self.payouts.get(asset, -1) < payout:
            return 'عائد الزوج أقل من الحد المضبوط أو غير معروف.'
        if self.limits_enabled and self.account_balance is None:
            return 'انتظر ظهور الرصيد لتطبيق حدود التداول.'
        queued = len(self.manual_pending) if reserve else 0
        active = [t for t in self.active_trades if t.get('source') == 'EXPLOITS']
        if len(active) + queued >= slots:
            return 'وصلت إلى الحد الخاص بالصفقات اليدوية.'
        return None

    def _manual_view(self, msg_id, *, asset=None, minutes=None, note='', token=None, screen='trade', order_token=None):
        token = token or secrets.token_hex(5)
        order_token = order_token or secrets.token_hex(4)
        pairs = self._manual_market_pairs()
        asset = asset if asset in pairs else None
        config = self._manual_config()
        amount, payout, slots, delay, filtered = config
        self.manual_panel = {'token': token, 'msg_id': msg_id, 'asset': asset, 'minutes': minutes,
                             'amount': amount, 'context': self._manual_context(), 'order_token': order_token, 'config': config, 'screen': screen}
        def btn(label, action):
            return {'text': label, 'callback_data': f'manual:{token}:{action}'}
        if screen == 'settings':
            text = (f"🎛 <b>الثغرات · الإعدادات</b>\n\n"
                    f"مبلغ ثابت: <b>${amount:g}</b> · تأخير: <b>{delay:g} ث</b>\n"
                    f"فلتر العائد: <b>{'مفعّل' if filtered else 'متوقف'}</b> · الحد: <b>{payout}%</b>\n"
                    f"حد اليدوي: <b>{slots}</b>\n"
                    f"الأوامر بانتظار الإرسال: <b>{len(self.manual_pending)}</b>\n\n"
                    "الإعدادات تُحفظ للحساب النشط. الحد مستقل عن خدمات البوت الأخرى. لا تدبيل.")
            if note:
                text += '\n\n' + html.escape(note)
            rows = [[btn('▶ لوحة الدخول', 'trade')],
                    [btn(f'💵 ${amount:g}', 'amount'), btn(f'⏱ {delay:g} ث', 'delay')],
                    [btn(f'📈 العائد {payout}%', 'payout'), btn(f'🎚 التزامن {slots}', 'slots')],
                    [btn('تعطيل فلتر العائد' if filtered else 'تفعيل فلتر العائد', 'filter')],
                    [btn('⏸ استراحة الخسارة: ' + ('مفعّلة' if self._manual_cooldown_enabled() else 'متوقفة'), 'cooldown')]]
            if self.manual_pending:
                rows.append([btn(f'✕ إلغاء المؤجلة ({len(self.manual_pending)})', 'cancel')])
            rows.append([{'text': '↩ الرئيسية', 'callback_data': 'cmd_status'}])
            return text, {'inline_keyboard': rows}
        def pair_label(pair):
            rate = f'{self.payouts[pair]:g}%' if pair in self.payouts else '—'
            return ('✓ ' if pair == asset else '') + f'{pair} · {rate}'
        rows = [[btn(pair_label(pair), f'a{pair}') for pair in pairs[i:i+3]] for i in range(0, len(pairs), 3)]
        for group in (self.MANUAL_MINUTES[:4], self.MANUAL_MINUTES[4:]):
            rows.append([btn(('✓ ' if m == minutes else '') + f'{m} د', f't{m}') for m in group])
        if asset and minutes:
            rows.append([btn('🟢 تنفيذ شراء · CALL', f'call-{order_token}'), btn('🔴 تنفيذ بيع · PUT', f'put-{order_token}')])
        rows += [[btn('⚙ الإعدادات', 'settings'), btn('↻ تحديث السوق', 'refresh')],
                 [{'text': '↩ الرئيسية', 'callback_data': 'cmd_status'}]]
        acc = html.escape(str(self.get_active_account().get('name', '')))
        mode = '🧪 Demo' if self.is_demo_mode else '💵 Live'
        ready = 'متصل والتداول مفعّل' if self.authenticated and self.is_running else 'غير جاهز للتنفيذ؛ راجع اللوحة الرئيسية'
        text = (f'🎛 <b>الثغرات | دخول يدوي</b>\n\n<b>{acc}</b> · {mode}\n{ready}\n'
                f'الزوج: <code>{asset or "—"}</code> · المدة: <b>{minutes or "—"}</b> دقيقة · المبلغ: <b>${amount:g}</b>\n\n'
                'اختر زوجًا من السوق العادي ومدة، ثم اضغط شراء أو بيع. لا تدبيل ولا تنفيذ تلقائي.')
        text += f'\nالتأخير: {delay:g} ث · الحد اليدوي: {slots}'
        if filtered:
            text += f' · العائد: ≥ {payout}%'
        if not pairs:
            text += '\n\nلا توجد أزواج عملات مفتوحة في بيانات المنصة الآن.'
        active = [t for t in self.active_trades if t.get('source') == 'EXPLOITS']
        if active or self.manual_pending:
            text += f'\n\n<b>اليدوي | نشطة {sum(bool(t.get("order_confirmed")) for t in active)} · بانتظار التأكيد {sum(not t.get("order_confirmed") for t in active)} · مؤجلة {len(self.manual_pending)}</b>'
            for t in active[-12:]:
                clock = self._manual_clock(t['entry_wall'])
                state = 'نشطة' if t.get('order_confirmed') else 'بانتظار التأكيد'
                text += f"\n<code>{html.escape(t['asset'])}</code> · {t['direction'].upper()} · {t['duration_sec']//60} د · {clock} · {state}"
            if len(active) > 12:
                text += f'\n+ {len(active)-12} أخرى'
        if note:
            text += '\n\n' + html.escape(note)
        return text, {'inline_keyboard': rows}

    async def _show_manual(self, msg_id, **kwargs):
        text, keys = self._manual_view(msg_id, **kwargs)
        await self.tg_api('editMessageText', {'chat_id': ADMIN_CHAT_ID, 'message_id': msg_id, 'text': text,
                                              'parse_mode': 'HTML', 'reply_markup': keys}, req_timeout=5, retries=1)

    async def _manual_callback(self, data, msg_id, cq_id):
        async def answer(text=None):
            payload = {'callback_query_id': cq_id}
            if text:
                payload.update(text=text, show_alert=True)
            await self.tg_api('answerCallbackQuery', payload, req_timeout=5, retries=1)
        if data in ('manual_open', 'select_svc_view_EXPLOITS'):
            self.awaiting_input = None
            asyncio.create_task(answer())
            await self._show_manual(msg_id, screen='settings')
            return
        parts = data.split(':')
        panel = self.manual_panel
        if len(parts) != 3 or not panel or panel['token'] != parts[1] or panel['msg_id'] != msg_id or panel['context'] != self._manual_context():
            await answer('هذه اللوحة قديمة. افتح لوحة الدخول اليدوي مجددًا.')
            return
        action = parts[2]
        asset, minutes = panel['asset'], panel['minutes']
        if action in ('trade', 'settings', 'filter', 'cancel', 'cooldown'):
            note = ''
            if action == 'cooldown':
                cfg = self.get_active_account()['cfg'].setdefault('manual_settings', {})
                cfg['cooldown_enabled'] = not self._manual_cooldown_enabled()
                self._save_accounts_storage()
                note = 'الاستراحة الاختيارية: دقيقتان بعد خسارة يدوية مؤكدة. لا تُلغي أي استراحة بدأت بالفعل.'
            elif action == 'filter':
                cfg = self.get_active_account()['cfg'].setdefault('manual_settings', {})
                cfg['filter'] = not self._manual_config()[4]
                self._save_accounts_storage()
                self.manual_pending.clear()
                note = 'تم تحديث فلتر العائد وإلغاء أي أمر مؤجل لم يُرسل.'
            elif action == 'cancel':
                count = len(self.manual_pending)
                self.manual_pending.clear()
                note = f'أُلغي {count} أمر لم يُرسل بعد؛ الأوامر المرسلة لا تُلغى.'
            self.awaiting_input = self.manual_amount_context = None
            asyncio.create_task(answer())
            await self._show_manual(msg_id, asset=asset, minutes=minutes, screen='trade' if action == 'trade' else 'settings', note=note)
            return
        prompts = {'amount': 'المبلغ الثابت بالدولار، من 1 وبحد أقصى منزلتان عشريتان (مثال: 2.50)',
                   'payout': 'أقل عائد، عدد صحيح من 0 إلى 100 (مثال: 85)',
                   'slots': 'الحد المستقل للصفقات اليدوية، عدد صحيح من 1 إلى 100',
                   'delay': 'زمن الانتظار من 0 إلى 30 ثانية (مثال: 0.25 أو 3؛ صفر للإرسال الفوري)'}
        if action in prompts:
            self.manual_amount_context = (msg_id, panel['context'], asset, minutes, action)
            self.manual_panel = None
            self.awaiting_input = 'MANUAL_FIXED_AMOUNT'
            asyncio.create_task(answer())
            await self.send_admin('✏️ أرسل ' + prompts[action] + '.', {'inline_keyboard': [[{'text': '↩ الإعدادات', 'callback_data': 'manual_open'}]]})
            return
        direction, _, order_token = action.partition('-')
        if direction in ('call', 'put'):
            if order_token != panel['order_token']:
                await answer('تغيّر الاختيار؛ استخدم زر التنفيذ الظاهر حاليًا.')
                return
            if not asset or minutes not in self.MANUAL_MINUTES or self._manual_config() != panel['config']:
                await answer('الإعدادات تغيّرت؛ حدّث اللوحة.')
                return
            err = self._manual_error(asset, panel['context'], reserve=True)
            if err:
                await answer(err)
                return
            self.manual_panel = None  # Single-use order button, consumed before any await.
            asyncio.create_task(answer())
            delay = panel['config'][3]
            if delay:
                self.manual_pending[order_token] = asset
                asyncio.create_task(self._manual_delayed(order_token, panel, direction))
                note = f'الطلب في انتظار الإرسال لمدة {delay:g} ث. يمكن إلغاؤه من الإعدادات قبل الإرسال.'
            else:
                sent = await self._manual_send(panel, direction)
                note = 'أُرسل الطلب؛ بانتظار تأكيد المنصة.' if sent else 'لم يثبت إرسال الأمر. راجع سجل المنصة قبل أي محاولة جديدة.'
            await self._show_manual(msg_id, note=note)
            return
        if action.startswith('a') and action[1:] in self._manual_market_pairs():
            asset = action[1:]
        elif action.startswith('t') and action[1:].isdigit() and int(action[1:]) in self.MANUAL_MINUTES:
            minutes = int(action[1:])
        elif action != 'refresh':
            await answer('هذا الخيار غير متاح الآن؛ حدّث اللوحة.')
            return
        self.awaiting_input = None
        asyncio.create_task(answer())
        await self._show_manual(msg_id, asset=asset, minutes=minutes, token=panel['token'])

    async def _manual_save_input(self, text):
        ctx = self.manual_amount_context
        if not ctx or ctx[1] != self._manual_context():
            self.awaiting_input = self.manual_amount_context = None
            await self.send_admin('تغيّر الحساب أو الاتصال. افتح إعدادات اليدوي من جديد.')
            return False
        field = ctx[4]
        try:
            val = float(text.strip().translate(str.maketrans('٫،', '.,')).replace(',', '.').strip('$%٪ '))
            if not math.isfinite(val):
                raise ValueError
            valid = {'amount': val >= 1 and round(val, 2) == val,
                     'payout': 0 <= val <= 100 and val.is_integer(),
                     'slots': 1 <= val <= 100 and val.is_integer(),
                     'delay': 0 <= val <= 30 and round(val, 3) == val}
            if not valid[field]:
                raise ValueError
        except (ValueError, OverflowError):
            await self.send_admin('القيمة خارج النطاق أو الصيغة غير صحيحة. أعد إرسالها حسب التعليمات.')
            return False
        cfg = self.get_active_account()['cfg']
        if field == 'amount':
            cfg.setdefault('base_amounts', {})['EXPLOITS'] = val
            self.exploit_base_amount = val
        else:
            cfg.setdefault('manual_settings', {})[field] = val
        self.manual_pending.clear()
        self._save_accounts_storage()
        self.awaiting_input = self.manual_amount_context = None
        await self._show_manual(ctx[0], asset=ctx[2], minutes=ctx[3], screen='settings', note='تم الحفظ. أُلغيت الأوامر المؤجلة غير المرسلة إن وُجدت.')
        return True

    async def _manual_send(self, panel, direction):
        return await self.open_trade(panel['asset'], direction, 0, 0, 0, None, cycle_base=panel['amount'],
                                     trade_source='EXPLOITS', duration_sec=panel['minutes'] * 60)

    async def _manual_delayed(self, token, panel, direction):
        try:
            await asyncio.sleep(panel['config'][3])
            if self.manual_pending.pop(token, None) is None:
                return
            reason = self._manual_error(panel['asset'], panel['context'])
            if reason or panel['config'] != self._manual_config():
                await self.send_admin('⛔ أُلغي الأمر المؤجل: ' + (reason or 'تغيّرت الإعدادات.'))
                return
            sent = await self._manual_send(panel, direction)
            await self.send_admin('📤 أُرسل الأمر المؤجل؛ بانتظار تأكيد المنصة.' if sent else
                                  '⚠️ لم يثبت إرسال الأمر المؤجل. راجع سجل المنصة قبل المحاولة.')
        except Exception as exc:
            log('MANUAL_DELAY_ERR', type(exc).__name__)
        finally:
            self.manual_pending.pop(token, None)

    async def tg_api(self, method: str, payload: dict, req_timeout: float = 15.0, retries: int = 3):
        if not self.http_session or getattr(self.http_session, 'closed', False):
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

    async def send_admin(self, text: str, reply_markup: dict = None):
        payload = {"chat_id": ADMIN_CHAT_ID, "text": text, "parse_mode": "HTML"}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        await self.tg_api("sendMessage", payload, req_timeout=15.0, retries=3)

    async def send_channel(self, text: str, reply_to_message_id: int = None, *, source: str = 'CHESS', destination=None) -> int | None:
        destination = destination or self.output_channels.get(source)
        if not destination:
            log('CHANNEL_CONFIG', f'{source}: لا توجد قناة نشر صالحة؛ لا تحويل إلى قناة أخرى')
            return None
        payload = {
            "chat_id": destination,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True
        }
        if reply_to_message_id is not None:
            payload["reply_to_message_id"] = reply_to_message_id
            payload["allow_sending_without_reply"] = True

        res = await self.tg_api("sendMessage", payload, req_timeout=5.0 if source in self.JOKER_SOURCES else 15.0, retries=1 if source in self.JOKER_SOURCES else 3)
        if res and res.get("ok"):
            result = res.get('result') or {}
            msg_id = result.get('message_id')
            log("CHANNEL", f"تم نشر الرسالة في القناة بنجاح ✅ (msg_id={msg_id}, reply_to={reply_to_message_id})")
            return msg_id
        else:
            error_code = res.get("error_code") if isinstance(res, dict) else None
            hint = "؛ تحقّق من معرّف القناة وصلاحية نشر البوت" if error_code in (400, 403) else ""
            log("CHANNEL_ERR", f"{source}: تعذّر النشر (Telegram: {error_code}){hint}")
            return None

    async def channel_sender_worker(self, source):
        queue = self.channel_queues[source]
        parents = OrderedDict()
        while True:
            kind, uid, text = await queue.get()
            try:
                if kind == 'NEW':
                    destination = self.output_channels.get(source)
                    message_id = await self.send_channel(text, source=source, destination=destination)
                    if source in self.JOKER_SOURCES:
                        self._joker_publish_status[source] = f'نُشرت · #{message_id}' if message_id else 'فشل النشر؛ راجع المعرّف والصلاحيات'
                    if message_id is not None:
                        parents[uid] = (destination, message_id)
                        if len(parents) > 4096:
                            parents.popitem(last=False)
                elif kind == 'REPLY':
                    # If the parent could not be published, keep the result in this same service.
                    destination, parent = parents.get(uid, (None, None))
                    await self.send_channel(text, reply_to_message_id=parent, source=source, destination=destination)
            except Exception as exc:
                log('CH_WORKER_ERR', f'{source}: {type(exc).__name__}')
            finally:
                queue.task_done()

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
            if today_str != self.sig_stats_date:
                if self.sig_daily_records or self.sig_total_turnover > 0:
                    sig_report = self.format_daily_stats_report(force_source="SIGNALS")
                    await self.send_admin(f"📊 <b>ملخص قناة الإشارات لليوم المنتهي:</b>\n\n{sig_report}")
                self.sig_stats_date = today_str
                self.sig_daily_records.clear()
                self.sig_total_turnover = 0.0
                self._save_bot_state()

    # ==========================================
    # معالجة رسائل القناة الخارجية الواردة (channel_post / forwarded)
    # ==========================================
    def _is_matching_signal_source(self, chat_obj: dict | None) -> bool:
        if not chat_obj:
            return False
        cid = str(chat_obj.get("id", ""))
        uname = str(chat_obj.get("username", "")).strip().lstrip("@").lower()
        target_id = self.sig_source_chat_id.strip()
        target_user = self.sig_source_username.strip().lstrip("@").lower()

        if target_id:
            clean_t = target_id.replace("-100", "")
            clean_c = cid.replace("-100", "")
            if cid == target_id or clean_c == clean_t:
                return True
        if target_user and uname and uname == target_user:
            return True
        return False

    async def process_incoming_external_signal(self, text: str, unique_key: str):
        if unique_key in self.sig_recent_ids:
            return

        now_utc3 = datetime.now(tz=TZ_UTC3)
        parsed = parse_external_signal_message(text, now_utc3)
        if not parsed:
            return

        if not self.svc_enabled.get("SIGNALS", False):
            log("SIG_IGNORED", "وصلت إشارة لكن خدمة SIGNALS معطّلة.")
            return

        if not self.is_running:
            await self.send_admin(
                f"📡 <b>وصلت إشارة جديدة من القناة لكن التداول متوقف حاليًا:</b>\n"
                f"🏛 <b>الزوج:</b> <code>{parsed['raw_pair']}</code> | <b>الاتجاه:</b> {parsed['direction'].upper()}\n"
                f"⏰ <b>الوقت:</b> <code>{parsed['entry_time_utc3_str']}</code> [UTC+3]\n"
                f"<i>اضغط «▶️ بدء التداول» لتنفيذ الإشارات القادمة تلقائيًا.</i>"
            )
            return

        rem_sec = parsed["entry_epoch_utc"] - time.time()
        if rem_sec < -3.0:
            log("SIG_EXPIRED", f"تجاهل إشارة منتهية الوقت: {parsed['raw_pair']} ({parsed['entry_time_utc3_str']})")
            return

        if len(self.sig_recent_ids) >= 200:
            self.sig_recent_ids.clear()
        self.sig_recent_ids.add(unique_key)
        asset_sym = self.resolve_signal_asset(parsed["base_code"], parsed["is_otc"])
        asyncio.create_task(self.ensure_subscribed(asset_sym))

        # إزالة أي إشارة مكررة لنفس الزوج ونفس الوقت
        self.sig_pending_queue = [
            s for s in self.sig_pending_queue
            if not (s["asset"] == asset_sym and abs(s["entry_epoch_utc"] - parsed["entry_epoch_utc"]) < 5)
        ]

        # إرسال بطاقة الصفقة إلى قناة الإشارات الخارجية المخصصة.
        sig_sym_clean = self.format_signal_symbol(asset_sym)
        if parsed["direction"] == "put":
            dir_block = "┃ 🔴 <b>PUT DOWN 📉</b>\n┃ 📌 إذا أغلقت خضراء 🟢 ⬅️ بيع"
        else:
            dir_block = "┃ 🟢 <b>CALL UP 📈</b>\n┃ 📌 إذا أغلقت حمراء 🔴 ⬅️ شراء"

        channel_signal_card = (
            f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
            f"┃ 🏛 <code>{sig_sym_clean}</code>\n"
            f"┃ ⏰ Entry  <code>{parsed['entry_time_utc3_str']}</code> [UTC+3]\n"
            f"┃ ⏱ Expiry  M1\n"
            f"{dir_block}\n"
            f"╰━━━━━━━━━━━━━━━╯"
        )
        posted_sig_uid = self.enqueue_new_signal(channel_signal_card, source="SIGNALS")

        sig_item = {
            "asset": asset_sym,
            "base_code": parsed["base_code"],
            "raw_pair": parsed["raw_pair"],
            "direction": parsed["direction"],
            "entry_epoch_utc": parsed["entry_epoch_utc"],
            "entry_time_utc3_str": parsed["entry_time_utc3_str"],
            "tz_label": parsed["tz_label"],
            "signal_uid": posted_sig_uid
        }
        self.sig_pending_queue.append(sig_item)
        self.refresh_mode_state()

        dir_ar = "🟢 صعود CALL" if parsed["direction"] == "call" else "🔴 هبوط PUT"
        log(
            "SIG_QUEUED",
            f"📥 نشر وجدولة إشارة في القناة | {asset_sym} | {dir_ar} | الدخول: {parsed['entry_time_utc3_str']} [UTC+3] (متبقي {max(0.0, rem_sec):.2f}ث)"
        )

    # ==========================================
    # حلقة استقبال أوامر وأزرار تليجرام + رسائل قناة الإشارات
    # ==========================================
    def _process_bot_channel_post(self, c_post):
        post_chat = c_post.get('chat', {})
        text = (c_post.get('text') or c_post.get('caption') or '').strip()
        if not text or post_chat.get('type') != 'channel' or self._is_output_channel(post_chat.get('id')):
            return
        self._ingest_joker_post(text, post_chat.get('id'), post_chat.get('username'), c_post.get('message_id'), c_post.get('date'))
        self._ingest_future_post(text, post_chat.get('id'), post_chat.get('username'), c_post.get('date'))
        if self._is_matching_signal_source(post_chat):
            key = f"ch_{self._normalize_chat_id_key(post_chat.get('id'))}_{c_post.get('message_id')}"
            asyncio.create_task(self.process_incoming_external_signal(text, key))

    async def telegram_polling_loop(self):
        inbox = asyncio.Queue(maxsize=128)
        worker = asyncio.create_task(self._telegram_control_worker(inbox))
        offset = 0
        last_warning = None
        log('TG', 'مستمع القنوات مستقل عن معالجة لوحة التحكم')
        try:
            while True:
                res = await self.tg_api('getUpdates', {'offset': offset, 'timeout': 15,
                    'allowed_updates': ['message','callback_query','channel_post','edited_channel_post']}, req_timeout=22, retries=1)
                if not res or not res.get('ok'):
                    code = res.get('error_code') if isinstance(res, dict) else None
                    now = time.monotonic()
                    if last_warning is None or now - last_warning >= 60:
                        log('TG_POLL_DOWN', 'خطأ 409: تحقق من تشغيل نسخة واحدة فقط ومن عدم وجود Webhook' if code == 409 else f'تعذر جلب تحديثات تيليجرام؛ الرمز: {code}')
                        last_warning = now
                    await asyncio.sleep(2)
                    continue
                self._last_bot_poll = time.monotonic()
                for update in res.get('result', []):
                    offset = update['update_id'] + 1
                    c_post = update.get('channel_post') or update.get('edited_channel_post')
                    if c_post:
                        try:
                            self._process_bot_channel_post(c_post)
                        except Exception as exc:
                            log('TG_CHANNEL_ERR', type(exc).__name__)
                    else:
                        try:
                            inbox.put_nowait(update)
                        except asyncio.QueueFull:
                            log('TG_CONTROL_BUSY', 'تجاوز تحديث إداري لأن طابور الإدارة ممتلئ')
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

    async def _telegram_control_worker(self, inbox):
        while True:
            update = await inbox.get()
            try:
                if "callback_query" in update:
                    cq = update["callback_query"]
                    chat_id = str(cq["message"]["chat"]["id"])
                    msg_id = cq["message"]["message_id"]
                    data = cq.get("data", "")

                    if chat_id != str(ADMIN_CHAT_ID) or str(cq.get("from", {}).get("id")) != str(ADMIN_CHAT_ID):
                        asyncio.create_task(self.tg_api("answerCallbackQuery", {"callback_query_id": cq["id"]}, req_timeout=10.0, retries=1))
                        continue

                    if data.startswith('manual:') or data in ('manual_open', 'select_svc_view_EXPLOITS'):
                        await self._manual_callback(data, msg_id, cq['id'])
                        continue
                    self.manual_panel = None
                    if data.startswith('jokerpaste:') and data[11:] in self.JOKER_SOURCES:
                        self.awaiting_input = 'JOKER_PASTE:' + data[11:]
                        await self.send_admin('الصق بطاقة الإشارة كاملة قبل موعد الدخول. أرسل /cancel للإلغاء.')
                        continue
                    if data.startswith('five:'):
                        _, svc, action = data.split(':',2)
                        if svc in self.FIVE_SERVICES:
                            await self._five_action(svc, action)
                        continue
                    if data.startswith('chanflip:') and data[9:] in self.JOKER_SOURCES:
                        service = data[9:]
                        enabled = not self.svc_enabled.get(service, False)
                        self.awaiting_input = None
                        self.svc_enabled[service] = enabled
                        self.get_active_account()['cfg']['services'][service] = enabled
                        self._save_accounts_storage()
                        self._save_bot_state()
                        if not enabled:
                            (self._joker_queue(service)).clear()
                        panel, keys = self._channels_panel()
                        asyncio.create_task(self.tg_api('answerCallbackQuery', {'callback_query_id':cq['id']}, retries=1))
                        await self.tg_api('editMessageText', {'chat_id':ADMIN_CHAT_ID,'message_id':msg_id,'text':panel,'parse_mode':'HTML','reply_markup':keys})
                        continue
                    if data == 'channels_menu' or data.startswith('chan:'):
                        self.awaiting_input = self._channel_input = None
                        asyncio.create_task(self.tg_api('answerCallbackQuery', {'callback_query_id': cq['id']}, req_timeout=4, retries=1))
                        if data == 'channels_menu':
                            panel, keys = self._channels_panel()
                            await self.tg_api('editMessageText', {'chat_id':ADMIN_CHAT_ID, 'message_id':msg_id, 'text':panel, 'parse_mode':'HTML', 'reply_markup':keys})
                        else:
                            mode, _, service = data[5:].partition(':')
                            if (mode == 'out' and service in OUTPUT_CHANNEL_VARS) or (mode == 'in' and service in self.JOKER_SOURCES):
                                self._channel_input = (mode, service)
                                self.awaiting_input = 'CHANNEL_ROUTE'
                                suffix = ' سيرسل البوت رسالة اختبار قبل الحفظ.' if mode == 'out' else ''
                                await self.send_admin('أرسل القناة لـ ' + self.CHANNEL_LABELS[service] + ' (معرّف، @اسم أو منشور موجّه).' + suffix,
                                    {'inline_keyboard': [[{'text':'إلغاء','callback_data':'channels_menu'}]]})
                        continue
                    if data in ('prefs_menu','prefs_save','prefs_restore','prefs_restore_confirm'):
                        self.awaiting_input = None
                        asyncio.create_task(self.tg_api('answerCallbackQuery', {'callback_query_id': cq['id']}, retries=1))
                        await self._preferences_click(data, msg_id)
                        continue
                    if data in ('compact_services', 'compact_control', 'compact_reports', 'compact_service'):
                        self.awaiting_input = None
                        asyncio.create_task(self.tg_api('answerCallbackQuery', {'callback_query_id': cq['id']}, req_timeout=5, retries=1))
                        label, menu = {
                            'compact_services': ('🧩 الخدمات', 'services'), 'compact_control': ('⚙ الحساب والمخاطر', 'control'),
                            'compact_reports': ('📊 التقارير والمحلل', 'reports'), 'compact_service': ('🔧 إعدادات الخدمة', 'service')
                        }[data]
                        await self.tg_api('editMessageText', {'chat_id': ADMIN_CHAT_ID, 'message_id': msg_id,
                            'text': '<b>' + label + '</b>\n\n' + self.format_dashboard_text(), 'parse_mode': 'HTML',
                            'reply_markup': self.build_main_keyboard(menu)})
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

                    # التبديل الجانبي بين استراتيجية الشطرنج وقناة الإشارات
                    if data == "ui_back_general":
                        self.ui_screen = "GENERAL"
                        self.awaiting_input = None
                    elif data.startswith("ui_open_acc_settings_"):
                        idx = int(data.replace("ui_open_acc_settings_", ""))
                        if 0 <= idx < len(self.accounts):
                            if idx != self.active_account_idx:
                                await self.send_admin("اختر الحساب كحساب نشط (تجريبي) أولًا قبل تعديل إعدادات خدماته.")
                                continue
                            self.config_account_idx = idx
                            self.ui_screen = "ACC_SETTINGS"
                            self.awaiting_input = None
                    elif data.startswith("ui_open_service_"):
                        sv = data.replace("ui_open_service_", "")
                        if sv in self.svc_enabled:
                            self.config_account_idx = self.active_account_idx
                            self.selected_service_view = sv
                            self.ui_screen = "SERVICE"
                            self.awaiting_input = None
                            self._save_bot_state()
                    elif data.startswith("switch_engine_"):
                        target_engine = data.replace("switch_engine_", "")
                        if target_engine in ("CHESS", "SIGNALS", "FUTURE") and target_engine != self.bot_engine_mode:
                            self.bot_engine_mode = target_engine
                            self.awaiting_input = None
                            self.full_reset_to_scanning(f"التبديل إلى {target_engine}")
                            if self.limits_enabled and self.is_running:
                                self.capture_start_balance_on_run()
                            self._save_bot_state()
                            log("ENGINE_MODE", f"تم التبديل إلى وضع: {self.bot_engine_mode}")
                    elif data == "set_sig_amount":
                        self.awaiting_input = "SIG_BASE_AMOUNT"
                        await self.send_admin("💵 أرسل الآن <b>المبلغ الأساسي لقناة الإشارات</b> (مثال: <code>10</code>):")
                        continue
                    elif data == "set_sig_mtg_steps":
                        self.awaiting_input = "SIG_MTG_STEPS"
                        await self.send_admin(
                            "🔁 أرسل الآن <b>عدد التدبيلات</b> في قناة الإشارات (مثلاً <code>2</code> تعني صفقة أساسية + 2 تدبيل؛ أو <code>0</code> لإلغاء التدبيل):"
                        )
                        continue
                    elif data == "set_sig_mtg_mult":
                        self.awaiting_input = "SIG_MTG_MULT"
                        await self.send_admin(
                            "✖️ أرسل الآن <b>حجم (مضاعف) التدبيل</b>:\n"
                            "• <code>1</code> = دخول بنفس المبلغ الأساسي الثابت (×1)\n"
                            "• <code>2</code> = مضاعفة مزدوجة (×2)\n"
                            "• <code>3</code> = مضاعفة ثلاثية (×3)"
                        )
                        continue
                    elif data == "set_sig_source":
                        self.awaiting_input = "SIG_SOURCE_CHAT"
                        await self.send_admin(
                            f"📢 <b>ضبط قناة الإشارات المصدر:</b>\n"
                            f"• القناة المضبوطة حاليًا: <code>@{self.sig_source_username}</code> (<code>{self.sig_source_chat_id}</code>)\n\n"
                            f"💡 <b>طريقة التشغيل:</b>\n"
                            f"1️⃣ أضف هذا البوت مشرفًا (Admin) في القناة ليلتقط الإشارات تلقائيًا في نفس اللحظة، <b>أو</b> قم بتوجيه (Forward) أي رسالة من القناة إلى هنا.\n"
                            f"2️⃣ لتغيير القناة، أرسل آيدي القناة الجديد (مثال: <code>-1002156663383</code>) أو وجّه رسالة منها:"
                        )
                        continue

                    elif data == "menu_pulse_settings":
                        await self.send_admin("⚠️ محرك PULSE غير مكتمل في السكريبت الأصلي؛ لم يُفعّل إرسال أوامر له.")
                        continue
                    elif data == "legacy_menu_pulse_settings":
                        await self.tg_api("editMessageText", {
                            "chat_id": ADMIN_CHAT_ID,
                            "message_id": msg_id,
                            "text": self.format_pulse_settings_text(),
                            "parse_mode": "HTML",
                            "reply_markup": self.build_pulse_settings_keyboard()
                        })
                        continue
                    elif data == "pulse_cycle_strength":
                        levels = ["MEDIUM", "HIGH", "ULTRA"]
                        nxt_lvl = levels[(levels.index(self.pulse_strength_level) + 1) % len(levels)] if self.pulse_strength_level in levels else "HIGH"
                        self.apply_pulse_strength_preset(nxt_lvl)
                        await self.tg_api("editMessageText", {
                            "chat_id": ADMIN_CHAT_ID,
                            "message_id": msg_id,
                            "text": self.format_pulse_settings_text(),
                            "parse_mode": "HTML",
                            "reply_markup": self.build_pulse_settings_keyboard()
                        })
                        continue
                    elif data == "set_pulse_rsi14":
                        self.awaiting_input = "PULSE_RSI14"
                        await self.send_admin("📉 أرسل مستويات RSI14 للشراء والبيع (مثال: <code>32.5 67.5</code>):")
                        continue
                    elif data == "set_pulse_rsi7":
                        self.awaiting_input = "PULSE_RSI7"
                        await self.send_admin("⚡ أرسل مستويات RSI7 للشراء والبيع (مثال: <code>27.5 72.5</code>):")
                        continue
                    elif data == "set_pulse_bb":
                        self.awaiting_input = "PULSE_BB"
                        await self.send_admin("📈 أرسل نسبة البولينجر من 50 إلى 98 (مثال: <code>80</code>):")
                        continue
                    elif data == "set_pulse_stoch":
                        self.awaiting_input = "PULSE_STOCH"
                        await self.send_admin("🎛 أرسل مستويات ستوكاستيك للشراء والبيع (مثال: <code>23 77</code>):")
                        continue
                    elif data == "set_pulse_body":
                        self.awaiting_input = "PULSE_BODY"
                        await self.send_admin("🕯️ أرسل نسبة جسم الشمعة الدنيا من 15 إلى 60 (مثال: <code>33</code>):")
                        continue
                    elif data == "set_pulse_delay":
                        self.awaiting_input = "PULSE_DELAY"
                        await self.send_admin("⏱ أرسل تأخير الدخول الإضافي بالثواني (مثال: <code>0.35</code> أو <code>0.45</code>):")
                        continue
                    elif data == "toggle_jocker_win_limit":
                        self.jocker_win_limit_enabled = not self.jocker_win_limit_enabled
                        if self.jocker_win_limit_enabled and self.jocker_win_remaining <= 0:
                            self.jocker_win_remaining = max(1, int(self.jocker_win_target_total))
                        self._save_bot_state()
                    elif data == "set_jocker_win_target":
                        self.awaiting_input = "JOCKER_WIN_TARGET"
                        await self.send_admin(
                            "🔢 أرسل الآن <b>هدف الصفقات الرابحة</b> ثم <b>عدد الصفقات المضافة عند الخسارة</b> لـ <b>Jocker15M</b>:\n"
                            "• مثال: <code>4 3</code> (الهدف 4 صفقات رابحة، وعند الخسارة يزيد +3)\n"
                            "• أو <code>4 4</code> (الهدف 4 صفقات رابحة، وعند الخسارة يزيد +4):"
                        )
                        continue
                    elif data == "toggle_jocker1m_win_limit":
                        self.jocker1m_win_limit_enabled = not self.jocker1m_win_limit_enabled
                        if self.jocker1m_win_limit_enabled and self.jocker1m_win_remaining <= 0:
                            self.jocker1m_win_remaining = max(1, int(self.jocker1m_win_target_total))
                        self._save_bot_state()
                    elif data == "set_jocker1m_win_target":
                        self.awaiting_input = "JOCKER1M_WIN_TARGET"
                        await self.send_admin(
                            "🔢 أرسل الآن <b>هدف الصفقات الرابحة</b> ثم <b>عدد الصفقات المضافة عند الخسارة</b> لـ <b>Jocker1M</b>:\n"
                            "• مثال: <code>4 3</code> (الهدف 4 صفقات رابحة، وعند الخسارة يزيد +3)\n"
                            "• أو <code>4 4</code> (الهدف 4 صفقات رابحة، وعند الخسارة يزيد +4):"
                        )
                        continue
                    elif data == "toggle_future_win_limit":
                        self.future_win_limit_enabled = not self.future_win_limit_enabled
                        if self.future_win_limit_enabled and self.future_win_remaining <= 0:
                            self.future_win_remaining = max(1, int(self.future_win_target_total))
                        self._save_bot_state()
                    elif data == "set_future_win_target":
                        self.awaiting_input = "FUTURE_WIN_TARGET"
                        await self.send_admin(
                            "🔢 أرسل الآن <b>هدف الصفقات الرابحة</b> ثم <b>الزيادة عند الخسارة</b> في المستقبلية:\n"
                            "• مثال: <code>4 3</code> (الهدف 4 رابحة، وعند الخسارة يزيد +3)\n"
                            "• أو <code>4 4</code> (الهدف 4 رابحة، وعند الخسارة يزيد +4):"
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
                            if self.output_channels.get("FUTURE"):
                                await self.send_channel(ch_txt, source="FUTURE")
                        await self.send_admin("✅ تم إرسال الإشارات المجدولة المرتبة بالوقت إلى الخاص، وحُاول نشرها في قناة المستقبلية إن كانت مضبوطة.", self.build_main_keyboard())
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
                    elif data.startswith("select_svc_view_"):
                        sv = data.replace("select_svc_view_", "")
                        if sv in self.svc_enabled:
                            self.selected_service_view = sv
                            self.awaiting_input = None
                            self._save_bot_state()
                    elif data.startswith("toggle_svc_run_"):
                        sv = data.replace("toggle_svc_run_", "")
                        if sv in self.svc_enabled:
                            acc = self._get_target_cfg_account()
                            cur_on = bool(self.svc_enabled[sv])
                            new_on = not cur_on
                            self._update_selected_account_svc(sv, enabled=new_on)
                            if new_on:
                                if sv == "FUTURE":
                                    self._future_history_refresh.set()
                                self.selected_service_view = sv
                                if not self.is_running:
                                    await self.send_admin("تم تفعيل الخدمة. اضغط بدء التداول عندما يكون الحساب الصحيح متصلًا.")
                            else:
                                queues = {"CHESS": self.locked_candidates, "SIGNALS": self.sig_pending_queue,
                                          "FUTURE": self.future_pending_queue, "JOCKER15M": self.jocker_pending_queue, "JOCKER5M_AI": self.jocker5ai_pending_queue, "JOCKER5M": self.jocker5m_pending_queue,
                                          "JOCKER1M_1M": self.jocker1m_pending_queue, "EXPLOITS": self.exploit_pending_queue}
                                if sv in queues:
                                    queues[sv].clear()
                    elif data.startswith("toggle_svc_payout_"):
                        sv = data.replace("toggle_svc_payout_", "")
                        if sv in self.svc_payout_filter_enabled:
                            self.svc_payout_filter_enabled[sv] = not self.svc_payout_filter_enabled[sv]
                            self._save_bot_state()
                    elif data.startswith("set_svc_payout_"):
                        sv = data.replace("set_svc_payout_", "")
                        if sv in self.svc_min_payout:
                            self.awaiting_input = f"SVC_MIN_PAYOUT_{sv}"
                            await self.send_admin(f"📈 أرسل الحد الأدنى لنسبة العائد % لخدمة <b>{sv}</b> (مثال: <code>85</code>):")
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
                    elif data == "set_exploit_amount":
                        self.awaiting_input = "EXPLOIT_BASE_AMOUNT"
                        await self.send_admin("💵 أرسل المبلغ الأساسي لخدمة <b>الثغرات</b> (مثال: <code>10</code>):")
                        continue
                    elif data == "set_exploit_steps":
                        self.awaiting_input = "EXPLOIT_MTG_STEPS"
                        await self.send_admin("🔁 أرسل عدد التدبيلات لخدمة <b>الثغرات</b> (مثال: <code>1</code>):")
                        continue
                    elif data == "set_exploit_mult":
                        self.awaiting_input = "EXPLOIT_MTG_MULT"
                        await self.send_admin("✖️ أرسل حجم (مضاعف) التدبيل لخدمة <b>الثغرات</b> (مثال: <code>1</code> أو <code>2</code>):")
                        continue
                    elif data == "set_exploit_delay":
                        self.awaiting_input = "EXPLOIT_DELAY"
                        await self.send_admin("⏱ أرسل تأخير الدخول بالثواني لخدمة <b>الثغرات</b> (مثال: <code>0.25</code>):")
                        continue
                    elif data == "set_exploit_chat":
                        self.awaiting_input = "EXPLOIT_CHAT_ID"
                        await self.send_admin(f"📢 القناة الحالية للثغرات: <code>{self.exploit_chat_id}</code> — أرسل الآيدي الجديد:")
                        continue
                    elif data == "exploit_view_queue":
                        if not self.exploit_pending_queue:
                            await self.send_admin("📋 لا توجد صفقات ثغرات مجدولة حاليًا.")
                        else:
                            lns = [
                                f"{i}. <code>{x['entry_time_utc3_str']}</code> | <b>{x['raw_pair']}</b> | {'🟢 CALL' if x['direction'] == 'call' else '🔴 PUT'}"
                                for i, x in enumerate(self.exploit_pending_queue, start=1)
                            ]
                            await self.send_admin("📋 <b>صفقات الثغرات المجدولة:</b>\n" + "\n".join(lns))
                        continue
                    elif data == "set_jocker1m_amount":
                        self.awaiting_input = "JOCKER1M_BASE_AMOUNT"
                        await self.send_admin("💵 أرسل المبلغ الأساسي لخدمة <b>Jocker1M</b> (مثال: <code>10</code>):")
                        continue
                    elif data == "set_jocker1m_steps":
                        self.awaiting_input = "JOCKER1M_MTG_STEPS"
                        await self.send_admin("🔁 أرسل عدد التدبيلات لخدمة <b>Jocker1M</b> (مثال: <code>1</code>):")
                        continue
                    elif data == "set_jocker1m_mult":
                        self.awaiting_input = "JOCKER1M_MTG_MULT"
                        await self.send_admin("✖️ أرسل حجم (مضاعف) التدبيل لخدمة <b>Jocker1M</b> (مثال: <code>1</code> أو <code>2</code>):")
                        continue
                    elif data == "set_jocker1m_delay":
                        self.awaiting_input = "JOCKER1M_DELAY"
                        await self.send_admin("⏱ أرسل تأخير الدخول بالثواني لخدمة <b>Jocker1M</b> (مثال: <code>0.25</code>):")
                        continue
                    elif data == "set_jocker1m_chat":
                        self.awaiting_input = "JOCKER1M_CHAT_ID"
                        await self.send_admin(f"📢 القناة الحالية لـ Jocker1M: <code>{self.jocker1m_chat_id}</code> — أرسل الآيدي الجديد:")
                        continue
                    elif data == "jocker1m_view_queue":
                        sq1 = sorted(self.jocker1m_pending_queue, key=lambda x: x["entry_epoch_utc"])
                        if not sq1:
                            await self.send_admin("📋 لا توجد صفقات Jocker1M مجدولة حاليًا.")
                        else:
                            lns1 = [f"{i}. <code>{x['entry_time_utc3_str']}</code> | <b>{x['raw_pair']}</b> (1M) | {'🟢 CALL' if x['direction']=='call' else '🔴 PUT'}" for i, x in enumerate(sq1, start=1)]
                            await self.send_admin("📋 <b>صفقات Jocker1M المجدولة:</b>\n" + "\n".join(lns1))
                        continue
                    elif data == "menu_analyzer":
                        self.awaiting_input = "ANALYZER_CHAT_ID"
                        await self.send_admin(
                            "🔬 <b>خدمة المحلل — الخطوة 1 من 5:</b>\n"
                            "أرسل الآن <b>آيدي القناة</b> التي تريد تحليلها (سواء بـ <code>-100</code> أو بدونه):"
                        )
                        continue
                    elif data == "jocker1m_analyze_period":
                        self.awaiting_input = "JOCKER1M_ANALYZE_START"
                        await self.send_admin(f"🃏 <b>تحليل صفقات قناة Jocker1M (1 دقيقة)</b>\n📢 القناة: <code>{self.jocker1m_chat_id}</code>\n📅 أرسل الآن <b>تاريخ البداية</b> (مثال: <code>1/11/2026</code>):")
                        continue
                    elif data == "set_jocker_amount":
                        self.awaiting_input = "JOCKER_BASE_AMOUNT"
                        await self.send_admin("💵 أرسل المبلغ الأساسي لخدمة <b>Jocker15M</b> (مثال: <code>10</code>):")
                        continue
                    elif data == "set_jocker_steps":
                        self.awaiting_input = "JOCKER_MTG_STEPS"
                        await self.send_admin("🔁 أرسل عدد التدبيلات لخدمة <b>Jocker15M</b> (مثال: <code>1</code> لتدبيلة واحدة):")
                        continue
                    elif data == "set_jocker_mult":
                        self.awaiting_input = "JOCKER_MTG_MULT"
                        await self.send_admin("✖️ أرسل حجم (مضاعف) التدبيل لخدمة <b>Jocker15M</b> (مثال: <code>1</code> أو <code>2</code>):")
                        continue
                    elif data == "set_jocker_delay":
                        self.awaiting_input = "JOCKER_DELAY"
                        await self.send_admin("⏱ أرسل تأخير الدخول بالثواني لخدمة <b>Jocker15M</b> (مثال: <code>0.25</code>):")
                        continue
                    elif data == "set_jocker_chat":
                        self.awaiting_input = "JOCKER_CHAT_ID"
                        await self.send_admin(f"📢 القناة الحالية: <code>{self.jocker_chat_id}</code> — أرسل الآيدي الجديد أو وجّه رسالة منها:")
                        continue
                    elif data == "jocker_view_queue":
                        sq = sorted(self.jocker_pending_queue, key=lambda x: x["entry_epoch_utc"])
                        if not sq:
                            await self.send_admin("📋 لا توجد صفقات Jocker15M مجدولة حاليًا.")
                        else:
                            lns = []
                            for idx_j, x_j in enumerate(sq, start=1):
                                d_lbl = "🟢 CALL" if x_j["direction"] == "call" else "🔴 PUT"
                                lns.append(f"{idx_j}. <code>{x_j['entry_time_utc3_str']}</code> | <b>{x_j['raw_pair']}</b> (15M) | {d_lbl}")
                            await self.send_admin("📋 <b>صفقات Jocker15M المجدولة:</b>\n" + "\n".join(lns))
                        continue
                    elif data == "set_pulse_amount":
                        self.awaiting_input = "PULSE_BASE_AMOUNT"
                        await self.send_admin("💵 أرسل الآن <b>المبلغ الأساسي لوضع القنص السريع</b> (مثال: <code>10</code>):")
                        continue
                    elif data == "set_pulse_steps":
                        self.awaiting_input = "PULSE_MTG_STEPS"
                        await self.send_admin("🔁 أرسل الآن <b>عدد التدبيلات</b> في وضع القنص السريع (مثال: <code>1</code> لتدبيلة واحدة أو <code>0</code> لبدون تدبيل):")
                        continue
                    elif data == "set_pulse_mult":
                        self.awaiting_input = "PULSE_MTG_MULT"
                        await self.send_admin("✖️ أرسل الآن <b>حجم (مضاعف) التدبيل</b> في وضع القنص السريع (مثال: <code>1</code> أو <code>2</code> أو <code>3</code>):")
                        continue
                    elif data == "cmd_start":
                        if not self.authenticated or self._connection_auth_frame != self.auth_frame:
                            await self.send_admin("⚠️ لم تتم مصادقة حساب التداول بعد. تحقّق من الجلسة والحساب المختار.")
                            continue
                        self.is_running = True
                        self.ui_screen = "GENERAL"
                        self.awaiting_input = None
                        if self.limits_enabled:
                            self.capture_start_balance_on_run()
                        log("CTRL", f"تم تشغيل البوت [{self.bot_engine_mode}] من لوحة الإدارة ▶️")
                    elif data == "cmd_stop":
                        self.is_running = False
                        self.awaiting_input = None
                        self.limit_start_balance = None
                        self.full_reset_to_scanning("إيقاف من لوحة الإدارة")
                        log("CTRL", "تم إيقاف البوت من لوحة الإدارة ⏹")
                    elif data == "cmd_status":
                        self.ui_screen = "GENERAL"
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
                            self._prepare_account_switch(True)
                            self._save_accounts_storage()
                            self.full_reset_to_scanning("التحويل إلى الحساب التجريبي")
                            log("ACC_MODE", "تم التحويل إلى الحساب التجريبي (Demo) 🧪")
                            if self.ws:
                                await self.ws.close()
                    elif data == "confirm_live_mode":
                        if not self.get_active_account().get("has_dedicated_live"):
                            await self.send_admin("⚠️ لا توجد جلسة حقيقية مستقلة لهذا الحساب.")
                            continue
                        self._prepare_account_switch(False)
                        self._save_accounts_storage()
                        self.full_reset_to_scanning("التحويل إلى الحساب الحقيقي")
                        log("ACC_MODE", "🔥 تم التحويل إلى الحساب الحقيقي (Live)")
                        if self.ws:
                            await self.ws.close()
                    elif data == "menu_accounts":
                        await self.tg_api("editMessageText", {
                            "chat_id": ADMIN_CHAT_ID,
                            "message_id": msg_id,
                            "text": self.format_accounts_menu_text(),
                            "parse_mode": "HTML",
                            "reply_markup": self.build_accounts_keyboard()
                        })
                        continue
                    elif data.startswith("cfg_acc_setup_home_"):
                        idx = int(data.replace("cfg_acc_setup_home_", ""))
                        if 0 <= idx < len(self.accounts):
                            if idx != self.active_account_idx:
                                await self.send_admin("اختر الحساب كحساب نشط أولًا قبل تعديل إعدادات خدماته.")
                                continue
                            self.config_account_idx = idx
                            self.ui_screen = "GENERAL"
                            self.awaiting_input = None
                            self._sync_global_from_selected_account()
                    elif data.startswith("cfg_acc_pick_"):
                        idx = int(data.replace("cfg_acc_pick_", ""))
                        if 0 <= idx < len(self.accounts):
                            self.config_account_idx = idx
                        await self.tg_api("editMessageText", {
                            "chat_id": ADMIN_CHAT_ID,
                            "message_id": msg_id,
                            "text": self.format_accounts_menu_text(),
                            "parse_mode": "HTML",
                            "reply_markup": self.build_accounts_keyboard()
                        })
                        continue
                    elif data.startswith("cfg_acc_toggle_run_"):
                        idx = int(data.replace("cfg_acc_toggle_run_", ""))
                        if 0 <= idx < len(self.accounts):
                            self.config_account_idx = idx
                            cfg = self.accounts[idx].setdefault("cfg", self._default_acc_settings())
                            if idx != self.active_account_idx:
                                cfg["enabled"] = False
                                await self.send_admin("ℹ️ هذه النسخة تنفذ على الحساب النشط فقط. اختر الحساب من زر التبديل.")
                            self._save_accounts_storage()
                        await self.tg_api("editMessageText", {
                            "chat_id": ADMIN_CHAT_ID,
                            "message_id": msg_id,
                            "text": self.format_accounts_menu_text(),
                            "parse_mode": "HTML",
                            "reply_markup": self.build_accounts_keyboard()
                        })
                        continue
                    elif data.startswith("cfg_acc_toggle_mode_"):
                        idx = int(data.replace("cfg_acc_toggle_mode_", ""))
                        if 0 <= idx < len(self.accounts):
                            acc = self.accounts[idx]
                            cfg = acc.setdefault("cfg", self._default_acc_settings())
                            cur_d = self.is_demo_mode if idx == self.active_account_idx else bool(cfg.get("is_demo", True))
                            if cur_d and not acc.get("has_dedicated_live"):
                                await self.send_admin(f"⚠️ يرجى ضبط جلسة الحقيقي (Live) للحساب <b>{html.escape(acc['name'])}</b> أولاً.")
                            else:
                                new_d = not cur_d
                                cfg["is_demo"] = new_d
                                if idx == self.active_account_idx:
                                    self._prepare_account_switch(new_d)
                                    if self.ws:
                                        await self.ws.close()
                                self._save_accounts_storage()
                        await self.tg_api("editMessageText", {
                            "chat_id": ADMIN_CHAT_ID,
                            "message_id": msg_id,
                            "text": self.format_accounts_menu_text(),
                            "parse_mode": "HTML",
                            "reply_markup": self.build_accounts_keyboard()
                        })
                        continue
                    elif data.startswith("cfg_acc_toggle_limits_"):
                        idx = int(data.replace("cfg_acc_toggle_limits_", ""))
                        if 0 <= idx < len(self.accounts):
                            cfg = self.accounts[idx].setdefault("cfg", self._default_acc_settings())
                            cfg["limits_enabled"] = not bool(cfg.get("limits_enabled", False))
                            self._save_accounts_storage()
                        await self.tg_api("editMessageText", {
                            "chat_id": ADMIN_CHAT_ID,
                            "message_id": msg_id,
                            "text": self.format_accounts_menu_text(),
                            "parse_mode": "HTML",
                            "reply_markup": self.build_accounts_keyboard()
                        })
                        continue
                    elif data.startswith("cfg_acc_services_"):
                        idx = int(data.replace("cfg_acc_services_", ""))
                        if 0 <= idx < len(self.accounts):
                            acc = self.accounts[idx]
                            sv = acc.setdefault("cfg", self._default_acc_settings()).setdefault("services", {})
                            sv_kb = {
                                "inline_keyboard": [
                                    [
                                        {"text": f"♟ الشطرنج: {'🟢' if sv.get('CHESS', True) else '🔴'}", "callback_data": f"cfg_acc_sv_tog_{idx}_CHESS"},
                                        {"text": f"📡 الإشارات: {'🟢' if sv.get('SIGNALS', True) else '🔴'}", "callback_data": f"cfg_acc_sv_tog_{idx}_SIGNALS"}
                                    ],
                                    [
                                        {"text": f"🗓️ المستقبلية: {'🟢' if sv.get('FUTURE', True) else '🔴'}", "callback_data": f"cfg_acc_sv_tog_{idx}_FUTURE"},
                                        {"text": f"🃏 Jocker15M: {'🟢' if sv.get('JOCKER15M', True) else '🔴'}", "callback_data": f"cfg_acc_sv_tog_{idx}_JOCKER15M"}
                                    ],
                                    [
                                        {"text": f"🕳️ الثغرات: {'🟢' if sv.get('EXPLOITS', True) else '🔴'}", "callback_data": f"cfg_acc_sv_tog_{idx}_EXPLOITS"}
                                    ],
                                    [{"text": "🔙 رجوع لإدارة الحسابات", "callback_data": "menu_accounts"}]
                                ]
                            }
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": f"🧩 <b>الخدمات المفعّلة للحساب: {html.escape(acc['name'])}</b>",
                                "parse_mode": "HTML",
                                "reply_markup": sv_kb
                            })
                        continue
                    elif data.startswith("cfg_acc_sv_tog_"):
                        parts = data.replace("cfg_acc_sv_tog_", "").split("_", 1)
                        idx, sv_k = int(parts[0]), parts[1]
                        if 0 <= idx < len(self.accounts):
                            acc = self.accounts[idx]
                            sv = acc.setdefault("cfg", self._default_acc_settings()).setdefault("services", {})
                            sv[sv_k] = not bool(sv.get(sv_k, True))
                            self._save_accounts_storage()
                            sv_kb = {
                                "inline_keyboard": [
                                    [
                                        {"text": f"♟ الشطرنج: {'🟢' if sv.get('CHESS', True) else '🔴'}", "callback_data": f"cfg_acc_sv_tog_{idx}_CHESS"},
                                        {"text": f"📡 الإشارات: {'🟢' if sv.get('SIGNALS', True) else '🔴'}", "callback_data": f"cfg_acc_sv_tog_{idx}_SIGNALS"}
                                    ],
                                    [
                                        {"text": f"🗓️ المستقبلية: {'🟢' if sv.get('FUTURE', True) else '🔴'}", "callback_data": f"cfg_acc_sv_tog_{idx}_FUTURE"},
                                        {"text": f"🃏 Jocker15M: {'🟢' if sv.get('JOCKER15M', True) else '🔴'}", "callback_data": f"cfg_acc_sv_tog_{idx}_JOCKER15M"}
                                    ],
                                    [
                                        {"text": f"🕳️ الثغرات: {'🟢' if sv.get('EXPLOITS', True) else '🔴'}", "callback_data": f"cfg_acc_sv_tog_{idx}_EXPLOITS"}
                                    ],
                                    [{"text": "🔙 رجوع لإدارة الحسابات", "callback_data": "menu_accounts"}]
                                ]
                            }
                            await self.tg_api("editMessageText", {
                                "chat_id": ADMIN_CHAT_ID,
                                "message_id": msg_id,
                                "text": f"🧩 <b>الخدمات المفعّلة للحساب: {html.escape(acc['name'])}</b>",
                                "parse_mode": "HTML",
                                "reply_markup": sv_kb
                            })
                        continue
                    elif data.startswith("cfg_acc_set_amounts_"):
                        idx = int(data.replace("cfg_acc_set_amounts_", ""))
                        self.awaiting_input = f"ACC_CFG_AMOUNTS_{idx}"
                        await self.send_admin(
                            f"💵 أرسل المبالغ الأساسية للحساب <b>{html.escape(self.accounts[idx]['name'])}</b> بالترتيب:\n"
                            "<code>الشطرنج الإشارات المستقبلية Jocker15M الثغرات</code>\n"
                            "مثال: <code>10 5 10 5 15</code> (أو رقم واحد لتعميمه على الكل مثل <code>10</code>):"
                        )
                        continue
                    elif data.startswith("cfg_acc_set_mtg_"):
                        idx = int(data.replace("cfg_acc_set_mtg_", ""))
                        self.awaiting_input = f"ACC_CFG_MTG_{idx}"
                        await self.send_admin(
                            f"🔁 أرسل <b>عدد التدبيلات</b> ثم <b>المضاعف</b> للحساب <b>{html.escape(self.accounts[idx]['name'])}</b>:\n"
                            "مثال: <code>2 2</code> (تعني تدبيلتان بمضاعف ×2 لجميع خدمات هذا الحساب):"
                        )
                        continue
                    elif data.startswith("cfg_acc_set_limits_"):
                        idx = int(data.replace("cfg_acc_set_limits_", ""))
                        self.awaiting_input = f"ACC_CFG_LIMITS_{idx}"
                        await self.send_admin(
                            f"🎯 أرسل <b>حد الربح</b> ثم <b>حد الخسارة</b> للحساب <b>{html.escape(self.accounts[idx]['name'])}</b>:\n"
                            "مثال: <code>50 30</code> (ربح +$50 وخسارة -$30):"
                        )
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
                                self.config_account_idx = idx
                                self._prepare_account_switch(True)
                                self._sync_global_from_selected_account()
                                self._save_accounts_storage()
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
                                if idx == self.active_account_idx:
                                    self.active_account_idx = 0
                                    self._prepare_account_switch(True)
                                    self._sync_global_from_selected_account()
                                elif idx < self.active_account_idx:
                                    self.active_account_idx -= 1
                                self.config_account_idx = self.active_account_idx
                                self._save_accounts_storage()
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
                        source = self.selected_service_view
                        posted = await self.send_channel(report, source=source)
                        await self.send_admin('✅ نُشر تقرير الخدمة.' if posted else '⚠️ لم يُنشر تقرير الخدمة؛ تحقّق من القناة والصلاحيات.')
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
                        "reply_markup": self.build_main_keyboard('service' if data.startswith(('select_svc_view_', 'toggle_svc_')) else None)
                    })

                elif "message" in update:
                    msg = update["message"]
                    chat_id = str(msg["chat"]["id"])
                    text = (msg.get("text") or msg.get("caption") or "").strip()

                    # 2) إذا وصلت رسالة من القناة المصدر أو مُوجّهة منها في الخاص
                    if chat_id != str(ADMIN_CHAT_ID) or str(msg.get("from", {}).get("id")) != str(ADMIN_CHAT_ID):
                        continue
                    if (self.awaiting_input or '').startswith(('JOKER_PASTE:', 'FIVE:')):
                        if text in ('/cancel','/start'):
                            self.awaiting_input = None
                            await self.send_admin('أُلغي الإدخال.', self.build_main_keyboard())
                        elif self.awaiting_input.startswith('JOKER_PASTE:'):
                            await self._paste_joker(self.awaiting_input.split(':',1)[1], text)
                        else:
                            await self._set_five(text)
                        continue
                    if self.awaiting_input == 'PROFILE_UPLOAD':
                        if text in ('/cancel','/start'):
                            self.awaiting_input = self._profile_upload_target = None
                            await self.send_admin('أُلغي طلب الاستعادة.', self.build_main_keyboard())
                        elif isinstance(msg.get('document'), dict):
                            await self._accept_profile_document(msg['document'])
                        else:
                            await self.send_admin('أرسل ملف JSON كمستند، أو /cancel للإلغاء.')
                        continue
                    fwd_origin = msg.get("forward_origin") or {}
                    fwd_chat = msg.get("forward_from_chat") or (fwd_origin.get("chat") if fwd_origin.get("type") == "channel" else None)
                    if self.awaiting_input == 'CHANNEL_ROUTE' and self._channel_input and text not in ('/start','/cancel'):
                        await self._handle_channel_input(text, fwd_chat)
                        continue
                    if self.awaiting_input == 'CHANNEL_ROUTE' and text in ('/start','/cancel'):
                        self.awaiting_input = self._channel_input = None
                        panel, keys = self._channels_panel()
                        await self.send_admin(panel, keys)
                        continue
                    if self._is_matching_signal_source(fwd_chat) and self.awaiting_input != "SIG_SOURCE_CHAT":
                        origin_id = fwd_origin.get("message_id") or msg.get("forward_from_message_id")
                        if text and origin_id is not None:
                            ukey = f"ch_{self._normalize_chat_id_key(fwd_chat.get('id'))}_{origin_id}"
                            await self.process_incoming_external_signal(text, ukey)
                        continue

                    if fwd_chat and fwd_chat.get("type") == "channel":
                        if self.awaiting_input is None and (self.bot_engine_mode == "FUTURE" or self.svc_enabled.get("FUTURE")) and parse_future_signals_batch(text, datetime.now(TZ_UTC3)):
                            await self.ingest_future_signals_text(text)
                            continue
                        ch_id = fwd_chat.get("id")
                        ch_title = html.escape(fwd_chat.get("title", "القناة"))
                        if self.awaiting_input == "SIG_SOURCE_CHAT":
                            self.sig_source_chat_id = str(ch_id)
                            if fwd_chat.get("username"):
                                self.sig_source_username = str(fwd_chat.get("username")).lstrip("@")
                            self._save_bot_state()
                            self.awaiting_input = None
                            await self.send_admin(
                                f"✅ <b>تم اعتماد قناة الإشارات المصدر بنجاح:</b>\n"
                                f"📢 <b>القناة:</b> {ch_title}\n"
                                f"🔢 <b>الآيدي:</b> <code>{ch_id}</code>",
                                self.build_main_keyboard()
                            )
                        else:
                            await self.send_admin(
                                f"🆔 <b>تم استخراج آيدي القناة:</b>\n"
                                f"📢 <b>القناة:</b> {ch_title}\n"
                                f"🔢 <b>الآيدي:</b> <code>{ch_id}</code>"
                            )
                        continue

                    if self.awaiting_input == "ANALYZER_CHAT_ID" and text:
                        raw_in = text.strip()
                        if raw_in.lstrip("-").isdigit():
                            clean_n = raw_in.replace("-100", "").lstrip("-")
                            self.analyzer_chat_id = f"-100{clean_n}"
                        else:
                            self.analyzer_chat_id = raw_in
                        self.awaiting_input = "ANALYZER_FWD_SIGNAL"
                        await self.send_admin(
                            f"✅ تم تحديد القناة: <code>{html.escape(self.analyzer_chat_id)}</code>\n\n"
                            f"🔬 <b>الخطوة 2 من 5:</b> قم الآن بـ <b>إعادة توجيه (Forward) رسالة الإشارة</b> من القناة إلى هنا:"
                        )
                        continue

                    elif self.awaiting_input == "ANALYZER_FWD_SIGNAL":
                        self.analyzer_signal_sample = self._extract_msg_fingerprint(msg)
                        self.awaiting_input = "ANALYZER_FWD_WIN_DIRECT"
                        await self.send_admin(
                            "✅ تم حفظ نموذج <b>رسالة الإشارة</b>.\n\n"
                            "🔬 <b>الخطوة 3 من 5:</b> قم بـ <b>إعادة توجيه ملصق أو رسالة الإشارة الرابحة من أول دخول (مباشر)</b>:"
                        )
                        continue

                    elif self.awaiting_input == "ANALYZER_FWD_WIN_DIRECT":
                        self.analyzer_win_direct_sample = self._extract_msg_fingerprint(msg)
                        self.awaiting_input = "ANALYZER_FWD_WIN_MTG1"
                        await self.send_admin(
                            "✅ تم حفظ نموذج <b>الرابحة من أول دخول</b>.\n\n"
                            "🔬 <b>الخطوة 4 من 5:</b> قم بـ <b>إعادة توجيه ملصق أو رسالة الإشارة الرابحة من التدبيلة الأولى فقط</b>:"
                        )
                        continue

                    elif self.awaiting_input == "ANALYZER_FWD_WIN_MTG1":
                        self.analyzer_win_mtg1_sample = self._extract_msg_fingerprint(msg)
                        self.awaiting_input = "ANALYZER_FWD_LOSS"
                        await self.send_admin(
                            "✅ تم حفظ نموذج <b>الرابحة من التدبيلة الأولى</b>.\n\n"
                            "🔬 <b>الخطوة 5 من 5:</b> قم بـ <b>إعادة توجيه ملصق أو رسالة الصفقة الخاسرة</b>:"
                        )
                        continue

                    elif self.awaiting_input == "ANALYZER_FWD_LOSS":
                        self.analyzer_loss_sample = self._extract_msg_fingerprint(msg)
                        self.awaiting_input = "ANALYZER_DATE_START"
                        await self.send_admin(
                            "✅ تم حفظ نموذج <b>الصفقة الخاسرة</b>.\n\n"
                            "📅 أرسل الآن <b>تاريخ البداية</b> للتحليل (مثال: <code>1/11/2026</code>):"
                        )
                        continue

                    elif self.awaiting_input == "ANALYZER_DATE_START" and text:
                        if self._parse_dmy_date(text):
                            self.analyzer_start_str = text.strip()
                            self.awaiting_input = "ANALYZER_DATE_END"
                            await self.send_admin(
                                f"✅ تاريخ البداية: <code>{self.analyzer_start_str}</code>\n"
                                f"📅 أرسل الآن <b>تاريخ النهاية</b> (مثال: <code>9/12/2026</code>):"
                            )
                        else:
                            await self.send_admin("⚠️ صيغة التاريخ غير صحيحة. أرسل مثل: <code>1/11/2026</code>")
                        continue

                    elif self.awaiting_input == "ANALYZER_DATE_END" and text:
                        if self._parse_dmy_date(text):
                            self.analyzer_end_str = text.strip()
                            self.awaiting_input = None
                            await self.send_admin("⏳ جاري تحليل القناة وحساب النتائج لكل يوم والإجمالي...")
                            rep_an = await self.run_custom_channel_analyzer(self.analyzer_start_str, self.analyzer_end_str)
                            await self.send_admin(rep_an, self.build_main_keyboard())
                        else:
                            await self.send_admin("⚠️ صيغة التاريخ غير صحيحة. أرسل مثل: <code>9/12/2026</code>")
                        continue

                    if not text:
                        continue

                    # السماح بلصق نص إشارة مباشرة في الخاص لتنفيذها فورًا في وضع الإشارات
                    if self.bot_engine_mode == "SIGNALS" and self.awaiting_input is None and "ENTRY" in text.upper() and ("CALL" in text.upper() or "PUT" in text.upper()):
                        ukey = f"manual_{msg.get('message_id')}"
                        await self.process_incoming_external_signal(text, ukey)
                        continue

                    if text in ("/start", "/menu", "القائمة"):
                        self.ui_screen = "GENERAL"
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
                    if self.awaiting_input == "JOCKER1M_ANALYZE_START":
                        if self._parse_dmy_date(text):
                            self.jocker1m_range_start_str = text.strip()
                            self.awaiting_input = "JOCKER1M_ANALYZE_END"
                            await self.send_admin(f"✅ تاريخ البداية: <code>{self.jocker1m_range_start_str}</code>\n📅 أرسل الآن <b>تاريخ النهاية</b> (مثال: <code>8/12/2026</code>):")
                        else:
                            await self.send_admin("⚠️ صيغة التاريخ غير صحيحة. أرسل مثل: <code>1/11/2026</code>")
                        continue
                    elif self.awaiting_input == "JOCKER1M_ANALYZE_END":
                        if self._parse_dmy_date(text):
                            self.jocker1m_range_end_str = text.strip()
                            self.awaiting_input = None
                            await self.send_admin("⏳ جاري فحص سجل قناة Jocker1M وحساب الربح والخسارة اليومي والإجمالي...")
                            j1_rep = await self.analyze_jocker1m_channel_period(self.jocker1m_range_start_str, self.jocker1m_range_end_str)
                            await self.send_admin(j1_rep, self.build_main_keyboard())
                        else:
                            await self.send_admin("⚠️ صيغة التاريخ غير صحيحة. أرسل مثل: <code>8/12/2026</code>")
                        continue
                    elif self.awaiting_input == "JOCKER1M_BASE_AMOUNT":
                        try:
                            val = float(text.replace("$", ""))
                            if val >= 1:
                                self.jocker1m_base_amount = val
                                self._update_selected_account_svc("JOCKER1M_1M", amount=val)
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم ضبط المبلغ الأساسي لـ <b>Jocker1M</b> إلى <b>${val:g}</b>.", self.build_main_keyboard())
                        except ValueError:
                            pass
                    elif self.awaiting_input == "JOCKER1M_MTG_STEPS":
                        try:
                            st = int(text)
                            if 0 <= st <= 10:
                                self.jocker1m_mtg_steps = st
                                self._update_selected_account_svc("JOCKER1M_1M", steps=st)
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم ضبط تدبيلات <b>Jocker1M</b> إلى <b>{st}</b>.", self.build_main_keyboard())
                        except ValueError:
                            pass
                    elif self.awaiting_input == "JOCKER1M_MTG_MULT":
                        try:
                            mv = float(text.lower().replace("×", "").replace("x", "").strip())
                            if 0.5 <= mv <= 10.0:
                                self.jocker1m_mtg_multiplier = mv
                                self._update_selected_account_svc("JOCKER1M_1M", mult=mv)
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم ضبط حجم تدبيل <b>Jocker1M</b> إلى <b>×{mv:g}</b>.", self.build_main_keyboard())
                        except ValueError:
                            pass
                    elif self.awaiting_input == "JOCKER1M_DELAY":
                        try:
                            dv = float(text)
                            if 0.0 <= dv <= 2.0:
                                self.jocker1m_entry_delay = dv
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم ضبط تأخير <b>Jocker1M</b> إلى <b>+{dv:g}ث</b>.", self.build_main_keyboard())
                        except ValueError:
                            pass
                    elif self.awaiting_input == "JOCKER1M_CHAT_ID":
                        self.jocker1m_pending_queue.clear()
                        self.jocker1m_chat_id = text.strip()
                        self._save_bot_state()
                        self.awaiting_input = None
                        await self.send_admin(f"✅ تم تحديث قناة Jocker1M إلى <code>{self.jocker1m_chat_id}</code>.", self.build_main_keyboard())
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
                                    if self.output_channels.get("FUTURE"):
                                        await self.send_channel(ch_txt, source="FUTURE")
                        else:
                            await self.send_admin("⚠️ صيغة التاريخ غير صحيحة. أرسل مثل: <code>5/12/2026</code>")
                        continue
                    elif self.awaiting_input == "FUTURE_BATCH_INPUT":
                        await self.ingest_future_signals_text(text)
                        continue
                    elif self.awaiting_input in ("FUTURE_WIN_TARGET", "JOCKER_WIN_TARGET", "JOCKER1M_WIN_TARGET"):
                        try:
                            parts = [int(x) for x in text.replace("-", " ").replace("/", " ").split()]
                            wt = parts[0]
                            pen = parts[1] if len(parts) >= 2 else 3
                            if 1 <= wt <= 200 and 0 <= pen <= 50:
                                if self.awaiting_input == "FUTURE_WIN_TARGET":
                                    self.future_win_target_total = wt
                                    self.future_win_remaining = wt
                                    self.future_loss_penalty = pen
                                    self.future_win_limit_enabled = True
                                    lbl = "المستقبلية"
                                elif self.awaiting_input == "JOCKER_WIN_TARGET":
                                    self.jocker_win_target_total = wt
                                    self.jocker_win_remaining = wt
                                    self.jocker_loss_penalty = pen
                                    self.jocker_win_limit_enabled = True
                                    lbl = "Jocker15M"
                                else:
                                    self.jocker1m_win_target_total = wt
                                    self.jocker1m_win_remaining = wt
                                    self.jocker1m_loss_penalty = pen
                                    self.jocker1m_win_limit_enabled = True
                                    lbl = "Jocker1M"
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(
                                    f"✅ تم تفعيل <b>حد الصفقات الرابحة لـ {lbl}</b>:\n"
                                    f"🏆 <b>الهدف:</b> <code>{wt}</code> صفقات رابحة | ➕ <b>الزيادة عند الخسارة:</b> <code>+{pen}</code> صفقات.",
                                    self.build_main_keyboard()
                                )
                            else:
                                await self.send_admin("⚠️ أدخل أرقامًا صحيحة (مثال: <code>4 3</code> أو <code>4 4</code>):")
                        except Exception:
                            await self.send_admin("⚠️ أرسل الهدف وزيادة الخسارة (مثال: <code>4 3</code> أو <code>4 4</code>):")
                    elif self.awaiting_input == "FUTURE_BASE_AMOUNT":
                        try:
                            val = float(text.replace("$", ""))
                            if val >= 1:
                                self.future_base_amount = val
                                self._update_selected_account_svc("FUTURE", amount=val)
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
                                self._update_selected_account_svc("FUTURE", steps=st)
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
                                self._update_selected_account_svc("FUTURE", mult=mult_val)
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
                    if self.awaiting_input is None and (self.bot_engine_mode == "FUTURE" or self.svc_enabled.get("FUTURE")) and parse_future_signals_batch(text, datetime.now(TZ_UTC3)):
                        await self.ingest_future_signals_text(text)
                        continue

                    elif self.awaiting_input == "PULSE_RSI14":
                        try:
                            parts = text.replace("-", " ").replace("/", " ").split()
                            self.pulse_rsi_14_os, self.pulse_rsi_14_ob = float(parts[0]), float(parts[1])
                            self._save_bot_state()
                            self.awaiting_input = None
                            await self.send_admin("✅ تم تحديث RSI14.", self.build_pulse_settings_keyboard())
                        except Exception:
                            await self.send_admin("⚠️ أرسل رقمين مثل: <code>32.5 67.5</code>")
                    elif self.awaiting_input == "PULSE_RSI7":
                        try:
                            parts = text.replace("-", " ").replace("/", " ").split()
                            self.pulse_rsi_7_os, self.pulse_rsi_7_ob = float(parts[0]), float(parts[1])
                            self._save_bot_state()
                            self.awaiting_input = None
                            await self.send_admin("✅ تم تحديث RSI7.", self.build_pulse_settings_keyboard())
                        except Exception:
                            await self.send_admin("⚠️ أرسل رقمين مثل: <code>27.5 72.5</code>")
                    elif self.awaiting_input == "PULSE_BB":
                        try:
                            b_v = float(text.replace("%", ""))
                            if 50 <= b_v <= 98:
                                self.pulse_bb_zone = b_v / 100.0
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم تحديث البولينجر إلى <b>{int(b_v)}%</b>.", self.build_pulse_settings_keyboard())
                        except ValueError:
                            pass
                    elif self.awaiting_input == "PULSE_STOCH":
                        try:
                            parts = text.replace("-", " ").replace("/", " ").split()
                            self.pulse_stoch_os, self.pulse_stoch_ob = float(parts[0]), float(parts[1])
                            self._save_bot_state()
                            self.awaiting_input = None
                            await self.send_admin("✅ تم تحديث ستوكاستيك.", self.build_pulse_settings_keyboard())
                        except Exception:
                            await self.send_admin("⚠️ أرسل رقمين مثل: <code>23 77</code>")
                    elif self.awaiting_input == "PULSE_BODY":
                        try:
                            bd_v = float(text.replace("%", ""))
                            if 15 <= bd_v <= 60:
                                self.pulse_min_body_ratio = bd_v / 100.0
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم تحديث نسبة الجسم إلى <b>{int(bd_v)}%</b>.", self.build_pulse_settings_keyboard())
                        except ValueError:
                            pass
                    elif self.awaiting_input == "PULSE_DELAY":
                        try:
                            dl_v = float(text)
                            if 0.0 <= dl_v <= 2.0:
                                self.pulse_entry_extra_delay = dl_v
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم تحديث تأخير الدخول إلى <b>+{dl_v:g}ث</b>.", self.build_main_keyboard())
                        except ValueError:
                            pass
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
                    elif self.awaiting_input == 'MANUAL_FIXED_AMOUNT':
                        await self._manual_save_input(text)
                        continue
                    elif self.awaiting_input == "EXPLOIT_BASE_AMOUNT":
                        try:
                            val = float(text.replace("$", ""))
                            if val >= 1:
                                self.exploit_base_amount = val
                                self._update_selected_account_svc("EXPLOITS", amount=val)
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم ضبط المبلغ الأساسي لخدمة <b>الثغرات</b> إلى <b>${val:g}</b>.", self.build_main_keyboard())
                        except ValueError:
                            pass
                    elif self.awaiting_input == "EXPLOIT_MTG_STEPS":
                        try:
                            st = int(text)
                            if 0 <= st <= 10:
                                self.exploit_mtg_steps = st
                                self._update_selected_account_svc("EXPLOITS", steps=st)
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم ضبط تدبيلات <b>الثغرات</b> إلى <b>{st}</b>.", self.build_main_keyboard())
                        except ValueError:
                            pass
                    elif self.awaiting_input == "EXPLOIT_MTG_MULT":
                        try:
                            mv = float(text.lower().replace("×", "").replace("x", "").strip())
                            if 0.5 <= mv <= 10.0:
                                self.exploit_mtg_multiplier = mv
                                self._update_selected_account_svc("EXPLOITS", mult=mv)
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم ضبط حجم تدبيل <b>الثغرات</b> إلى <b>×{mv:g}</b>.", self.build_main_keyboard())
                        except ValueError:
                            pass
                    elif self.awaiting_input == "EXPLOIT_DELAY":
                        try:
                            dv = float(text)
                            if 0.0 <= dv <= 2.0:
                                self.exploit_entry_delay = dv
                                self._save_bot_state()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم ضبط تأخير <b>الثغرات</b> إلى <b>+{dv:g}ث</b>.", self.build_main_keyboard())
                        except ValueError:
                            pass
                    elif self.awaiting_input == "EXPLOIT_CHAT_ID":
                        self.exploit_chat_id = text.strip()
                        self._save_bot_state()
                        self.awaiting_input = None
                        await self.send_admin(f"✅ تم تحديث قناة الثغرات إلى <code>{self.exploit_chat_id}</code>.", self.build_main_keyboard())
                    elif self.awaiting_input == "JOCKER_BASE_AMOUNT":
                        try:
                            val = float(text.replace("$", ""))
                            if val >= 1:
                                self.jocker_base_amount = val
                                self._update_selected_account_svc("JOCKER15M", amount=val)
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
                                self._update_selected_account_svc("JOCKER15M", steps=st)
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
                                self._update_selected_account_svc("JOCKER15M", mult=mv)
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
                        self.jocker_pending_queue.clear()
                        self.jocker_chat_id = text.strip()
                        self._save_bot_state()
                        self.awaiting_input = None
                        await self.send_admin(f"✅ تم تحديث قناة Jocker15M إلى <code>{self.jocker_chat_id}</code>.", self.build_main_keyboard())

                    if self.awaiting_input == "PULSE_BASE_AMOUNT":
                        try:
                            val = float(text.replace("$", ""))
                            if val >= 1:
                                self.pulse_base_amount = val
                                if self.selected_service_view == "PULSE":
                                    self.effective_base_amount = (val + self.boost_increment) if self.in_boost_recovery else val
                                self._save_bot_state()
                                self.awaiting_input = None
                                p_lad = " ⬅️ ".join(f"${x}" for x in self.get_trade_ladder(source="PULSE"))
                                await self.send_admin(
                                    f"✅ تم ضبط <b>المبلغ الأساسي للقنص السريع</b> إلى <b>${val:g}</b>.\n"
                                    f"🔁 سلم التدبيل: <code>{p_lad}</code>",
                                    self.build_main_keyboard()
                                )
                        except ValueError:
                            await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>10</code>):")

                    elif self.awaiting_input == "PULSE_MTG_STEPS":
                        try:
                            st = int(text)
                            if 0 <= st <= 10:
                                self.pulse_mtg_steps = st
                                self._save_bot_state()
                                self.awaiting_input = None
                                p_lad = " ⬅️ ".join(f"${x}" for x in self.get_trade_ladder(source="PULSE"))
                                await self.send_admin(
                                    f"✅ تم ضبط <b>عدد التدبيلات للقنص السريع</b> إلى <b>{st}</b>.\n"
                                    f"🔁 السلم: <code>{p_lad}</code>",
                                    self.build_main_keyboard()
                                )
                            else:
                                await self.send_admin("⚠️ أدخل رقمًا بين 0 و 10:")
                        except ValueError:
                            await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>1</code>):")

                    elif self.awaiting_input == "PULSE_MTG_MULT":
                        try:
                            clean_m = text.lower().replace("×", "").replace("x", "").strip()
                            mult_val = float(clean_m)
                            if 0.5 <= mult_val <= 10.0:
                                self.pulse_mtg_multiplier = mult_val
                                self._save_bot_state()
                                self.awaiting_input = None
                                p_lad = " ⬅️ ".join(f"${x}" for x in self.get_trade_ladder(source="PULSE"))
                                await self.send_admin(
                                    f"✅ تم ضبط <b>حجم التدبيل للقنص السريع</b> إلى <b>×{mult_val:g}</b>.\n"
                                    f"🔁 السلم: <code>{p_lad}</code>",
                                    self.build_main_keyboard()
                                )
                            else:
                                await self.send_admin("⚠️ أدخل معاملًا بين 0.5 و 10:")
                        except ValueError:
                            await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>1</code> أو <code>2</code>):")

                    if self.awaiting_input == "SIG_BASE_AMOUNT":
                        try:
                            val = float(text.replace("$", ""))
                            if val >= 1:
                                self.sig_base_amount = val
                                if self.selected_service_view == "SIGNALS":
                                    self.effective_base_amount = (val + self.boost_increment) if self.in_boost_recovery else val
                                self._save_bot_state()
                                self.awaiting_input = None
                                sig_lad = " ⬅️ ".join(f"${x}" for x in self.get_trade_ladder(source="SIGNALS"))
                                await self.send_admin(
                                    f"✅ تم ضبط <b>المبلغ الأساسي لقناة الإشارات</b> إلى <b>${val:g}</b>.\n"
                                    f"🔁 سلم التدبيل: <code>{sig_lad}</code>",
                                    self.build_main_keyboard()
                                )
                        except ValueError:
                            await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>10</code>):")

                    elif self.awaiting_input == "SIG_MTG_STEPS":
                        try:
                            st = int(text)
                            if 0 <= st <= 10:
                                self.sig_mtg_steps = st
                                self._save_bot_state()
                                self.awaiting_input = None
                                sig_lad = " ⬅️ ".join(f"${x}" for x in self.get_trade_ladder(source="SIGNALS"))
                                await self.send_admin(
                                    f"✅ تم ضبط <b>عدد التدبيلات</b> إلى <b>{st}</b>.\n"
                                    f"🔁 السلم: <code>{sig_lad}</code>",
                                    self.build_main_keyboard()
                                )
                            else:
                                await self.send_admin("⚠️ أدخل رقمًا بين 0 و 10:")
                        except ValueError:
                            await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>2</code>):")

                    elif self.awaiting_input == "SIG_MTG_MULT":
                        try:
                            clean_m = text.lower().replace("×", "").replace("x", "").strip()
                            mult_val = float(clean_m)
                            if 0.5 <= mult_val <= 10.0:
                                self.sig_mtg_multiplier = mult_val
                                self._save_bot_state()
                                self.awaiting_input = None
                                sig_lad = " ⬅️ ".join(f"${x}" for x in self.get_trade_ladder(source="SIGNALS"))
                                note = " (مبلغ ثابت بدون مضاعفة)" if mult_val == 1 else ""
                                await self.send_admin(
                                    f"✅ تم ضبط <b>حجم التدبيل</b> إلى <b>×{mult_val:g}</b>{note}.\n"
                                    f"🔁 السلم: <code>{sig_lad}</code>",
                                    self.build_main_keyboard()
                                )
                            else:
                                await self.send_admin("⚠️ أدخل معاملًا بين 1 و 10 (مثال: <code>1</code> أو <code>2</code> أو <code>3</code>):")
                        except ValueError:
                            await self.send_admin("⚠️ أرسل رقمًا صحيحًا (مثال: <code>1</code> أو <code>2</code> أو <code>3</code>):")

                    elif self.awaiting_input == "SIG_SOURCE_CHAT":
                        clean_src = text.strip()
                        if clean_src.startswith("@") or "t.me/" in clean_src:
                            uname = clean_src.split("/")[-1].lstrip("@")
                            self.sig_source_username = uname
                        else:
                            self.sig_source_chat_id = clean_src
                        self._save_bot_state()
                        self.awaiting_input = None
                        await self.send_admin(
                            f"✅ تم تحديث قناة المصدر إلى: <code>@{self.sig_source_username}</code> (<code>{self.sig_source_chat_id}</code>)",
                            self.build_main_keyboard()
                        )

                    if self.awaiting_input and self.awaiting_input.startswith("ACC_CFG_AMOUNTS_"):
                        idx = int(self.awaiting_input.replace("ACC_CFG_AMOUNTS_", ""))
                        try:
                            nums = [float(x.replace("$", "")) for x in text.split()]
                            if 0 <= idx < len(self.accounts) and nums:
                                cfg = self.accounts[idx].setdefault("cfg", self._default_acc_settings())
                                keys = ["CHESS", "SIGNALS", "FUTURE", "JOCKER15M", "EXPLOITS"]
                                if len(nums) == 1:
                                    for k in keys:
                                        cfg["base_amounts"][k] = nums[0]
                                else:
                                    for k, v in zip(keys, nums):
                                        cfg["base_amounts"][k] = v
                                self._save_accounts_storage()
                                self.awaiting_input = None
                                await self.send_admin("✅ تم حفظ المبالغ الأساسية المستقلة للحساب بنجاح!", self.build_accounts_keyboard())
                        except ValueError:
                            await self.send_admin("⚠️ أرسل أرقامًا صحيحة مثل: <code>10 5 10 5 15</code>")
                        continue

                    if self.awaiting_input and self.awaiting_input.startswith("ACC_CFG_MTG_"):
                        idx = int(self.awaiting_input.replace("ACC_CFG_MTG_", ""))
                        try:
                            parts = text.lower().replace("×", "").replace("x", "").split()
                            st_v, mult_v = int(parts[0]), float(parts[1])
                            if 0 <= idx < len(self.accounts):
                                cfg = self.accounts[idx].setdefault("cfg", self._default_acc_settings())
                                for k in ("CHESS", "SIGNALS", "FUTURE", "JOCKER15M", "EXPLOITS"):
                                    cfg["mtg_steps"][k] = st_v
                                    cfg["mtg_mult"][k] = mult_v
                                self._save_accounts_storage()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم ضبط تدبيلات الحساب إلى <b>{st_v}</b> ومضاعف <b>×{mult_v:g}</b>.", self.build_accounts_keyboard())
                        except Exception:
                            await self.send_admin("⚠️ أرسل رقمين مثل: <code>2 2</code>")
                        continue

                    if self.awaiting_input and self.awaiting_input.startswith("ACC_CFG_LIMITS_"):
                        idx = int(self.awaiting_input.replace("ACC_CFG_LIMITS_", ""))
                        try:
                            parts = [float(x.replace("$", "")) for x in text.split()]
                            if 0 <= idx < len(self.accounts) and len(parts) >= 2:
                                cfg = self.accounts[idx].setdefault("cfg", self._default_acc_settings())
                                cfg["profit_limit"] = parts[0]
                                cfg["loss_limit"] = parts[1]
                                cfg["limits_enabled"] = True
                                self._save_accounts_storage()
                                self.awaiting_input = None
                                await self.send_admin(f"✅ تم ضبط حدود الحساب (+${parts[0]:g} / -${parts[1]:g}) وتفعيلها.", self.build_accounts_keyboard())
                        except Exception:
                            await self.send_admin("⚠️ أرسل رقمين مثل: <code>50 30</code>")
                        continue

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
                                self._update_selected_account_svc("CHESS", amount=val)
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
                                self._update_selected_account_svc("CHESS", steps=steps)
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
            except Exception as exc:
                log('TG_CONTROL_ERR', type(exc).__name__)
            finally:
                inbox.task_done()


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
        self._manual_tick_wall[asset] = ts - self.server_hour_shift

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
        signal_uid: SignalID | None,
        is_draw_retry: bool = False,
        is_cont_entry: bool = False,
        cycle_base: float | None = None,
        trade_source: str = "CHESS",
        duration_sec: int = TRADE_DURATION
    ):
        ws = self.ws
        if not ws or not self.authenticated or not self.is_running or self._connection_auth_frame != self.auth_frame:
            log("ORDER_SKIP", f"{trade_source} | {asset}: الاتصال أو المصادقة أو التداول غير جاهز")
            if signal_uid is not None:
                self.enqueue_signal_reply(signal_uid, "⚠️ لم يُرسل الأمر: الاتصال أو المصادقة أو التداول غير جاهز.")
            return False
        if trade_source in self.FIVE_SERVICES:
            if duration_sec != 300 or (trade_source == 'JOCKER5M' and asset != 'EURUSD') or (self.open_assets and asset not in self.open_assets):
                return False
            if self.svc_payout_filter_enabled.get(trade_source) and self.payouts.get(asset, -1) < self.svc_min_payout[trade_source]:
                self.enqueue_signal_reply(signal_uid, '⚠️ لم يُرسل أمر 5M: العائد غير معروف أو دون الحد.')
                return False
        manual = trade_source == 'EXPLOITS' 
        if manual and (g_idx != 0 or p_idx != 0 or is_draw_retry or is_cont_entry or trade_minute != 0
                       or duration_sec not in {m * 60 for m in self.MANUAL_MINUTES} or cycle_base != self._manual_amount()
                       or self._manual_error(asset, self._manual_context())):
            return False
        if (not manual and not self.svc_enabled.get(trade_source, False)) or direction not in ("put", "call") or duration_sec <= 0:
            return False

        if self.check_and_enforce_limits():
            return

        if cycle_base is None:
            cycle_base = self.get_current_entry_base(source=trade_source)

        ladder = [cycle_base] if manual else self.get_trade_ladder(custom_base=cycle_base, source=trade_source)
        if trade_source == "CHESS" and not self.martingale_enabled:
            g_idx = 0
        else:
            g_idx = g_idx % len(ladder)

        amount = ladder[g_idx]
        if not math.isfinite(amount) or amount <= 0:
            log("ORDER_SKIP", f"{trade_source}: مبلغ غير صالح")
            return False

        # حماية حد الخسارة قبل التنفيذ
        rem_loss = self.get_remaining_loss_allowance()
        if rem_loss is not None and amount > (rem_loss + 1e-6):
            if self.active_trades:
                self._risk_note("loss_guard", "🛑 لم يُرسل أمر جديد: المبلغ يتجاوز هامش الخسارة المتبقي. انتظر إغلاق الصفقات المفتوحة ولا تطارد التعويض.")
                return False
            log("LIMIT_GUARD", f"🛑 إيقاف الدخول لأن مبلغ الصفقة (${amount}) يتجاوز المتبقي من حد الخسارة (${rem_loss:.2f})")
            self.is_running = False
            self.full_reset_to_scanning("تجاوز مبلغ الصفقة لحد الخسارة المتبقي")
            asyncio.create_task(self.send_admin(
                f"🛑 <b>تم إيقاف التداول تلقائيًا لحماية حد الخسارة ⚠️</b>\n"
                f"مبلغ الدخول القادم (<code>${amount}</code>) يتجاوز المتبقي من حد الخسارة (<code>${rem_loss:.2f}</code>).",
                self.build_main_keyboard()
            ))
            return

        req_id = max(int(time.time() * 1000), self._next_order_request_id + 1)
        self._next_order_request_id = req_id
        is_demo_flag = 1 if self.is_demo_mode else 0

        short_joker = trade_source == "JOCKER1M_1M"
        if not (manual or short_joker or trade_source in ("JOCKER5M", "JOCKER5M_AI", "JOCKER15M")):
            try:
                await asyncio.wait_for(self.ensure_subscribed(asset), 2)
            except asyncio.TimeoutError:
                log("SUB_TIMEOUT", f"{trade_source} | {asset}: لم يُرسل الأمر")
                return False
        if ws is not self.ws or not self.is_running or not self.authenticated or self._connection_auth_frame != self.auth_frame:
            log("ORDER_SKIP", f"{trade_source} | {asset}: تغيّر الاتصال أو الحساب أثناء الاشتراك")
            return False
        if self.check_and_enforce_limits() or (not manual and not self.svc_enabled.get(trade_source, False)):
            return False

        self.trade_seq += 1
        entry_price = self.latest_prices.get(asset)
        now_srv = self.get_server_now()
        if trade_minute > 0:
            close_ts = float(trade_minute + duration_sec) + SERVER_CLOCK_OFFSET
        else:
            close_ts = now_srv + duration_sec + MARTINGALE_OFFSET

        sig_sym = self.format_signal_symbol(asset)
        dir_text = "🟢 CALL UP 📈" if direction == "call" else "🔴 PUT DOWN 📉"

        if trade_source == "SIGNALS":
            # البطاقة نُشرت مسبقاً في القناة لحظة استلام الإشارة، ولا نرسل رسالة "تم الدخول"
            pass
        elif is_cont_entry:
            cont_msg = (
                f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
                f"┃ 🔄 <b>مواصلة النموذج (دخول عكسي)</b>\n"
                f"┃ 🏛 <code>{sig_sym}</code>\n"
                f"┃ ⏱ Expiry  M1\n"
                f"┃ {dir_text}\n"
                f"╰━━━━━━━━━━━━━━━╯"
            )
            signal_uid = self.enqueue_new_signal(cont_msg)
        trade_obj = {
            "trade_id": self.trade_seq,
            "entry_wall": time.time(),
            "request_id": req_id,
            "order_confirmed": False,
            "initial_order": p_idx == 0 and not is_draw_retry,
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
        }
        self.active_trades.append(trade_obj)
        self.refresh_mode_state()

        order_payload = {
            "asset": asset,
            "amount": amount,
            "action": direction,
            "isDemo": is_demo_flag,
            "requestId": req_id,
            "optionType": 100,
            "time": int(duration_sec)
        }

        try:
            await asyncio.wait_for(ws.send(f'42["openOrder",{json.dumps(order_payload, allow_nan=False)}]'), 3)
        except Exception as exc:
            if isinstance(exc, asyncio.TimeoutError):
                # Delivery may have happened. Pause new entries and reconnect without replay.
                self.is_running = False
                self.manual_pending.clear()
                asyncio.create_task(ws.close())
            elif trade_obj in self.active_trades and not trade_obj.get('order_confirmed'):
                self.active_trades.remove(trade_obj)
            self.refresh_mode_state()
            log("ORDER_SEND_UNKNOWN", f"{trade_source} | {asset} | {req_id} | {type(exc).__name__}")
            if not manual:
                self.enqueue_signal_reply(signal_uid, "⚠️ تعذّر التحقق من إرسال الأمر. راجع سجل المنصة؛ لن يُعاد الإرسال تلقائيًا.")
            return False
        if manual or short_joker or trade_source in ("JOCKER5M", "JOCKER5M_AI", "JOCKER15M"):
            asyncio.create_task(self.ensure_subscribed(asset))
        log("ORDER_SENT", f"{trade_source} | {asset} | الطلب {req_id} بانتظار تأكيد المنصة")
        return True

    def _match_pending_order(self, data):
        pending = [t for t in self.active_trades if not t.get("order_confirmed")]
        req = data.get("requestId", data.get("request_id"))
        asset = data.get("asset")
        if req is not None:
            candidates = [t for t in pending if str(t.get("request_id")) == str(req) and (not asset or t["asset"] == asset)]
        elif asset:
            candidates = [t for t in pending if t["asset"] == asset]
        else:
            return None
        return candidates[0] if len(candidates) == 1 else None

    @staticmethod
    def _manual_clock(epoch):
        return datetime.fromtimestamp(epoch, TZ_UTC3).strftime('%H:%M:%S')

    def _manual_open_card(self, trade, data):
        # Prefer the broker timestamp only when it is close to the order's send time.
        broker_time = None
        for key in ('openTimestamp', 'openTime', 'open_timestamp'):
            try:
                candidate = normalize_ts(data.get(key))
                if abs(candidate - trade['entry_wall']) <= 30:
                    broker_time = candidate
                    break
            except (TypeError, ValueError, OverflowError):
                pass
        if broker_time is not None:
            trade['entry_wall'] = broker_time
        trade['close_ts'] = trade['entry_wall'] + self.server_hour_shift + trade['duration_sec']
        dot = '🟢' if trade['direction'] == 'call' else '🔴'
        pair = html.escape(trade['asset'])
        card = (f"📊 <code>{pair}</code>\n{dot} <b>{trade['direction'].upper()}</b>\n"
                f"🕒 <code>{self._manual_clock(trade['entry_wall'])}</code> [UTC+3]\n"
                f"⌛ <b>{trade['duration_sec']//60} دقيقة</b>\n"
                f"<i>{'وقت فتح المنصة' if broker_time is not None else 'وقت إرسال الأمر'} · {'Demo' if self.is_demo_mode else 'Live'}</i>")
        trade['signal_uid'] = self.enqueue_new_signal(card, source='EXPLOITS')
        self._risk_note('manual_entry', '🌿 خذ نفسًا. التزم بالمبلغ الذي اخترته مسبقًا، ولا تستعجل صفقة ثانية.')

    def _manual_close_card(self, trade, result=None):
        if result == 'LOSS':
            if self._manual_cooldown_enabled():
                self._manual_cooldowns[self._manual_risk_key()] = time.monotonic() + 120
                self.manual_pending.clear()
                self._risk_note('manual_pause', '⏸ استراحة حماية: توقف الدخول اليدوي دقيقتين، وأُلغيت الطلبات التي لم تُرسل.', interval=120)
            else:
                self._risk_note('manual_loss', '🌿 لا يلزم تعويض الخسارة الآن. ابتعد قليلًا عن الشاشة قبل أي قرار جديد.')
        uid = trade.get('signal_uid')
        if uid is None:
            log('MANUAL_UNCONFIRMED', trade['asset'])
            return
        if result is None:
            close_epoch = trade['entry_wall'] + trade['duration_sec']
            stamp = self._manual_tick_wall.get(trade['asset'], 0)
            price = self.latest_prices.get(trade['asset'])
            result = self.evaluate_trade_result(trade) if trade.get('price_confirmed') and price is not None and math.isfinite(price) and abs(stamp - close_epoch) <= 3 else 'UNKNOWN'
            label = 'تقديرية من سعر السوق' if result != 'UNKNOWN' else 'غير متاحة؛ لم يصل إغلاق مطابق ولا سعر حديث'
        else:
            label = 'مؤكدة من المنصة' if result != 'UNKNOWN' else 'وصل الإغلاق، لكن بيان النتيجة لم يكن حاسمًا'
        if result in ('WIN', 'LOSS'):
            self.record_trade_outcome(trade['asset'], result == 'WIN', 1, trade_source='EXPLOITS')
        badge = {'WIN': '✅ WIN', 'LOSS': '❌ LOSS', 'DRAW': '➖ DRAW', 'UNKNOWN': '⚪ غير مؤكدة'}[result]
        self.enqueue_signal_reply(uid, f"<b>{badge}</b> · <code>{html.escape(trade['asset'])}</code>\n{label}")

    def _manual_schedule_panel_refresh(self):
        if not self.manual_panel or self.manual_panel['screen'] != 'trade':
            return
        if self._manual_panel_refresh and not self._manual_panel_refresh.done():
            return
        async def refresh():
            await asyncio.sleep(0.5)
            p = self.manual_panel
            if p and p['screen'] == 'trade' and p['context'] == self._manual_context():
                await self._show_manual(p['msg_id'], asset=p['asset'], minutes=p['minutes'], token=p['token'],
                                        order_token=p['order_token'], screen='trade')
        self._manual_panel_refresh = asyncio.create_task(refresh())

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

        return "UNKNOWN"

    def _handle_service_win_goal_step(self, svc_code: str, is_win: bool):
        if svc_code == "FUTURE":
            en, rem_attr, tgt_attr, pen_attr, q_ref, label_ar = (
                self.future_win_limit_enabled, "future_win_remaining", "future_win_target_total", "future_loss_penalty", self.future_pending_queue, "المستقبلية"
            )
        elif svc_code == "JOCKER5M":
            en, rem_attr, tgt_attr, pen_attr, q_ref, label_ar = (
                self.jocker5m_win_limit_enabled, 'jocker5m_win_remaining', 'jocker5m_win_target_total',
                'jocker5m_loss_penalty', self.jocker5m_pending_queue, 'Jocker5M')
        elif svc_code == "JOCKER5M_AI":
            en, rem_attr, tgt_attr, pen_attr, q_ref, label_ar = (
                self.jocker5ai_win_limit_enabled, 'jocker5ai_win_remaining', 'jocker5ai_win_target_total',
                'jocker5ai_loss_penalty', self.jocker5ai_pending_queue, 'Jocker5M AI')
        elif svc_code == "JOCKER15M":
            en, rem_attr, tgt_attr, pen_attr, q_ref, label_ar = (
                self.jocker_win_limit_enabled, "jocker_win_remaining", "jocker_win_target_total", "jocker_loss_penalty", self.jocker_pending_queue, "Jocker15M"
            )
        elif svc_code == "JOCKER1M_1M":
            en, rem_attr, tgt_attr, pen_attr, q_ref, label_ar = (
                self.jocker1m_win_limit_enabled, "jocker1m_win_remaining", "jocker1m_win_target_total", "jocker1m_loss_penalty", self.jocker1m_pending_queue, "Jocker1M"
            )
        else:
            return

        if not en:
            return

        cur_rem = int(getattr(self, rem_attr, 0))
        pen_val = int(getattr(self, pen_attr, 3))

        if is_win:
            cur_rem = max(0, cur_rem - 1)
            setattr(self, rem_attr, cur_rem)
            self._save_bot_state()
            log("SVC_WIN_GOAL", f"🎯 ربح صفقة [{label_ar}] -> المتبقي للهدف: {cur_rem}")
            if cur_rem <= 0:
                self.svc_enabled[svc_code] = False
                acc = self.get_active_account()
                acc.setdefault("cfg", {}).setdefault("services", {})[svc_code] = False
                q_ref.clear()
                self.refresh_mode_state()
                self._save_accounts_storage()
                self._save_bot_state()
                log("SVC_WIN_GOAL_DONE", f"✅ تم تحقيق حد الصفقات الرابحة لـ [{label_ar}] — إيقاف الخدمة تلقائيًا.")
                asyncio.create_task(self.send_admin(
                    f"🎯 <b>تم تحقيق حد الصفقات الرابحة لخدمة {label_ar} بنجاح ✅</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"🏆 تم الوصول إلى <b>0</b> صفقات متبقية، وتم <b>إيقاف خدمة {label_ar}</b> تلقائيًا. يكفي إلى هنا؛ خذ استراحة.",
                    self.build_main_keyboard()
                ))
        else:
            cur_rem = cur_rem + pen_val
            setattr(self, rem_attr, cur_rem)
            self._save_bot_state()
            log("SVC_WIN_GOAL", f"⚠️ خسارة صفقة [{label_ar}] -> تمت إضافة +{pen_val} صفقات، المتبقي الآن: {cur_rem}")
            asyncio.create_task(self.send_admin(
                f"⚠️ <b>خسارة صفقة {label_ar} — تمت إضافة +{pen_val} صفقات للهدف</b>\n"
                f"📉 العدد المتبقي الآن لتحقيق الهدف: <b>{cur_rem}</b> صفقات رابحة."
            ))

    async def supervise_precision_entry(self):
        while True:
            try:
                await self.precision_entry_watcher()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.is_running = False
                self.full_reset_to_scanning("إيقاف احترازي بسبب خطأ في محرك الدخول")
                self.jocker1m_pending_queue.clear()
                self.jocker_pending_queue.clear()
                self.jocker5m_pending_queue.clear()
                self.jocker5ai_pending_queue.clear()
                log("ENTRY_FATAL", f"{type(exc).__name__}؛ أُوقف التداول للمراجعة")
                try:
                    await self.send_admin("🛑 توقفت حلقة الدخول بسبب خطأ داخلي. راجع سجل المنصة قبل إعادة بدء التداول.")
                except Exception:
                    pass
                await asyncio.sleep(1)

    async def precision_entry_watcher(self):
        while True:
            if not self.is_running and time.monotonic() >= self._future_next_prune:
                self._future_next_prune = time.monotonic() + 1
                now_ep = time.time()
                self.future_pending_queue[:] = [q for q in self.future_pending_queue if q['entry_epoch_utc'] > now_ep]
            if not self.is_running or (not self.locked_candidates and not self.active_trades and not self.sig_pending_queue and not self.pulse_pending_signal and not self.future_pending_queue and not self.jocker1m_pending_queue and not self.jocker_pending_queue and not self.jocker5m_pending_queue and not self.jocker5ai_pending_queue and not self.exploit_pending_queue):
                await asyncio.sleep(0.02)
                continue

            if self.check_and_enforce_limits():
                await asyncio.sleep(0.02)
                continue

            now_utc = time.time()
            server_now = self.get_server_now()

            deadlines = []
            if self.active_trades:
                deadlines.append(min(t["close_ts"] + (2.0 if t.get("source") == "EXPLOITS" else -self.entry_lead_seconds) - server_now for t in self.active_trades))
            if self.locked_candidates and self.svc_enabled.get("CHESS", False):
                earliest_minute = min(c["target_minute"] for c in self.locked_candidates)
                deadlines.append((earliest_minute + 60.0 + SERVER_CLOCK_OFFSET - self.entry_lead_seconds) - server_now)
            if self.sig_pending_queue and self.svc_enabled.get("SIGNALS", False):
                earliest_sig = min(s["entry_epoch_utc"] + SIGNAL_ENTRY_OFFSET for s in self.sig_pending_queue)
                deadlines.append(earliest_sig - now_utc)
            if self.future_pending_queue and self.svc_enabled.get("FUTURE", False):
                earliest_fut = min(f["entry_epoch_utc"] + self.future_entry_delay for f in self.future_pending_queue)
                deadlines.append(earliest_fut - now_utc)
            if self.jocker1m_pending_queue and self.svc_enabled.get("JOCKER1M_1M"):
                deadlines.append(min(min(max(j["entry_epoch_utc"] + self.jocker1m_entry_delay, j.get("_next_attempt", 0)),
                                         j["entry_epoch_utc"] + self.JOKER1M_LATE_WINDOW + .01) for j in self.jocker1m_pending_queue) - now_utc)
            if self.jocker_pending_queue and self.svc_enabled.get("JOCKER15M"):
                deadlines.append(min(j["entry_epoch_utc"] for j in self.jocker_pending_queue) + self.jocker_entry_delay - now_utc)
            if self.svc_enabled.get('JOCKER5M') and self.jocker5m_pending_queue:
                deadlines.append(min(min(max(j['entry_epoch_utc'] + self.jocker5m_entry_delay, j.get('_next_attempt', 0)), j['entry_epoch_utc'] + 10.01) for j in self.jocker5m_pending_queue) - now_utc)
            if self.svc_enabled.get('JOCKER5M_AI') and self.jocker5ai_pending_queue:
                deadlines.append(min(min(max(j['entry_epoch_utc'] + self.jocker5ai_entry_delay, j.get('_next_attempt', 0)), j['entry_epoch_utc'] + 10.01) for j in self.jocker5ai_pending_queue) - now_utc)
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

            if self.svc_enabled.get('JOCKER5M'):
                for item in self.jocker5m_pending_queue[:]:
                    if not self.is_running:
                        break
                    now = time.time()
                    epoch = item['entry_epoch_utc']
                    if now - epoch > 10:
                        self.jocker5m_pending_queue.remove(item)
                        self.enqueue_signal_reply(item['signal_uid'], '⚠️ انقضت نافذة دخول 5M.')
                        continue
                    if now < max(epoch + self.jocker5m_entry_delay, item.get('_next_attempt', 0)):
                        continue
                    if not self.ws or not self.authenticated or self._connection_auth_frame != self.auth_frame:
                        item['_next_attempt'] = now + .1
                        continue
                    self.jocker5m_pending_queue.remove(item)
                    if item['po_symbol'] != 'EURUSD' or (self.open_assets and 'EURUSD' not in self.open_assets):
                        self.enqueue_signal_reply(item['signal_uid'], '⚠️ EURUSD في السوق العادي غير متاح؛ لا تحويل إلى OTC.')
                        continue
                    await self.open_trade('EURUSD', item['direction'], 0, 0, 0, item['signal_uid'], trade_source='JOCKER5M', duration_sec=300)

            if self.svc_enabled.get('JOCKER5M_AI'):
                for item in self.jocker5ai_pending_queue[:]:
                    if not self.is_running:
                        break
                    now = time.time()
                    epoch = item['entry_epoch_utc']
                    if now - epoch > 10:
                        self.jocker5ai_pending_queue.remove(item)
                        self.enqueue_signal_reply(item['signal_uid'], '⚠️ انقضت نافذة دخول 5M.')
                        continue
                    if now < max(epoch + self.jocker5ai_entry_delay, item.get('_next_attempt', 0)):
                        continue
                    if not self.ws or not self.authenticated or self._connection_auth_frame != self.auth_frame:
                        item['_next_attempt'] = now + .1
                        continue
                    self.jocker5ai_pending_queue.remove(item)
                    if self.open_assets and item['po_symbol'] not in self.open_assets:
                        self.enqueue_signal_reply(item['signal_uid'], '⚠️ الزوج المحدد في إشارة 5M AI غير متاح؛ لن يُستبدل.')
                        continue
                    await self.open_trade(item['po_symbol'], item['direction'], 0, 0, 0, item['signal_uid'], trade_source='JOCKER5M_AI', duration_sec=300)

            if self.jocker1m_pending_queue and self.svc_enabled.get('JOCKER1M_1M'):
                for item in self.jocker1m_pending_queue[:]:
                    now = time.time()
                    epoch = item['entry_epoch_utc']
                    uid = item.get('signal_uid')
                    if now - epoch > self.JOKER1M_LATE_WINDOW:
                        self.jocker1m_pending_queue.remove(item)
                        log('JOKER1M_LATE', f"{item['po_symbol']} | تأخر {now - epoch:.1f} ث")
                        self.enqueue_signal_reply(uid, '⚠️ لم يُرسل أمر 1M: انتهت نافذة الدخول.')
                        continue
                    if now < epoch + self.jocker1m_entry_delay or now < item.get('_next_attempt', 0):
                        continue
                    if not self.ws or not self.authenticated or self._connection_auth_frame != self.auth_frame:
                        item['_next_attempt'] = now + 0.1
                        continue
                    asset = item['po_symbol']
                    if self.open_assets and asset not in self.open_assets:
                        self.jocker1m_pending_queue.remove(item)
                        self.enqueue_signal_reply(uid, '⚠️ لم يُرسل أمر 1M: السوق المحدد في الإشارة غير متاح.')
                        continue
                    self.jocker1m_pending_queue.remove(item)
                    await self.open_trade(asset, item['direction'], 0, 0, 0, uid,
                                          trade_source='JOCKER1M_1M', duration_sec=60)

            # ========================================================
            # 1) فحص الصفقات النشطة التي حان إغلاقها الآن (للشطرنج وقناة الإشارات)
            # ========================================================
            if self.active_trades:
                due_trades = [t for t in self.active_trades if (t["close_ts"] - server_now) <= (-2.0 if t.get("source") == "EXPLOITS" else self.entry_lead_seconds)]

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

                    if t_source == 'EXPLOITS':
                        self._manual_close_card(trade)
                        self._manual_schedule_panel_refresh()
                        continue
                    if not trade.get("order_confirmed") or not trade.get("price_confirmed"):
                        log("ORDER_UNCONFIRMED", f"{t_source} | {asset}: لا تأكيد مطابق؛ لا إعادة ولا تدبيل")
                        self.enqueue_signal_reply(sig_uid, "⚠️ تعذّر التحقق من الأمر أو سعر فتحه. راجع سجل المنصة؛ لم تُرسل تدبيلة.")
                        continue
                    result = self.evaluate_trade_result(trade)
                    if result == "UNKNOWN":
                        self.enqueue_signal_reply(sig_uid, "⚠️ لا توجد بيانات كافية لتقدير النتيجة؛ لم تُرسل تدبيلة.")
                        continue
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
                        if t_source in ("FUTURE", "JOCKER5M", "JOCKER5M_AI", "JOCKER15M", "JOCKER1M_1M"):
                            self._handle_service_win_goal_step(t_source, is_win=True)
                        win_msg = (
                            f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
                            f"┃ 🏛 <code>{sig_sym}</code>\n"
                            f"┃ 🏆 <b>WIN{sup_num} (تقديري)</b>\n"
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

                    # معالجة خسارة وتدبيل صفقات قناة الإشارات (SIGNALS) أو القنص السريع (PULSE) أو الإشارات المستقبلية (FUTURE)
                    if t_source in ("SIGNALS", "PULSE", "FUTURE", "JOCKER5M", "JOCKER5M_AI", "JOCKER15M", "JOCKER1M_1M", "EXPLOITS"):
                        next_g_idx = g_idx + 1
                        if next_g_idx < len(ladder) and self.is_running and self.svc_enabled.get(t_source, True):
                            mtg_start_min = (int(server_now // 60) * 60) if t_dur > 60 else next_minute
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
                            if t_source in ("FUTURE", "JOCKER5M", "JOCKER5M_AI", "JOCKER15M", "JOCKER1M_1M"):
                                self._handle_service_win_goal_step(t_source, is_win=False)
                            loss_msg = (
                                f"╭━━━[ 🛡 عبود تريدينج ]━╮\n"
                                f"┃ 🏛 <code>{sig_sym}</code>\n"
                                f"┃ ❌ <b>LOSS (تقديري)</b>\n"
                                f"╰━━━━━━━━━━━━━━━╯"
                            )
                            self.enqueue_signal_reply(sig_uid, loss_msg)
                            if self.boost_enabled and not self.in_boost_recovery:
                                self.in_boost_recovery = True
                                self.boost_wins_done = 0
                                if self.peak_balance is None and self.account_balance is not None:
                                    self.peak_balance = float(self.account_balance)
                                if t_source == "PULSE":
                                    orig_b = self.pulse_base_amount
                                elif t_source == "FUTURE":
                                    orig_b = self.future_base_amount
                                elif t_source == "JOCKER15M":
                                    orig_b = self.jocker_base_amount
                                elif t_source == "EXPLOITS":
                                    orig_b = self.exploit_base_amount
                                else:
                                    orig_b = self.sig_base_amount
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
                            f"┃ ❌ <b>LOSS (تقديري)</b>\n"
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
                            f"┃ ❌ <b>LOSS (تقديري)</b>\n"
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
            # 2) فحص ودخول إشارات القناة الخارجية في بداية الشمعة المحددة بالملي ثانية
            # ========================================================
            if self.sig_pending_queue and self.is_running and self.svc_enabled.get("SIGNALS", False):
                due_sigs = [s for s in self.sig_pending_queue if now_utc >= (s["entry_epoch_utc"] + SIGNAL_ENTRY_OFFSET)]
                for sig_item in due_sigs:
                    if sig_item in self.sig_pending_queue:
                        self.sig_pending_queue.remove(sig_item)
                    if not self.is_running or self.check_and_enforce_limits():
                        break
                    if (now_utc - sig_item["entry_epoch_utc"]) > 3.0:
                        log("SIG_LATE", f"تجاهل إشارة متأخرة: {sig_item['asset']} (تأخر {now_utc - sig_item['entry_epoch_utc']:.2f}ث)")
                        continue

                    asset = self.resolve_signal_asset(sig_item["base_code"], sig_item["asset"].endswith("_otc"))
                    exact_candle_start = (int(sig_item["entry_epoch_utc"] // 60) * 60) + int(round(self.server_hour_shift))
                    await self.open_trade(
                        asset,
                        sig_item["direction"],
                        g_idx=0,
                        p_idx=0,
                        trade_minute=exact_candle_start,
                        signal_uid=sig_item.get("signal_uid"),
                        cycle_base=self.get_current_entry_base(source="SIGNALS"),
                        trade_source="SIGNALS"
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
                    if self.future_win_limit_enabled and self.future_win_remaining <= 0:
                        self.svc_enabled["FUTURE"] = False
                        self.future_pending_queue.clear()
                        self.refresh_mode_state()
                        break
                    if (time.time() - f_item["entry_epoch_utc"]) > 8.0:
                        log("FUTURE_LATE", f"تجاهل إشارة مستقبلية متأخرة: {f_item['po_symbol']} ({f_item['entry_time_utc3_str']})")
                        continue

                    asset = f_item["po_symbol"]  # Never switch a real-market signal to OTC (or vice versa).
                    if self.open_assets and asset not in self.open_assets:
                        log('FUTURE_MARKET_SKIP', f'{asset}: السوق المحدد غير متاح')
                        self.enqueue_signal_reply(f_item.get('signal_uid'), '⚠️ لم يُرسل الأمر: السوق المحدد غير متاح.')
                        continue
                    sig_sym_clean = self.format_signal_symbol(asset)
                    posted_uid = f_item.get('signal_uid')
                    exact_candle_start = int(f_item["entry_epoch_utc"] + round(self.server_hour_shift))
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
            # 2.9) تنفيذ إشارات قناة Jocker15M (السوق الحقيقي EURUSD فقط — منع OTC وإبلاغ أخطاء المنصة)
            # ========================================================
            if self.jocker_pending_queue and self.is_running and self.svc_enabled.get("JOCKER15M", False):
                due_jockers = [j for j in self.jocker_pending_queue if time.time() >= (j["entry_epoch_utc"] + self.jocker_entry_delay)]
                for j_item in due_jockers:
                    if not self.is_running or self.check_and_enforce_limits():
                        break
                    expired = time.time() - j_item['entry_epoch_utc'] > 10.0
                    if not expired and (not self.ws or not self.authenticated or self._connection_auth_frame != self.auth_frame):
                        continue
                    self.jocker_pending_queue.remove(j_item)
                    if expired:
                        log("JOCKER_LATE", f"تجاهل إشارة Jocker15M متأخرة: {j_item['entry_time_utc3_str']}")
                        self.enqueue_signal_reply(j_item.get("signal_uid"), "⚠️ لم يُرسل أمر 15M: فات وقت الدخول.")
                        continue

                    real_15m = j_item["base_code"] or "EURUSD"
                    if "_OTC" in real_15m.upper() or j_item.get("is_otc"):
                        err_15m = f"⚠️ خطأ 15M: تم رفض الدخول في <code>{real_15m}</code> لأن خدمة 15M مخصصة للسوق الحقيقي فقط وليس OTC."
                        self.enqueue_signal_reply(j_item.get('signal_uid'), err_15m)
                        asyncio.create_task(self.send_admin(err_15m))
                        continue

                    if self.open_assets and real_15m not in self.open_assets:
                        err_15m = f"⚠️ خطأ 15M: السوق الحقيقي للزوج <code>{real_15m}</code> مغلق حاليًا (لن يتم الدخول في OTC)."
                        self.enqueue_signal_reply(j_item.get("signal_uid"), err_15m)
                        asyncio.create_task(self.send_admin(err_15m))
                        continue

                    sig_sym_clean = self.format_signal_symbol(real_15m)
                    dir_line = "┃ 🔴 <b>PUT DOWN 📉</b>" if j_item["direction"] == "put" else "┃ 🟢 <b>CALL UP 📈</b>"
                    j_card = (
                        "╭━━━[ 🛡 عبود تريدينج ]━╮\n"
                        "┃ 🃏 <b>Jocker15M (15M • حقيقي)</b>\n"
                        f"┃ 🏛 <code>{sig_sym_clean}</code>\n"
                        f"┃ ⏰ Entry  <code>{j_item['entry_time_utc3_str']}</code> [UTC+3]\n"
                        "┃ ⏱ Expiry  M15\n"
                        f"{dir_line}\n"
                        "╰━━━━━━━━━━━━━━━╯"
                    )
                    posted_uid = j_item['signal_uid']
                    exact_candle_start = int(j_item["entry_epoch_utc"] + round(self.server_hour_shift))
                    log("JOCKER_EXEC", f"🃏 تنفيذ إشارة Jocker15M على {sig_sym_clean} الساعة {j_item['entry_time_utc3_str']}")
                    await self.open_trade(
                        real_15m,
                        j_item["direction"],
                        g_idx=0,
                        p_idx=0,
                        trade_minute=exact_candle_start,
                        signal_uid=posted_uid,
                        cycle_base=self.get_current_entry_base(source="JOCKER15M"),
                        trade_source="JOCKER15M",
                        duration_sec=900
                    )
                self.refresh_mode_state()

            # ========================================================
            # 3) فحص الأزواج المجهّزة في قائمة الانتظار (وضع الشطرنج)
            # ========================================================
            if self.locked_candidates and self.is_running and self.svc_enabled.get("CHESS", False):
                if self.check_and_enforce_limits():
                    continue

                earliest_minute = min(c["target_minute"] for c in self.locked_candidates)
                cand_remaining = (earliest_minute + 60.0 + SERVER_CLOCK_OFFSET) - server_now

                if cand_remaining <= self.entry_lead_seconds:
                    due_candidates = [c for c in self.locked_candidates if c["target_minute"] <= earliest_minute]
                    future_candidates = [c for c in self.locked_candidates if c["target_minute"] > earliest_minute]

                    selected_to_enter = []
                    max_to_open = max(0, min(self.max_concurrent_trades - sum(t.get("source") != "EXPLOITS" for t in self.active_trades), self.max_locked_pairs))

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
            await asyncio.sleep(0.001)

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
        if event_name in ("failauth", "errorauth", "unauthorized"):
            self.authenticated = False
            log("AUTH_REJECT", "رفضت المنصة الجلسة؛ تحقّق من صلاحيتها ومن الحساب المختار.")
            return
        if event_name == "successauth":
            if not self.auth_frame or self._connection_auth_frame != self.auth_frame:
                return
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

        if event_name == 'successcloseOrder' and isinstance(data, dict):
            closed = data.get('deals') or [data]
            if not isinstance(closed, list):
                return
            for deal in closed:
                if not isinstance(deal, dict) or deal.get('id') is None:
                    continue
                order_id = str(deal['id'])
                trade = next((t for t in self.active_trades if t.get('source') == 'EXPLOITS' and t.get('broker_order_id') == order_id), None)
                if trade is None:
                    continue
                try:
                    profit = float(deal['profit'])
                    if not math.isfinite(profit):
                        continue
                except (KeyError, TypeError, ValueError):
                    continue
                self.active_trades.remove(trade)
                self._manual_close_card(trade, 'WIN' if profit > 0 else 'LOSS' if profit < 0 else 'UNKNOWN')
                self.refresh_mode_state()
                self._manual_schedule_panel_refresh()
            return

        if event_name == "successopenOrder" and isinstance(data, dict):
            order_id = data.get("id")
            order_key = str(order_id) if order_id is not None else None
            if order_key is not None and order_key in self._seen_order_ids:
                return
            trade = self._match_pending_order(data)
            if trade is None:
                log("ORDER_UNMATCHED", "وصل تأكيد لم يطابق طلبًا واحدًا؛ لم تُعدَّل الصفقات")
                return
            if order_key is not None:
                self._seen_order_ids[order_key] = None
                if len(self._seen_order_ids) > 2048:
                    self._seen_order_ids.popitem(last=False)
            trade["order_confirmed"] = True
            try:
                price = float(data.get("openPrice"))
                if math.isfinite(price) and price > 0:
                    trade.update(entry_price=price, price_confirmed=True)
            except (TypeError, ValueError):
                pass
            source, amount = trade["source"], trade["amount"]
            totals = {"SIGNALS": "sig_total_turnover", "PULSE": "pulse_total_turnover", "FUTURE": "future_total_turnover",
                      "JOCKER5M_AI": "jocker5ai_total_turnover", "JOCKER5M": "jocker5m_total_turnover", "JOCKER15M": "jocker_total_turnover", "JOCKER1M_1M": "jocker1m_total_turnover", "EXPLOITS": "exploit_total_turnover"}
            attr = totals.get(source, "total_turnover")
            setattr(self, attr, getattr(self, attr, 0.0) + amount)
            if source != 'EXPLOITS':
                self.current_cycle_spent += amount
            self._save_bot_state()
            if source == 'EXPLOITS':
                trade['broker_order_id'] = order_key
                self._manual_open_card(trade, data)
                self._manual_schedule_panel_refresh()
            elif trade["initial_order"]:
                self.enqueue_signal_reply(trade["signal_uid"], f"✅ <b>المنصة أكّدت الدخول</b> | <code>{html.escape(trade['asset'])}</code>")
            log("ORDER_OK", f"{source} | {trade['asset']} | الطلب {trade['request_id']}")
            return

        if event_name in ("errorOrder", "failopenOrder", "openOrderError") and isinstance(data, dict):
            trade = self._match_pending_order(data)
            if trade is not None:
                self.active_trades.remove(trade)
                self.refresh_mode_state()
            symbol = trade["asset"] if trade else str(data.get("asset") or "")
            code = str(data.get("code") or "")
            safe_code = code if re.fullmatch(r"[A-Za-z0-9_-]{1,32}", code) else "—"
            card = f"❌ <b>رفضت المنصة أمرًا</b> | <code>{html.escape(symbol)}</code> | رمز: <code>{safe_code}</code>"
            if not trade or trade["source"] != "EXPLOITS":
                self.enqueue_signal_reply(trade["signal_uid"] if trade else None, card)
                asyncio.create_task(self.send_admin(card))
            else:
                log('MANUAL_REJECT', f'{symbol} | {safe_code}')
                self._manual_schedule_panel_refresh()
            return

        if event_name == "updateStream":
            if isinstance(data, list):
                locked_assets = {c["asset"] for c in self.locked_candidates}
                active_assets = {t["asset"] for t in self.active_trades}
                for item in data:
                    if isinstance(item, list) and len(item) >= 3:
                        asset, ts, price = str(item[0]), item[1], float(item[2])
                        self.update_candle_from_tick(asset, ts, price)
                        if self.svc_enabled.get("CHESS", False):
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

            if self.svc_enabled.get("JOCKER1M_1M", False):
                j1_pairs = list(dict.fromkeys([j.get("po_symbol") or self.resolve_signal_asset(j["base_code"], j["is_otc"]) for j in self.jocker1m_pending_queue] + [t["asset"] for t in self.active_trades if t.get("source") == "JOCKER1M_1M"]))
                for jp in j1_pairs:
                    if jp:
                        await self.ensure_subscribed(jp)

            # في وضع الإشارات المستقبلية (FUTURE): الاشتراك المسبق في العملات القادمة خلال 3 دقائق والنشطة
            if self.bot_engine_mode == "FUTURE" and not self.svc_enabled.get("CHESS", False):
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

            # في وضع قناة الإشارات (SIGNALS): نكتفي بالاشتراك في العملات المجدولة والنشطة
            if self.bot_engine_mode == "SIGNALS" and not self.svc_enabled.get("CHESS", False):
                target_pairs = list(dict.fromkeys(
                    [s["asset"] for s in self.sig_pending_queue] + [t["asset"] for t in self.active_trades]
                ))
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
            age = None if self._last_bot_poll is None else round(time.monotonic() - self._last_bot_poll)
            return web.json_response({'process': 'alive', 'uptime_seconds': int(time.monotonic() - self._boot_monotonic),
                                      'trading_enabled': self.is_running, 'broker_authenticated': self.authenticated,
                                      'telethon_connected': self.telethon_connected, 'bot_poll_age_seconds': age})

        app = web.Application()
        app.router.add_get("/", health_handler)
        app.router.add_get("/health", health_handler)

        runner = web.AppRunner(app)
        await runner.setup()
        port = int(os.getenv("PORT", "10000"))
        site = web.TCPSite(runner, "0.0.0.0", port)
        await site.start()
        log("WEB", f"تم تشغيل خادم المراقبة على المنفذ {port} ✅")

    @staticmethod
    def _normalize_chat_id_key(raw_cid: str) -> str:
        s = str(raw_cid or "").strip()
        if s.startswith('-100'):
            return s[4:]
        if s.startswith("-"):
            return s[1:]
        return s

    def _ingest_joker_post(self, text, chat_id, username, message_id, posted_at=None):
        if self._is_output_channel(chat_id) or posted_at is None:
            return
        try:
            posted = posted_at.timestamp() if isinstance(posted_at, datetime) else float(posted_at)
        except (ValueError, TypeError, OverflowError):
            return
        # Telegram timestamps have second precision. Never scan source history or replay earlier posts.
        now = datetime.now(TZ_UTC3)
        if not math.floor(self._joker_listener_since) <= posted <= now.timestamp() + 5:
            return
        text = unicodedata.normalize('NFKC', text or '').translate(dict.fromkeys(map(ord, '\u200b\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\ufeff')))
        cid = self._normalize_chat_id_key(chat_id)
        for source, attr in self.JOKER_SOURCES.items():
            target = getattr(self, attr)
            if not self._source_channel_matches(target, chat_id, username) or message_id is None:
                continue
            key = (source, cid, message_id)
            if key in self._joker_accepted:
                continue
            item = self._parse_joker_card(source, text, datetime.fromtimestamp(posted, self._joker_clock(source)))
            if not item:
                log('JOKER_PARSE_SKIP', f'{source} | #{message_id}')
                continue
            self._joker_accepted[key] = None
            if len(self._joker_accepted) > 4096:
                self._joker_accepted.popitem(last=False)
            status = self._route_joker_item(source, item)
            self._joker_status[source] = f'#{message_id} · {status}'
            log('JOKER_INTAKE', f'{source} | {self._joker_status[source]}')

    def _route_joker_item(self, source, item):
        note = self._joker_relay_block(source, item)
        key = (source, item['po_symbol'], int(item['entry_epoch_utc']))
        previous = self._joker_slots.get(key)
        if previous:
            direction, uid, scheduled = previous
            if direction != item['direction']:
                return 'إشارة متعارضة لنفس الموعد؛ لم يُضف أمر آخر.'
            if scheduled:
                ready = any(q.get('signal_uid') == uid for q in self._joker_queue(source))
                return '✅ مجدولة بالفعل وجاهزة عند موعدها.' if ready else 'سبق اعتماد هذه الإشارة؛ لم تُضف مرة أخرى.'
            if note:
                return 'سبق نشر الإشارة دون جدولة: ' + note
        else:
            shown = datetime.fromtimestamp(item['entry_epoch_utc'], TZ_UTC3).strftime('%H:%M:%S')
            title = 'Joker 5M AI' if source == 'JOCKER5M_AI' else f"Joker {item['duration_label']}"
            card = (f"🃏 <b>{title}</b>\n🏛 <code>{html.escape(item['po_symbol'])}</code>\n"
                    f"⏰ <code>{shown}</code> [UTC+3]\n🎯 {item['direction'].upper()}\n"
                    + ('للنشر فقط: ' + note if note else '🕒 مجدولة لوقت الإشارة.'))
            uid = self.enqueue_new_signal(card, source=source)
        self._joker_slots[key] = (item['direction'], uid, not note)
        if len(self._joker_slots) > 8192:
            self._joker_slots.popitem(last=False)
        if note:
            return 'للنشر فقط: ' + note
        item['entry_time_utc3_str'] = datetime.fromtimestamp(item['entry_epoch_utc'], TZ_UTC3).strftime('%H:%M:%S')
        item['signal_uid'] = uid
        queue = self._joker_queue(source)
        queue.append(item)
        queue.sort(key=lambda x:x['entry_epoch_utc'])
        self.refresh_mode_state()
        if previous:
            self.enqueue_signal_reply(uid, '✅ جُدولت الآن لوقت الإشارة.')
        return '✅ مجدولة وجاهزة للدخول ' + item['entry_time_utc3_str'] + ' [UTC+3]'

    def _joker_queue(self, source):
        return {'JOCKER1M_1M': self.jocker1m_pending_queue, 'JOCKER15M': self.jocker_pending_queue,
                'JOCKER5M': self.jocker5m_pending_queue, 'JOCKER5M_AI': self.jocker5ai_pending_queue}[source]

    def _joker_clock(self, source):
        name = {'JOCKER1M_1M':'JOCKER1M', 'JOCKER15M':'JOCKER15M', 'JOCKER5M':'JOCKER5M', 'JOCKER5M_AI':'JOCKER5M_AI'}[source]
        # AI cards are four hours behind the bot's UTC+3 display clock.
        # Convert from the source clock once, before both scheduling and display.
        default_offset = '-1' if source == 'JOCKER5M_AI' else '3'
        fallback = timezone(timedelta(hours=int(default_offset)))
        try:
            return timezone(timedelta(hours=float(os.getenv(name + '_SOURCE_UTC_OFFSET', default_offset))))
        except (ValueError, OverflowError):
            return fallback

    async def _five_action(self, svc, action):
        p = self.FIVE_SERVICES[svc]
        if action == 'queue':
            lines = [f"{x['entry_time_utc3_str']} · {x['po_symbol']} · {x['direction'].upper()} · 5M" for x in self._joker_queue(svc)[:30]]
            await self.send_admin('📋 المجدولة [UTC+3]\n' + ('\n'.join(lines) or 'لا توجد صفقات مجدولة.'))
        elif action == 'toggle':
            enabled = not getattr(self,p+'win_limit_enabled')
            setattr(self,p+'win_limit_enabled',enabled)
            if enabled and not getattr(self,p+'win_remaining'):
                setattr(self,p+'win_remaining',getattr(self,p+'win_target_total'))
            self._save_bot_state()
            await self.send_admin('تم تحديث هدف الربح.',self.build_main_keyboard('service'))
        else:
            prompts = {'amount':'أرسل المبلغ الأساسي.', 'steps':'أرسل عدد التدبيلات (0–10).',
                       'mult':'أرسل المضاعف (0.5–10).', 'delay':'أرسل التأخير بالثواني (0–5).',
                       'goal':'أرسل الهدف وعدد الوحدات المضافة بعد الخسارة، مثل: 4 3',
                       'period':'أرسل تاريخي البداية والنهاية مفصولين بمسافة، مثل: 01/12/2026 07/12/2026'}
            if action in prompts:
                self.awaiting_input = f'FIVE:{svc}:{action}'
                await self.send_admin(prompts[action])

    async def _set_five(self, text):
        _, svc, mode = self.awaiting_input.split(':',2)
        p = self.FIVE_SERVICES[svc]
        try:
            if mode == 'period':
                start, end = text.split()
                if not self._parse_dmy_date(start) or not self._parse_dmy_date(end):
                    raise ValueError
                self.awaiting_input = None
                async def report():
                    try:
                        output = await asyncio.wait_for(self.analyze_jocker15m_channel_period(start, end, source=svc), 45)
                    except asyncio.TimeoutError:
                        output = 'انتهت مهلة تحليل السجل. جرّب فترة أقصر.'
                    await self.send_admin(output)
                asyncio.create_task(report())
                return
            values = tuple(map(float,text.split()))
            if not all(map(math.isfinite,values)):
                raise ValueError
            if mode == 'goal':
                goal, penalty = values
                if not (goal.is_integer() and penalty.is_integer() and 1 <= goal <= 100 and 0 <= penalty <= 20):
                    raise ValueError
                for key,value in (('win_target_total',int(goal)),('win_remaining',int(goal)),('loss_penalty',int(penalty))):
                    setattr(self,p+key,value)
            else:
                val, = values
                key, low, high, bucket = {'amount':('base_amount',1,1e8,'base_amounts'), 'steps':('mtg_steps',0,10,'mtg_steps'),
                    'mult':('mtg_multiplier',.5,10,'mtg_mult'), 'delay':('entry_delay',0,5,None)}[mode]
                if not low <= val <= high or (mode == 'steps' and not val.is_integer()):
                    raise ValueError
                val = int(val) if mode == 'steps' else val
                setattr(self,p+key,val)
                if bucket:
                    self.get_active_account()['cfg'][bucket][svc] = val
                    self._save_accounts_storage()
        except ValueError:
            await self.send_admin('قيم غير صالحة. أعد الإدخال أو أرسل /cancel.')
            return
        self.awaiting_input = None
        self._save_bot_state()
        await self.send_admin('تم حفظ الإعدادات.', self.build_main_keyboard('service'))

    async def _paste_joker(self, source, text):
        now = datetime.now(self._joker_clock(source))
        item = self._parse_joker_card(source, text, now)
        if not item or item['entry_epoch_utc'] <= time.time():
            await self.send_admin('البطاقة غير مطابقة للفريم أو أن وقت الدخول قد حلّ بالفعل. أرسل بطاقة جديدة قبل موعدها.')
            return
        reason = self._joker_relay_block(source, item)
        if reason:
            await self.send_admin('لم تُجدول: ' + reason)
            return
        status = self._route_joker_item(source, item)
        self.awaiting_input = None
        await self.send_admin(html.escape(status), self.build_main_keyboard('service'))

    @staticmethod
    def _parse_joker_card(source, text, reference):
        text = unicodedata.normalize('NFKC', text).translate(dict.fromkeys(map(ord, '\u200b\u200e\u200f\ufeff')))
        if source == 'JOCKER5M_AI':
            return parse_jocker5ai_signal(text, reference)
        if source == 'JOCKER5M':
            return parse_jocker5m_signal(text, reference)
        return (parse_jocker1m_signal if source == 'JOCKER1M_1M' else parse_jocker15m_signal)(text, reference)

    def _joker_relay_block(self, source, item):
        delta = item['entry_epoch_utc'] - time.time()
        window = self.JOKER1M_LATE_WINDOW if source == 'JOCKER1M_1M' else 10
        if not -window <= delta <= 6 * 3600:
            return 'وقت الإشارة خارج نافذة الدخول.'
        if source == 'JOCKER5M' and (item['po_symbol'] != 'EURUSD' or item['duration_sec'] != 300):
            return '5M مخصص لـ EURUSD العادي ومدة 300 ثانية.'
        if source == 'JOCKER15M' and item['is_otc']:
            return 'تنفيذ 15M مخصص للسوق العادي.'
        if not self.svc_enabled.get(source, False):
            return 'تنفيذ الخدمة متوقف.'
        if not self.is_running:
            return 'التداول متوقف.'
        return None

    async def _refresh_service_channel_name(self, client, svc_key: str, raw_chat_id: str):
        if not client or not raw_chat_id:
            return
        try:
            s_cid = raw_chat_id.strip()
            if s_cid.lstrip("-").isdigit():
                clean_num = s_cid.replace("-100", "").lstrip("-")
                entity = await client.get_entity(int(f"-100{clean_num}"))
            else:
                entity = await client.get_entity(s_cid.lstrip("@"))
            title = (getattr(entity, "title", None) or getattr(entity, "username", None) or "").strip()
            if title:
                self.svc_channel_names[svc_key] = title
                self._save_bot_state()
        except Exception:
            pass

    async def telethon_channel_listener_loop(self):
        if not TELETHON_AVAILABLE:
            log("TELETHON_WARN", "مكتبة telethon غير مثبتة في البيئة.")
            return
        if not (TG_API_ID and TG_API_HASH and TG_SESSION_STRING):
            log("TELETHON_INFO", "متغيرات TG_API_ID / TG_API_HASH / TG_SESSION_STRING غير مضافة — سيعمل البوت بالبوت العادي فقط.")
            return

        while True:
            client = None
            future_history_task = None
            joker_reconcile_task = None
            try:
                api_id_int = int(TG_API_ID)
                client = TelegramClient(StringSession(TG_SESSION_STRING), api_id_int, TG_API_HASH)
                await asyncio.wait_for(client.connect(), 12)
                if not await asyncio.wait_for(client.is_user_authorized(), 10):
                    log("TELETHON_ERR", "❌ كود الجلسة TG_SESSION_STRING غير صالح أو منتهي الصلاحية.")
                    self.telethon_connected = False
                    await asyncio.sleep(60)
                    continue

                self.telethon_connected = True
                log('TELETHON', 'مستمع Telethon متصل')

                @client.on(events.NewMessage())
                @client.on(events.MessageEdited())
                async def on_any_new_msg(event):
                    try:
                        txt = (event.raw_text or "").strip()
                        if not txt:
                            return
                        # Route known numeric channels before any network-dependent metadata lookup.
                        if not event.is_channel or self._is_output_channel(event.chat_id):
                            return
                        self._ingest_joker_post(txt, event.chat_id, None, event.id, event.message.date)
                        chat = event.chat
                        if chat is None:
                            chat = await asyncio.wait_for(event.get_chat(), 4)
                        cid = str(getattr(chat, "id", None) or event.chat_id or "")
                        uname = str(getattr(chat, "username", "") or "").strip().lstrip("@").lower()
                        ch_title = (getattr(chat, "title", None) or getattr(chat, "username", None) or "").strip()

                        posted_at = event.message.date
                        if event.is_channel and getattr(chat, 'broadcast', False):
                            self._ingest_future_post(txt, cid, uname, posted_at)
                        self._ingest_joker_post(txt, cid, uname, event.id, posted_at)
                        target_id = self.sig_source_chat_id.strip().replace("-100", "")
                        clean_cid = self._normalize_chat_id_key(cid)
                        target_user = self.sig_source_username.strip().lstrip("@").lower()

                        is_match = False
                        if target_id and clean_cid == target_id:
                            is_match = True
                        elif target_user and uname and uname == target_user:
                            is_match = True

                        if is_match:
                            if ch_title and self.svc_channel_names.get("SIGNALS") != ch_title:
                                self.svc_channel_names["SIGNALS"] = ch_title
                                self._save_bot_state()
                        if is_match and self.svc_enabled.get("SIGNALS", False):
                            ukey = f"ch_{clean_cid}_{event.id}"
                            await self.process_incoming_external_signal(txt, ukey)

                    except Exception as ev_err:
                        log("TELETHON_MSG_ERR", f"خطأ أثناء قراءة رسالة Telethon: {ev_err}")

                self._future_history_refresh.set()
                future_history_task = asyncio.create_task(self._future_history_worker(client))
                joker_reconcile_task = asyncio.create_task(self._joker_reconcile(client))
                await self._telethon_watch(client)
            except Exception as e:
                self.telethon_connected = False
                log('TELETHON_ERR', f'اتصال المستمع انقطع أو صمت ({type(e).__name__})؛ إعادة الاتصال')
            finally:
                self.telethon_connected = False
                if joker_reconcile_task:
                    joker_reconcile_task.cancel()
                    await asyncio.gather(joker_reconcile_task, return_exceptions=True)
                if future_history_task:
                    future_history_task.cancel()
                    await asyncio.gather(future_history_task, return_exceptions=True)
                if client:
                    try:
                        await asyncio.wait_for(client.disconnect(), 5)
                    except Exception:
                        pass
            await asyncio.sleep(3)

    async def _joker_reconcile(self, client):
        # Reconcile recent posts alongside live events, never replay posts from before this process.
        async def recent(source, target):
            if not target:
                return
            ref = int('-100' + self._normalize_chat_id_key(target)) if target.lstrip('-').isdigit() else target.lstrip('@')
            entity = await client.get_input_entity(ref)
            cid = getattr(entity, 'channel_id', None)
            if cid is None or self._is_output_channel(cid):
                return
            messages = await client.get_messages(entity, limit=12)
            if target != getattr(self, self.JOKER_SOURCES[source]):
                return
            floor = max(math.floor(self._joker_listener_since), time.time() - 120)
            for msg in reversed(messages):
                if msg.date and msg.date.timestamp() >= floor and msg.raw_text:
                    self._ingest_joker_post(msg.raw_text, cid, target if not target.lstrip('-').isdigit() else None, msg.id, msg.date)
        while True:
            for source, attr in self.JOKER_SOURCES.items():
                try:
                    await asyncio.wait_for(recent(source, getattr(self, attr)), 5)
                except Exception as exc:
                    log('JOKER_RECONCILE', f'{source}: {type(exc).__name__}')
            await asyncio.sleep(15)

    async def _telethon_watch(self, client):
        task = asyncio.create_task(client.run_until_disconnected())
        try:
            while True:
                done, _ = await asyncio.wait({task}, timeout=20)
                if done:
                    return task.result()
                await asyncio.wait_for(client(tg_functions.PingRequest(ping_id=secrets.randbits(63))), 8)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    # ==========================================
    # محرك القنص السريع المدمج (PULSE ENGINE — M1 Quick Sniper)
    # ==========================================
    async def future_three_daily_watcher_loop(self):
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

                if len(seen_cats) == 3 and self.output_channels.get("FUTURE"):
                    self.future_last_auto_digest_date = today_str
                    digest_body = "\n\n━━━━━━━━━━━━━━━\n\n".join(reversed(collected))
                    await self.send_channel(
                        f"🗓️ <b>إشارات المستقبلية اليومية (السوق المفتوح)</b>\n"
                        f"📅 <code>{now_utc3.strftime('%d/%m/%Y')}</code> [UTC+3]\n\n"
                        f"{digest_body}", source="FUTURE"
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

    async def _market_messages(self, ws, auth_timeout=15, idle_timeout=40):
        deadline = time.monotonic() + auth_timeout
        while True:
            timeout = idle_timeout if self.authenticated else min(idle_timeout, deadline - time.monotonic())
            if timeout <= 0:
                raise TimeoutError('market authentication deadline')
            try:
                yield await asyncio.wait_for(ws.recv(), timeout)
            except asyncio.TimeoutError:
                log('MARKET_TIMEOUT', 'لم تصل بيانات من المنصة ضمن المهلة؛ إعادة الاتصال')
                raise

    async def run(self):
        headers = {
            "Origin": "https://pocketoption.com",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        await self.start_keepalive_web_server()

        connector = aiohttp.TCPConnector(force_close=True)
        async with aiohttp.ClientSession(connector=connector) as http_session:
            self.http_session = http_session
            for source in OUTPUT_CHANNEL_VARS:
                asyncio.create_task(self.channel_sender_worker(source))
            asyncio.create_task(self.telegram_polling_loop())
            asyncio.create_task(self.telethon_channel_listener_loop())
            asyncio.create_task(self.supervise_precision_entry())
            asyncio.create_task(self.daily_midnight_stats_scheduler())
            asyncio.create_task(self.future_three_daily_watcher_loop())

            asyncio.create_task(self.send_admin(self.format_dashboard_text(), self.build_main_keyboard()))

            ws_params = inspect.signature(websockets.connect).parameters
            header_key = "additional_headers" if "additional_headers" in ws_params else "extra_headers"

            while True:
                self.authenticated = False
                self._connection_auth_frame = None
                self.pending_binary_event = None
                if not self.auth_frame:
                    log("AUTH_MISSING", "لا توجد جلسة صالحة للحساب والوضع المختارين.")
                    await asyncio.sleep(10)
                    continue
                self.subscribed_pairs.clear()
                if self.active_trades:
                    self.is_running = False
                    self.full_reset_to_scanning("إيقاف بسبب فقدان الاتصال أثناء وجود أوامر")
                    asyncio.create_task(self.send_admin("⚠️ انقطع الاتصال أثناء وجود أوامر. راجع سجل المنصة قبل إعادة تشغيل التداول."))
                else:
                    self.locked_candidates.clear()
                    self.refresh_mode_state()

                ws_url = self.get_ws_url()
                hb_task = scan_task = None
                try:
                    log("WS", f"جاري الاتصال بسيرفر السوق: {ws_url}")
                    connect_kwargs = {
                        header_key: headers,
                        "ping_interval": 15,
                        "ping_timeout": 10,
                        "open_timeout": 10,
                        "close_timeout": 3
                    }
                    async with websockets.connect(ws_url, **connect_kwargs) as ws:
                        self.ws = ws
                        log("WS", "تم فتح اتصال WebSocket بنجاح...")
                        hb_task = asyncio.create_task(self.keepalive_heartbeat_loop(ws))
                        scan_task = asyncio.create_task(self.scanner_rotation_loop(ws))

                        async for raw_msg in self._market_messages(ws):
                            if isinstance(raw_msg, str):
                                if raw_msg.startswith("0"):
                                    await ws.send("40")
                                elif raw_msg.startswith("40"):
                                    self._connection_auth_frame = self.auth_frame
                                    if not self._connection_auth_frame:
                                        await ws.close()
                                        break
                                    await ws.send(self._connection_auth_frame)
                                elif raw_msg == "2":
                                    await ws.send("3")
                                elif raw_msg.startswith("42"):
                                    try:
                                        parsed = json.loads(raw_msg[2:])
                                        if isinstance(parsed, list) and len(parsed) >= 2:
                                            await self.handle_payload(parsed[0], parsed[1])
                                    except Exception as exc:
                                        log("WS_PAYLOAD_ERR", type(exc).__name__)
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
                                    except Exception as exc:
                                        log("WS_PAYLOAD_ERR", type(exc).__name__)

                        log("WS_CLOSE", f"أغلق السيرفر الاتصال (Code: {ws.close_code})")
                except Exception as e:
                    log("WS_ERROR", f"انقطع الاتصال ({type(e).__name__}) — إعادة الاتصال...")
                finally:
                    self.ws = None
                    self.authenticated = False
                    self._connection_auth_frame = None
                    tasks = [t for t in (hb_task, scan_task) if t is not None]
                    for task in tasks:
                        task.cancel()
                    if tasks:
                        await asyncio.gather(*tasks, return_exceptions=True)

                await asyncio.sleep(1.5)



# ========================================================================
# IND5: read-only signal publisher and paper results. No broker order API.
# ========================================================================
from pathlib import Path as _Ind5Path

_IND5_PRESETS = {'مرن': (9, 21, 14, 20., 0.), 'متوسط': (9, 21, 14, 23., 0.),
                 'صارم': (9, 21, 14, 28., 5.)}
_IND5_RESULTS = {'WIN': '✅ ربح', 'LOSS': '❌ خسارة', 'DRAW': '➖ تعادل', 'UNKNOWN': '⚪ النتيجة غير متاحة'}


def _ind5_ema(values, n):
    acc = sum(values[:n]) / n
    for x in values[n:]:
        acc += 2 / (n + 1) * (x - acc)
    return acc


def _ind5_metrics(rows, fast, slow, n):
    # rows are (open, high, low, close); Wilder smoothing for DMI and ADX.
    closes = [r[3] for r in rows]
    dx, pdi, mdi = [], 0., 0.
    atr = plus = minus = 0.
    for i, (a, b) in enumerate(zip(rows, rows[1:]), 1):
        hi, lo, prev = b[1], b[2], a[3]
        up, down = hi - a[1], a[2] - lo
        tr = max(hi - lo, abs(hi - prev), abs(lo - prev))
        p, m = (up if up > down and up > 0 else 0.), (down if down > up and down > 0 else 0.)
        if i <= n:
            atr, plus, minus = atr + tr, plus + p, minus + m
        else:
            atr, plus, minus = atr - atr/n + tr, plus - plus/n + p, minus - minus/n + m
        if i >= n:
            pdi, mdi = (100*plus/atr, 100*minus/atr) if atr else (0., 0.)
            dx.append(100*abs(pdi-mdi)/(pdi+mdi) if pdi+mdi else 0.)
    adx = sum(dx[:n])/n
    for x in dx[n:]:
        adx += (x-adx)/n
    return _ind5_ema(closes, fast), _ind5_ema(closes, slow), adx, pdi, mdi


class _Indicator5Publisher:
    GRACE = 5
    MIN_SAMPLE = 20
    STREAM_MAX_LAG = 30
    LIVE_BAR_MIN_SPAN = 5
    HISTORY_EVENTS = frozenset({"history", "loadHistoryPeriod", "loadHistoryPeriodFast", "updateHistoryNew", "updateHistoryNewFast"})

    def __init__(self, bot, path=None):
        self.bot = bot
        self.path = _Ind5Path(path or os.getenv('INDICATOR5_STATE_FILE', 'indicator5_state.json'))
        self.cfg = {'enabled': False, 'channel': '', 'mode': 'متوسط', 'fast': 9, 'slow': 21,
                    'period': 14, 'adx': 23., 'gap': 0., 'retry': True}
        self.stats, self.active, self.outbox = {}, None, []
        try:
            state = json.loads(self.path.read_text(encoding='utf-8'))
            self.cfg.update(state['settings'])
            self.stats, self.active, self.outbox = state['stats'], state.get('active'), state.get('outbox', [])
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, KeyError):
            self.cfg['enabled'] = False
            self.cfg['channel'] = ''
            self.stats, self.active, self.outbox = {}, None, []
            log('IND5', 'تعذّرت قراءة حالة الإشارات؛ الوحدة لا تبدأ النشر تلقائيًا')
        self.feed, self.feed_key, self.candles, self.quotes, self.latest, self.subs = None, None, {}, {}, {}, {}
        self.last_slot = -1
        self.history_bars = {}
        self.coverage = (0, 0, 0)
        self.status = 'بانتظار بدء المسح'
        self.publish_lock = asyncio.Lock()

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent, delete=False) as f:
                tmp = f.name
                json.dump({'settings':self.cfg, 'stats':self.stats, 'active':self.active,
                           'outbox':self.outbox}, f, ensure_ascii=False, allow_nan=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        finally:
            if tmp and os.path.exists(tmp):
                os.unlink(tmp)

    def reset_feed(self, ws):
        if self.feed is not ws:
            self.feed, self.subs = ws, {}
        if ws is not None and self.bot.authenticated:
            key = (self.bot.get_active_account().get('uid'), self.bot.is_demo_mode)
            if self.feed_key != key:
                self.feed_key = key
                self.candles, self.quotes, self.latest, self.history_bars = {}, {}, {}, {}

    def tick(self, asset, raw, value, received):
        ts = normalize_ts(raw)
        if not math.isfinite(ts) or not math.isfinite(value) or value <= 0:
            return
        # Mirror the broker clock convention already used by the base bot.
        ts -= round((ts-received)/3600)*3600
        if ts > received + self.GRACE or received - ts > self.STREAM_MAX_LAG:
            return
        slot = int(ts//60)*60
        bars = self.candles.setdefault(asset, {})
        # Only live, timely ticks may settle a paper entry or exit.
        quote = (ts, value)
        if 0 <= ts-slot <= self.GRACE and slot <= received <= slot+self.GRACE and abs(ts-received) <= self.GRACE:
            firsts = self.quotes.setdefault(asset, {})
            if slot not in firsts or ts < firsts[slot][0]:
                firsts[slot] = quote
            for old in tuple(firsts):
                if old < slot-900:
                    del firsts[old]
        last = self.latest.get(asset, 0.)
        self.latest[asset] = max(min(ts, received), last)
        if slot not in bars:
            bars[slot] = [value, value, value, value, ts-slot <= self.GRACE, ts, ts]
            if len(bars) > 310:
                del bars[min(bars)]
        else:
            row = bars[slot]
            row[1], row[2] = max(row[1], value), min(row[2], value)
            if ts < row[5]:
                row[0], row[4], row[5] = value, ts-slot <= self.GRACE, ts
            if ts >= row[6]:
                row[3], row[6] = value, ts

    def ingest_history(self, event, data, received):
        # Passively mirror only history with an explicit symbol. Never infer it
        # from active_symbol, which the original scanner rotates independently.
        if not isinstance(data, dict):
            return
        asset = data.get('asset') or data.get('symbol')
        if not isinstance(asset, str) or asset not in self.bot.open_assets:
            return
        period = data.get('period')
        if period is not None and str(period) != '60':
            return
        groups = [data.get('history'), data.get('candles')]
        if not any(groups) and event in self.HISTORY_EVENTS:
            groups.append(data.get('data'))
        if not any(isinstance(g, list) and g for g in groups):
            return
        cutoff = int((received - 3)//60)*60
        candidates = {}
        ticks = {}
        for group in groups:
            if not isinstance(group, list):
                continue
            for row in group[-20000:]:
                try:
                    if isinstance(row, dict):
                        ts = normalize_ts(row['time'])
                        o, h, l, c = (float(row[k]) for k in ('open','high','low','close'))
                    elif isinstance(row, list) and len(row) >= 5:
                        ts = normalize_ts(row[0])
                        o, c, h, l = map(float,row[1:5])
                    elif isinstance(row, list) and len(row) == 2:
                        ts, value = normalize_ts(row[0]), float(row[1])
                        if not (math.isfinite(ts) and math.isfinite(value) and value > 0):
                            continue
                        slot = int((ts - self.bot.server_hour_shift)//60)*60
                        if cutoff-310*60 <= slot < cutoff:
                            ticks.setdefault(slot,[]).append((ts,value))
                        continue
                    else:
                        continue
                    if not all(math.isfinite(x) and x > 0 for x in (o,h,l,c)) or not (l <= min(o,c) <= max(o,c) <= h):
                        continue
                    slot = int((ts - self.bot.server_hour_shift)//60)*60
                    if cutoff-310*60 <= slot < cutoff:
                        candidates[slot] = (o,h,l,c)
                except (KeyError, TypeError, ValueError, OverflowError):
                    continue
        for slot, items in ticks.items():
            if slot not in candidates and len(items) >= 2:
                first, last = min(items), max(items)
                if last[0]-first[0] >= self.LIVE_BAR_MIN_SPAN:
                    prices = [v for _,v in items]
                    candidates[slot] = (first[1],max(prices),min(prices),last[1])
        if candidates:
            bars = self.history_bars.setdefault(asset,{})
            bars.update(candidates)
            for slot in tuple(bars):
                if slot < cutoff-310*60:
                    del bars[slot]

    def needed_bars(self):
        c = self.cfg
        return max(c['slow']*2, c['period']*3, 45)

    def pick(self, slot, now, assets):
        c = self.cfg
        needed = self.needed_bars()
        checked, matches = 0, []
        for a in sorted(assets):
            if now - self.latest.get(a, 0.) > 20:
                continue
            live = self.candles.get(a, {})
            history = self.history_bars.get(a, {})
            rows = []
            for t in range(slot-needed*60, slot, 60):
                if t in history:
                    rows.append(history[t])
                else:
                    row = live.get(t)
                    if row is None or row[6]-row[5] < self.LIVE_BAR_MIN_SPAN:
                        break
                    rows.append(row[:4])
            if len(rows) != needed:
                continue
            checked += 1
            f, s, adx, p, m = _ind5_metrics(rows, c['fast'], c['slow'], c['period'])
            d = 'CALL' if f > s and p > m else 'PUT' if f < s and p < m else None
            if d and adx >= c['adx'] and abs(p-m) >= c['gap']:
                matches.append((a,d,adx,abs(p-m)))
        self.coverage = (len(assets), checked, len(matches))
        return min(matches, key=lambda m: (-m[2],-m[3],m[0])) if matches else None

    def numbers(self, asset=None):
        rows = [self.stats.get(asset, {})] if asset else list(self.stats.values())
        ks = ('first_win','retry_win','loss','draw','unknown')
        return {k: sum(r.get(k,0) for r in rows) for k in ks}

    def rates(self, asset=None, minimum=0):
        s = self.numbers(asset)
        w, r, loss, draw, unknown = s.values()
        decided_first = w+r+loss+sum(row.get('first_loss_other',0) for row in
                                     ([self.stats.get(asset,{})] if asset else self.stats.values()))
        decided_final = w+r+loss
        def ratio(x,n):
            return f'{x/n:.1%} ({x}/{n})' if n and n >= minimum else f'بيانات غير كافية ({n})'
        return f'أولي: {ratio(w,decided_first)} | نهائي: {ratio(w+r,decided_final)}', draw, unknown

    def card(self, trade, checked, matches):
        pair = trade['asset'].upper().replace('_OTC','-OTC')
        stamp = lambda t: datetime.fromtimestamp(t, TZ_UTC3).strftime('%H:%M')
        c = self.cfg
        rates, _, _ = self.rates(trade['asset'], self.MIN_SAMPLE)
        direction = '🟢 CALL ↑' if trade['direction']=='CALL' else '🔴 PUT ↓'
        return (f'📡 <b>إشارة مؤشرات · محاكاة فقط</b>\n'
                f'Pair: <code>{html.escape(pair)}</code>\nEntry: <code>{stamp(trade["entry"])}</code> [UTC+3]\n'
                f'Expiry: 5 دقائق · الإغلاق <code>{stamp(trade["entry"]+300)}</code>\nAction: <b>{direction}</b>\n'
                f'📊 EMA {c["fast"]}/{c["slow"]} + ADX/DMI({c["period"]})\n'
                f'ADX: {trade["adx"]:.1f} · فرق DI: {trade["gap"]:.1f}\n'
                f'التطابق: {matches}/{checked} من الأزواج الجاهزة\n'
                f'سجل الزوج: {rates}')

    async def send(self, channel, text, reply=None):
        args = {'chat_id':channel, 'text':text, 'parse_mode':'HTML'}
        if reply:
            args['reply_parameters'] = {'message_id':reply, 'allow_sending_without_reply':True}
        return await self.bot.tg_api('sendMessage', args, req_timeout=4, retries=1)

    def quote(self, asset, slot):
        return self.quotes.get(asset, {}).get(slot, (None,None))[1]

    @staticmethod
    def outcome(direction, entry, exit):
        if entry is None or exit is None:
            return 'UNKNOWN'
        if entry == exit:
            return 'DRAW'
        return 'WIN' if (exit>entry) == (direction=='CALL') else 'LOSS'

    def settle(self, now):
        t = self.active
        if not t or now < t['entry']+self.GRACE:
            return
        asset, start = t['asset'], t['entry']
        same_feed = t.get('feed_key') == (list(self.feed_key) if self.feed_key is not None else None)
        if 'opening' not in t:
            t['opening'] = self.quote(asset,start) if same_feed else None
            self.save()
        opening = t['opening']
        if now < start+300+self.GRACE:
            return
        if 'first' not in t:
            close = self.quote(asset,start+300) if opening is not None and same_feed else None
            t['first'] = self.outcome(t['direction'], opening, close)
            t['first_close'] = close
            self.save()
        first = t['first']
        retry = first=='LOSS' and t['retry']
        if retry and now < start+600+self.GRACE:
            return
        close2 = self.quote(asset,start+600) if retry and same_feed else None
        end = self.outcome(t['direction'],t['first_close'],close2) if retry else first
        stat = self.stats.setdefault(asset,{})
        key = ('retry_win' if retry else 'first_win') if end=='WIN' else end.lower()
        stat[key] = stat.get(key,0)+1
        if first=='LOSS' and end in ('DRAW','UNKNOWN'):
            stat['first_loss_other'] = stat.get('first_loss_other',0)+1
        def fx(x):
            return repr(x) if x is not None else '—'
        rates, _, _ = self.rates(asset)
        message = (f'📋 <b>نتيجة المحاكاة · {html.escape(asset.upper().replace("_OTC","-OTC"))}</b>\n'
                   f'الأولى: {_IND5_RESULTS[first]} · {fx(opening)} → {fx(t["first_close"])}')
        if retry:
            message += f'\nالتدبيلة ×2: {_IND5_RESULTS[end]} · {fx(t["first_close"])} → {fx(close2)}'
        message += f'\nسجل الزوج: {rates}\nلا يُحتسب الربح المالي أو عائد الوسيط.'
        self.outbox.append({'channel':t['channel'], 'parent':t['parent'], 'text':message})
        self.active = None
        self.status = 'اكتملت النتيجة؛ البحث متواصل'
        self.save()

    async def result_sender(self):
        next_try = 0.
        while True:
            try:
                if self.outbox and time.monotonic() >= next_try:
                    item = self.outbox[0]
                    res = await self.send(item['channel'],item['text'],item['parent'])
                    if res and res.get('ok'):
                        self.outbox.pop(0)
                        self.save()
                    else:
                        error = (res or {}).get('error_code')
                        if error in (400,403):
                            # Move inaccessible destinations aside so they cannot block current results.
                            self.outbox.pop(0)
                            self.save()
                            log('IND5', f'رفض تيليجرام نشر النتيجة ({error})')
                        else:
                            wait = (res or {}).get('parameters',{}).get('retry_after',15)
                            next_try = time.monotonic()+max(5,int(wait))
            except Exception as exc:
                log('IND5', f'عامل النتائج: {type(exc).__name__}')
                next_try = time.monotonic()+15
            await asyncio.sleep(0.5)

    def channel_conflict(self, channel):
        b = self.bot
        refs = [b.future_channel_id, b.sig_source_chat_id, '@'+b.sig_source_username.lstrip('@')]
        refs.extend(getattr(b, a, '') for a in b.JOKER_SOURCES.values())
        refs.extend(b.output_channels.values())
        return any(b._normalize_chat_id_key(channel)==b._normalize_chat_id_key(r) for r in refs if r)

    async def run(self):
        b = self.bot
        sender = asyncio.create_task(self.result_sender())
        try:
            while True:
                try:
                    now = time.time()
                    self.reset_feed(b.ws)
                    self.settle(now)
                    slot = int(now//60)*60
                    if not self.cfg['enabled'] or not self.cfg['channel']:
                        self.status = 'متوقف / قناة غير مضبوطة'
                    elif not b.authenticated or not b.ws:
                        self.status = 'بانتظار تغذية أسعار المنصة'
                    elif self.channel_conflict(self.cfg['channel']):
                        self.status = 'قناة الإشارات تتداخل مع قناة تنفيذ أو نشر أخرى'
                    elif self.active:
                        self.status = 'تدبيلة محاكاة قيد القياس' if self.active.get('first')=='LOSS' else 'إشارة قيد القياس'
                    elif self.outbox and self.outbox[0]['channel']==self.cfg['channel']:
                        self.status = 'بانتظار تأكيد نشر النتيجة'
                    elif now-slot <= 3 and slot != self.last_slot:
                        self.last_slot = slot
                        best = self.pick(slot,now,b.open_assets)
                        if best:
                            asset,direction,adx,gap = best
                            async with self.publish_lock:
                                if self.cfg['enabled'] and not self.active and time.time()-slot <= 4:
                                    t = {'asset':asset,'direction':direction,'adx':adx,'gap':gap,'entry':slot+60,
                                         'channel':self.cfg['channel'],'retry':self.cfg['retry'], 'feed_key':list(self.feed_key) if self.feed_key is not None else None}
                                    res = await self.send(t['channel'],self.card(t,*self.coverage[1:]))
                                    parent = (res or {}).get('result',{}).get('message_id')
                                    if parent:
                                        self.active = dict(t,parent=parent)
                                        self.save()
                                    else:
                                        self.status = 'فشل تأكيد النشر؛ يُعاد البحث في الدقيقة التالية'
                        else:
                            self.status = ('لم تكتمل بيانات الأسعار' if not self.coverage[1]
                                           else 'الأسعار جاهزة؛ لا تطابق لشروط المؤشرات في آخر مسح')
                except Exception as exc:
                    log('IND5',f'عامل المسح: {type(exc).__name__}')
                    await asyncio.sleep(1)
                await asyncio.sleep(0.4)
        finally:
            sender.cancel()
            await asyncio.gather(sender,return_exceptions=True)

    async def subscriptions(self, ws):
        b = self.bot
        while True:
            try:
                if b.ws is ws and b.authenticated and (self.cfg['enabled'] and self.cfg['channel'] or self.active):
                    self.reset_feed(ws)
                    assets = set(b.open_assets) if self.cfg['enabled'] else set()
                    if self.active:
                        assets.add(self.active['asset'])
                    now = time.time()
                    remaining = assets - b.subscribed_pairs
                    eligible = (a for a in remaining if a not in self.subs or now-max(self.latest.get(a,0), self.subs[a])>90)
                    asset = min(eligible,key=lambda a:(self.subs.get(a,0),a),default=None)
                    if asset:
                        already_subbed = asset in self.subs
                        self.subs[asset] = now
                        try:
                            # Additional market-data subscriptions never change active_symbol or request index.
                            await asyncio.wait_for(ws.send('42'+json.dumps(['subfor',asset])),3)
                        except Exception:
                            if not already_subbed:
                                self.subs.pop(asset,None)
                            raise
            except Exception as exc:
                log('IND5', f'اشتراك أسعار: {type(exc).__name__}')
                await asyncio.sleep(2)
            await asyncio.sleep(0.4)

    def menu(self, detail=''):
        c = self.cfg
        rates, draw, unknown = self.rates()
        total,ready,agree = self.coverage
        now = time.time()
        opened = self.bot.open_assets
        live = sum(now - self.latest.get(a, 0.) <= 20 for a in opened)
        with_history = sum(bool(self.history_bars.get(a)) for a in opened)
        text = (f'📊 <b>إشارات المؤشرات 5M · مستقلة عن التنفيذ</b>\n'
                f'{self.status}\nالقناة: <code>{html.escape(c["channel"] or "غير مضبوطة")}</code>\n'
                f'الضبط: {c["mode"]} · EMA {c["fast"]}/{c["slow"]} · DMI {c["period"]} · ADX≥{c["adx"]:g} · فرق DI≥{c["gap"]:g}\n'
                f'آخر مسح: {total} مفتوح، {ready} جاهز، {agree} مطابق\n'
                f'الآن: {live} بتكات حديثة · {with_history} له سجل شموع · المطلوب {self.needed_bars()} شمعة متتالية\n'
                f'{rates}\nتعادل: {draw} · غير متاحة: {unknown}\n'
                f'{detail}')
        btn = lambda label,key: {'text':label,'callback_data':'ind5:'+key}
        keys = [[btn('إيقاف' if c['enabled'] else 'تشغيل','toggle'), btn('تدبيلة ×2: '+('مفعّلة' if c['retry'] else 'متوقفة'),'retry')],
                [btn('قناة الإشارات','channel'),btn('إعداد الأرقام','custom')],
                [btn(k,'p'+str(i)) for i,k in enumerate(_IND5_PRESETS)],
                [btn('إحصاءات الأزواج','stats'),btn('تحديث','open')],
                [{'text':'↩ الرئيسية','callback_data':'cmd_status'}]]
        return text, {'inline_keyboard':keys}

    async def control(self, action):
        note = ''
        if action in ('channel','custom'):
            command = ('<code>/ind5channel https://t.me/channelname</code> أو <code>/ind5channel -1001234567890</code>\n'
                       'أضف البوت مشرفًا بصلاحية النشر. روابط الدعوة الخاصة تحتاج إلى معرّف القناة الرقمي.' if action=='channel' else
                       '<code>/ind5set 9 21 14 23 0</code>\nالترتيب: EMA السريع، EMA البطيء، DMI، عتبة ADX، أقل فرق DI.')
            await self.bot.send_admin(command)
            return
        if action=='stats':
            rows = []
            for asset in sorted(self.stats,key=lambda k:(-sum(self.numbers(k).values()),k)):
                r,d,u = self.rates(asset)
                rows.append(f'{html.escape(asset.upper().replace("_OTC","-OTC"))}: {r} · تعادل {d} / ناقص {u}')
            for i in range(0,len(rows),25):
                await self.bot.send_admin('📊 <b>سجل الأزواج</b>\n'+'\n'.join(rows[i:i+25]))
            if not rows:
                await self.bot.send_admin('لا توجد نتائج محاكاة مسجلة بعد.')
            return
        async with self.publish_lock:
            if action=='toggle':
                if not self.cfg['enabled'] and not self.cfg['channel']:
                    note = '⚠️ اضبط قناة النشر أولًا.'
                elif not self.cfg['enabled'] and self.channel_conflict(self.cfg['channel']):
                    note = '⚠️ القناة متداخلة مع خدمة أخرى.'
                else:
                    self.cfg['enabled'] = not self.cfg['enabled']
            elif action=='retry':
                self.cfg['retry'] = not self.cfg['retry']
            elif action in ('p0','p1','p2'):
                mode = list(_IND5_PRESETS)[int(action[1:])]
                self.set_values(mode,_IND5_PRESETS[mode])
            self.save()
        text, keys = self.menu(note)
        await self.bot.send_admin(text,keys)

    def set_values(self, mode, values):
        f,s,n,adx,gap=values
        if not (2<=f<s<=120 and 2<=n<=100 and 0<adx<=100 and 0<=gap<=100):
            raise ValueError('out of range')
        self.cfg.update(mode=mode,fast=f,slow=s,period=n,adx=adx,gap=gap)

    async def command(self, text):
        command, _, args = text.partition(' ')
        args = args.strip()
        async with self.publish_lock:
            if command=='/ind5set':
                try:
                    a,b,c,d,e=args.split()
                    self.set_values('مخصص',(int(a),int(b),int(c),float(d),float(e)))
                except ValueError:
                    await self.bot.send_admin('قيم غير صالحة. مثال: <code>/ind5set 9 21 14 23 0</code>')
                    return
            elif command=='/ind5channel':
                if args.lower().startswith(('https://t.me/','http://t.me/','t.me/')):
                    args = '@'+args.split('t.me/',1)[-1].strip('/') if 't.me/' in args else ''
                if not re.fullmatch(r'(-100\d{5,16}|@[A-Za-z0-9_]{5,32})',args):
                    await self.bot.send_admin('أرسل رابط قناة عامة أو المعرّف الرقمي لقناة خاصة.')
                    return
                chat = (await self.bot.tg_api('getChat',{'chat_id':args},req_timeout=4,retries=1) or {}).get('result',{})
                channel = str(chat.get('id',''))
                if chat.get('type')!='channel' or self.channel_conflict(channel) or self.channel_conflict(args) or (chat.get('username') and self.channel_conflict('@'+chat['username'])):
                    await self.bot.send_admin('تعذر التحقق من القناة، أو أنها مستخدمة في خدمة أخرى. اختر قناة نشر مستقلة.')
                    return
                test = await self.send(channel,'✅ اختبار قناة إشارات المؤشرات · محاكاة فقط')
                if not test or not test.get('ok'):
                    await self.bot.send_admin('فشل اختبار النشر. أضف البوت مشرفًا بصلاحية النشر ثم أعد المحاولة.')
                    return
                self.cfg['channel'] = channel
            self.save()
        panel, keys = self.menu('✅ حُفظت الإعدادات.' if command!='/ind5' else '')
        await self.bot.send_admin(panel,keys)


class AboodIndicatorIntegratedBot(AboodControlBot):
    """Integration adapter: keep the existing bot class and its execution methods unchanged."""
    def __init__(self):
        super().__init__()
        self.ind5 = _Indicator5Publisher(self)

    def build_main_keyboard(self, section=None):
        keyboard = super().build_main_keyboard(section)
        if section is None or section=='main':
            keyboard['inline_keyboard'].append([{'text':'📊 إشارات المؤشرات 5M · نشر فقط','callback_data':'ind5:open'}])
        return keyboard

    def _is_output_channel(self, chat_id):
        engine = getattr(self,'ind5',None)
        return ((engine is not None and bool(engine.cfg['channel']) and
                 self._normalize_chat_id_key(chat_id)==self._normalize_chat_id_key(engine.cfg['channel']))
                or super()._is_output_channel(chat_id))

    async def handle_payload(self, event_name, data):
        e = self.ind5
        if self.ws is not None and self.authenticated and e.cfg['enabled'] and e.cfg['channel'] and isinstance(data, dict):
            e.reset_feed(self.ws)
            e.ingest_history(event_name, data, time.time())
        if event_name=='updateStream' and isinstance(data,list):
            e.reset_feed(self.ws)
            now=time.time()
            legacy=[]
            # Keep streaming data for positions and candidates already managed by the legacy bot.
            legacy_focus = {x.get('asset') for x in self.active_trades + self.locked_candidates}
            for item in data:
                if not isinstance(item,list) or len(item)<3:
                    legacy.append(item)
                    continue
                asset=str(item[0])
                if (e.cfg['enabled'] and e.cfg['channel']) or (e.active and asset==e.active['asset']):
                    try:
                        e.tick(asset,item[1],float(item[2]),now)
                    except (ValueError,TypeError,OverflowError):
                        pass
                if asset not in e.subs or asset in self.subscribed_pairs or asset==self.active_symbol or asset in legacy_focus:
                    legacy.append(item)
            data=legacy
        return await super().handle_payload(event_name,data)

    async def scanner_rotation_loop(self, ws):
        task=asyncio.create_task(self.ind5.subscriptions(ws))
        try:
            return await super().scanner_rotation_loop(ws)
        finally:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)

    async def _telegram_control_worker(self,inbox):
        async def filtered_get():
            while True:
                u=await inbox.get()
                cq=u.get('callback_query',{})
                msg=u.get('message',{})
                data=cq.get('data','')
                text=(msg.get('text') or '').strip()
                cmd=text.split(' ',1)[0]
                if not data.startswith('ind5:') and cmd not in ('/ind5','/ind5channel','/ind5set'):
                    return u
                try:
                    actor=cq if cq else msg
                    target=cq.get('message') or msg
                    if cq:
                        asyncio.create_task(self.tg_api('answerCallbackQuery',{'callback_query_id':cq['id']},req_timeout=4,retries=1))
                    if str(actor.get('from',{}).get('id'))!=str(ADMIN_CHAT_ID) or str(target.get('chat',{}).get('id'))!=str(ADMIN_CHAT_ID):
                        continue
                    if cq:
                        await self.ind5.control(data[5:])
                    else:
                        await self.ind5.command(text)
                except Exception as exc:
                    log('IND5',f'إعدادات الإشارات: {type(exc).__name__}')
                    await self.send_admin('تعذّر حفظ أو عرض إعدادات الإشارات. راجع سجل التشغيل وصلاحية مجلد الحالة.')
                finally:
                    inbox.task_done()
        class Inbound:
            get=staticmethod(filtered_get)
            task_done=staticmethod(inbox.task_done)
        await super()._telegram_control_worker(Inbound())

    async def run(self):
        task=asyncio.create_task(self.ind5.run())
        try:
            await super().run()
        finally:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)

if __name__ == "__main__":
    bot = AboodIndicatorIntegratedBot()
    try:
        asyncio.run(bot.run())
    except KeyboardInterrupt:
        log("STOP", "تم إيقاف البوت يدويًا.")
