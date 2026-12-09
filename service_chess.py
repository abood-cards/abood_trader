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


class ChessServiceMixin:
    """خدمة استراتيجية الشطرنج (CHESS) والفحص والمؤشرات والقنص السريع."""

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

            if self.selected_service_view == "JOCKER1M_1M" or self.svc_enabled.get("JOCKER1M_1M", False):
                j1_pairs = list(dict.fromkeys([j.get("po_symbol") or self.resolve_signal_asset(j["base_code"], j["is_otc"]) for j in self.jocker1m_pending_queue] + [t["asset"] for t in self.active_trades if t.get("source") == "JOCKER1M_1M"]))
                for jp in j1_pairs:
                    if jp:
                        await self.ensure_subscribed(jp)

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

            # في وضع قناة الإشارات (SIGNALS): نكتفي بالاشتراك في العملات المجدولة والنشطة
            if self.selected_service_view == "SIGNALS":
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

