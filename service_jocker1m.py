import asyncio
import html
import re
import time
from datetime import datetime
from config_and_utils import TZ_UTC3, log, parse_jocker1m_signal, classify_jocker1m_outcome


class Jocker1MMixin:
    """خدمة Jocker1M المستقلة: قناة 2645182427 فقط، مدة 1M ثابتة، سوق OTC فقط، تجاهل حرف p الأخير، ودخول دون تأخير."""

    async def handle_jocker1m_channel_event(self, event, txt: str, clean_cid: str, ch_title: str):
        u_raw = txt.upper()
        log("JOCKER1M_RX", f"📩 رسالة من قناة Jocker1M ({ch_title or clean_cid}): {txt.replace(chr(10), ' | ')[:140]}")
        if "PROFIT" in u_raw or re.search(r"\bLOSS\b", u_raw) or "DAILY RES" in u_raw:
            return
        if ch_title and self.svc_channel_names.get("JOCKER1M_1M") != ch_title:
            self.svc_channel_names["JOCKER1M_1M"] = ch_title
            self._save_bot_state()

        msg_key = f"j1m_{clean_cid}_{event.id}"
        if msg_key in self.jocker1m_recent_ids:
            return

        parsed = parse_jocker1m_signal(txt, datetime.now(tz=TZ_UTC3))
        if not parsed:
            log("JOCKER1M_PARSE_SKIP", f"⚠️ رسالة غير مطابقة لصيغة إشارة Jocker1M: {txt[:100]}")
            return

        self.jocker1m_recent_ids.add(msg_key)
        if len(self.jocker1m_recent_ids) > 2000:
            self.jocker1m_recent_ids.clear()

        now_ts = time.time()
        if parsed["entry_epoch_utc"] < (now_ts - 25.0):
            parsed["entry_epoch_utc"] = now_ts
            parsed["entry_time_utc3_str"] = datetime.fromtimestamp(now_ts, tz=TZ_UTC3).strftime("%H:%M:%S")

        clean_pair = f"{parsed['base_code']}-OTC"
        dir_line = "┃ 🔴 <b>PUT DOWN 📉</b>" if parsed["direction"] == "put" else "┃ 🟢 <b>CALL UP 📈</b>"
        card_lines = [
            "╭━━━[ 🛡 عبود تريدينج ]━╮",
            "┃ 🃏 <b>Jocker1M (1M • OTC)</b>",
            f"┃ 🏛 <code>{clean_pair}</code>",
            f"┃ ⏰ Entry  <code>{parsed['entry_time_utc3_str']}</code> [UTC+3]",
            "┃ ⏱ Expiry  M1",
            dir_line,
            "╰━━━━━━━━━━━━━━━╯"
        ]
        card_msg = chr(10).join(card_lines)
        uid = self.enqueue_new_signal(card_msg)
        parsed["signal_uid"] = uid
        self.svc_enabled["JOCKER1M_1M"] = True
        self.jocker1m_pending_queue.append(parsed)
        self.jocker1m_pending_queue.sort(key=lambda x: x["entry_epoch_utc"])
        self.refresh_mode_state()
        log("JOCKER1M_NEW", f"🃏 استلام وإرسال وجدولة Jocker1M ({clean_pair}) الساعة {parsed['entry_time_utc3_str']} (بدون تأخير)")

    async def process_due_jocker1m_entries(self, now_utc: float):
        if not (self.jocker1m_pending_queue and self.svc_enabled.get("JOCKER1M_1M", False)):
            return
        self.jocker1m_pending_queue = [j for j in self.jocker1m_pending_queue if (now_utc - j["entry_epoch_utc"]) <= 90.0]
        due_items = [j for j in self.jocker1m_pending_queue if now_utc >= j["entry_epoch_utc"]]
        for item in due_items:
            if item in self.jocker1m_pending_queue:
                self.jocker1m_pending_queue.remove(item)
            if not self.svc_enabled.get("JOCKER1M_1M", False) or self.check_and_enforce_limits():
                break
            asset_1m = self.resolve_signal_asset(item["base_code"], True)
            if not self.ws or not self.authenticated:
                log("JOCKER1M_WARN", f"⚠️ تعذر تنفيذ {asset_1m}: اتصال WebSocket أو المصادقة غير جاهزة")
                continue
            sig_sym = self.format_signal_symbol(asset_1m)
            now_srv = self.get_server_now()
            exact_candle = (int(now_srv // 60) * 60)
            log("JOCKER1M_EXEC", f"🃏 تنفيذ Jocker1M على {sig_sym} ({item['direction'].upper()}) الساعة {item['entry_time_utc3_str']} (بدون تأخير)")
            await self.open_trade(
                asset_1m,
                item["direction"],
                g_idx=0,
                p_idx=0,
                trade_minute=exact_candle,
                signal_uid=item.get("signal_uid"),
                cycle_base=self.get_current_entry_base(source="JOCKER1M_1M"),
                trade_source="JOCKER1M_1M",
                duration_sec=60
            )
        self.refresh_mode_state()

    async def analyze_jocker1m_channel_period(self, start_str: str, end_str: str) -> str:
        start_dt = self._parse_dmy_date(start_str)
        end_dt = self._parse_dmy_date(end_str)
        if not start_dt or not end_dt:
            return "⚠️ صيغة التاريخ غير صحيحة. استخدم الصيغة: <code>1/11/2026</code> إلى <code>8/12/2026</code>"

        if start_dt > end_dt:
            start_dt, end_dt = end_dt, start_dt

        start_bound = start_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        end_bound = end_dt.replace(hour=23, minute=59, second=59, microsecond=0)

        from config_and_utils import TELETHON_AVAILABLE, TG_API_ID, TG_API_HASH, TG_SESSION_STRING
        from telethon import TelegramClient
        from telethon.sessions import StringSession

        if not TELETHON_AVAILABLE or not (TG_API_ID and TG_API_HASH and TG_SESSION_STRING):
            return (
                "⚠️ <b>تحليل سجل قناة Jocker1M يتطلب ربط حساب Telethon</b> "
                "(<code>TG_API_ID</code> / <code>TG_API_HASH</code> / <code>TG_SESSION_STRING</code>)."
            )

        client = None
        day_stats = {}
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
            return chr(10).join([
                "📊 <b>تحليل قناة Jocker1M (1 دقيقة)</b>",
                "━━━━━━━━━━━━━━━━━━━━",
                f"📢 <b>القناة:</b> <b>{html.escape(self.svc_channel_names.get('JOCKER1M_1M', '𝐣𝐨𝐤𝐞𝐫 𝐓𝐫𝐚𝐝𝐢𝐧𝐠 ʙᴏᴛ VIP 🔵'))}</b> (<code>{self.jocker1m_chat_id}</code>)",
                f"📅 <b>الفترة:</b> <code>{start_dt.strftime('%d/%m/%Y')}</code> ⬅️ <code>{end_dt.strftime('%d/%m/%Y')}</code>",
                f"ℹ️ لم يتم العثور على نتائج صفقات ضمن هذه الفترة (تم فحص {scanned_msgs} رسالة)."
            ])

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

        return chr(10).join([
            "🃏 <b>إحصائيات Jocker1M الدقيقة (1 دقيقة)</b>",
            "━━━━━━━━━━━━━━━━━━━━",
            f"📢 <b>القناة:</b> <b>{html.escape(self.svc_channel_names.get('JOCKER1M_1M', '𝐣𝐨𝐤𝐞𝐫 𝐓𝐫𝐚𝐝𝐢𝐧𝐠 ʙᴏᴛ VIP 🔵'))}</b> (<code>{self.jocker1m_chat_id}</code>)",
            f"📅 <b>الفترة:</b> <code>{start_dt.strftime('%d/%m/%Y')}</code> ⬅️ <code>{end_dt.strftime('%d/%m/%Y')}</code>",
            "━━━━━━━━━━━━━━━━━━━━",
            "🗓️ <b>في كل يوم:</b>",
            *day_lines,
            "━━━━━━━━━━━━━━━━━━━━",
            "📈 <b>إجمالي الفترة:</b>",
            f"• 🟢 إجمالي الرابحة: <b>{tot_w}</b>",
            f"• 🔴 إجمالي الخاسرة: <b>{tot_l}</b>",
            f"• 📊 مجموع الصفقات: <b>{tot_all}</b> (نسبة النجاح: <b>{win_pct:.1f}%</b>)"
        ])
