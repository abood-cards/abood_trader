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


class FutureServiceMixin:
    """خدمة الإشارات المستقبلية (FUTURE) وجدولتها وتحليلها."""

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

