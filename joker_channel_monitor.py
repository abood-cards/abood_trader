import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import time
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web
from telethon import TelegramClient, events, functions
from telethon.sessions import StringSession

log = logging.getLogger('joker-monitor')


def channel_id(value):
    if re.fullmatch(r'[1-9][0-9]{2,14}', value):
        value = '-100' + value
    if not re.fullmatch(r'-100[1-9][0-9]{2,14}', value):
        raise ValueError('Use numeric Joker source channel IDs')
    return int(value)


def sign(secret, stamp, body):
    return hmac.new(secret, stamp.encode() + b'.' + body, hashlib.sha256).hexdigest()


async def relay(session, url, secret, event):
    body = json.dumps(event, ensure_ascii=False, separators=(',', ':')).encode()
    if len(body) > 16384:
        return 'oversize'
    for attempt in range(3):
        stamp = str(int(time.time()))
        try:
            async with session.post(url, data=body, allow_redirects=False, headers={
                'Content-Type': 'application/json', 'X-Joker-Timestamp': stamp,
                'X-Joker-Signature': sign(secret, stamp, body),
            }) as response:
                if response.status == 200:
                    return (await response.json()).get('status', 'unknown')
                if response.status < 500 and response.status != 429:
                    return f'http_{response.status}'
        except (aiohttp.ClientError, TimeoutError, ValueError):
            pass
        if attempt < 2:
            await asyncio.sleep(.25 * (attempt + 1))
    return 'delivery_failed'


async def listen(session, url, secret, sources, state):
    while True:
        client = TelegramClient(StringSession(os.environ['TG_SESSION_STRING']), int(os.environ['TG_API_ID']), os.environ['TG_API_HASH'], catch_up=False)
        disconnected = None
        try:
            async def on_post(event):
                cid = event.chat_id
                if cid not in sources or not event.is_channel or not event.message.date:
                    return
                text = (event.raw_text or '').strip()
                posted = int(event.message.date.timestamp())
                if not 0 < len(text) <= 4096 or not -10 <= time.time() - posted <= 120:
                    return
                source = sources[cid]
                result = await relay(session, url, secret, dict(source=source, chat_id=cid, message_id=event.id, text=text, posted_at=posted))
                log.info('%s message=%s status=%s', source, event.id, result)
            client.add_event_handler(on_post, events.NewMessage(chats=list(sources)))
            client.add_event_handler(on_post, events.MessageEdited(chats=list(sources)))
            await asyncio.wait_for(client.connect(), 12)
            if not await asyncio.wait_for(client.is_user_authorized(), 10):
                raise RuntimeError('session_not_authorized')
            state['telegram_connected'] = True
            log.info('Connected; monitoring two configured sources')
            disconnected = asyncio.create_task(client.run_until_disconnected())
            while not (await asyncio.wait({disconnected}, timeout=20))[0]:
                await asyncio.wait_for(client(functions.PingRequest(ping_id=time.monotonic_ns() % (2**63))), 8)
            await disconnected
        except Exception as exc:
            log.warning('Telegram listener interrupted (%s); reconnecting', type(exc).__name__)
        finally:
            state['telegram_connected'] = False
            if disconnected:
                disconnected.cancel()
                await asyncio.gather(disconnected, return_exceptions=True)
            try:
                await asyncio.wait_for(client.disconnect(), 5)
            except Exception:
                pass
        await asyncio.sleep(3)


async def main():
    secret = os.environ['JOKER_BRIDGE_SECRET'].strip().encode()
    url = os.environ['JOKER_BRIDGE_URL'].strip()
    parsed = urlsplit(url)
    if len(secret) < 32 or parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.path != '/joker-bridge' or parsed.query or parsed.fragment:
        raise ValueError('Set a strong shared secret and an HTTPS /joker-bridge URL')
    for key in ('TG_SESSION_STRING', 'TG_API_ID', 'TG_API_HASH'):
        if not os.environ.get(key):
            raise ValueError(f'Missing {key}')
    sources = {channel_id(os.getenv('JOCKER1M_CHAT_ID', '2645182427')): 'JOCKER1M_1M',
               channel_id(os.getenv('JOCKER15M_CHAT_ID', '-1003386981622')): 'JOCKER15M'}
    if len(sources) != 2:
        raise ValueError('Configure distinct source channels')
    state = {'telegram_connected': False}
    async def health(request):
        return web.json_response(dict(process='alive', **state))
    app = web.Application()
    app.router.add_get('/health', health)
    app.router.add_get('/', health)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        await web.TCPSite(runner, '0.0.0.0', int(os.getenv('PORT', '10000'))).start()
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=3)) as session:
            await listen(session, url, secret, sources, state)
    finally:
        await runner.cleanup()


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')
    asyncio.run(main())
