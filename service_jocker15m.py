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
from config_and_utils import *


class Jocker15MServiceMixin:
    """خدمة Jocker15M المستقلة (15 دقيقة)."""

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

