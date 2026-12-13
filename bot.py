import os
import asyncio
import glob
import json
import tempfile
import random
import os as _os
import discord
from google import genai
from google.genai import types

# 아래 따옴표 안에 본인 값을 넣으세요. 남에게 보여주면 안 됩니다.
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "여기에_디스코드_토큰")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "여기에_제미나이_키")
MODEL = "gemini-3.8-flash"

ai = genai.Client(api_key=GEMINI_API_KEY)
config = types.GenerateContentConfig(
    system_instruction="너는 디스코드의 친근한 채팅봇이야. 한국어로 짧게 대답하고, 표와 이모지는 쓰지 마."
)
chats = {}  # 채널마다 대화 내용을 따로 기억

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = discord.Client(intents=intents, allowed_mentions=discord.AllowedMentions.none())


announced = False


@bot.event
async def on_ready():
    global announced
    print(f"{bot.user} 로그인 완료")
    if announced:
        return
    announced = True
    for guild in bot.guilds:
        channel = discord.utils.get(guild.text_channels, name="일반")
        if channel is not None:
            try:
                await channel.send("업데이트가 있어 업데이트를 시작합니다")
            except Exception as e:
                print("공지 오류:", e)
            break


@bot.event
async def on_message(message):
    if message.author.bot:
        return
    # 개인 메시지이거나 봇을 멘션했을 때만 대답
    is_dm = message.guild is None
    if not is_dm and bot.user not in message.mentions:
        return

    text = message.content
    for mention in (f"<@{bot.user.id}>", f"<@!{bot.user.id}>"):
        text = text.replace(mention, "")
    text = text.strip()
    tts_mode = False
    if text[:3].upper() == "TTS":
        tts_mode = True
        text = text[3:].strip(" :")
    key = message.channel.id

    if text == "초기화":
        chats.pop(key, None)
        await message.reply("대화 기억을 지웠어요.")
        return
    if not text:
        await message.reply("네, 말씀하세요.")
        return
    if text in ("주사위", "!주사위"):
        me, cpu = random.randint(1, 6), random.randint(1, 6)
        result = "당신이 이겼어요!" if me > cpu else "봇이 이겼어요!" if me < cpu else "비겼어요!"
        await message.reply(f"{message.author.display_name}: {me}, 봇: {cpu}. {result}")
        return
    if any(w in text for w in ("노래", "틀어", "재생해", "음악")) or text in ("정지", "그만"):
        await music_command(message, text)
        return

    if key not in chats or len(chats[key].get_history()) >= 40:
        chats[key] = ai.aio.chats.create(model=MODEL, config=config)

    answer = None
    for attempt in range(3):
        try:
            async with message.channel.typing():
                response = await chats[key].send_message(text)
            answer = response.text or "대답을 만들지 못했어요."
            break
        except Exception as e:
            print("오류:", e)
            chats[key] = ai.aio.chats.create(model=MODEL, config=config)
            await asyncio.sleep(3)
    if answer is None:
        answer = "지금은 대답하기 어려워요. 잠시 후 다시 해주세요."

    # 디스코드는 한 번에 2000자까지만 보낼 수 있음
    for i in range(0, len(answer), 1900):
        await message.reply(answer[i:i + 1900])
    if tts_mode:
        await speak_in_voice(message, answer)


async def speak_in_voice(message, text):
    if message.author.voice is None or message.author.voice.channel is None:
        await message.reply("음성 채널에 먼저 들어가줘.")
        return
    channel = message.author.voice.channel
    try:
        from gtts import gTTS
        fd, path = tempfile.mkstemp(suffix=".mp3")
        _os.close(fd)
        await asyncio.to_thread(lambda: gTTS(text[:300], lang="ko").save(path))
        vc = message.guild.voice_client
        if vc is None:
            vc = await channel.connect()
        elif vc.channel != channel:
            await vc.move_to(channel)
        if vc.is_playing():
            vc.stop()
        vc.play(discord.FFmpegPCMAudio(path))
        while vc.is_playing():
            await asyncio.sleep(1)
        await vc.disconnect()
        _os.unlink(path)
    except Exception as e:
        print("TTS 오류:", e)
        await message.reply("음성으로 읽어주지 못했어.")


music_lock = asyncio.Lock()
music_dir = tempfile.mkdtemp()

def download_song(query):
    import yt_dlp
    for old in glob.glob(os.path.join(music_dir, "*")):
        try: os.remove(old)
        except OSError: pass
    base = {
        "format": "bestaudio/best",
        "outtmpl": os.path.join(music_dir, "%(id)s.%(ext)s"),
        "noplaylist": True, "quiet": True,
        "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}],
    }
    errors = []
    # 유튜브: 여러 방식으로 시도 (로그인 확인 우회용)
    for client in ("android", "web", "ios", "tv", "mweb"):
        try:
            opts = dict(base, extractor_args={"youtube": {"player_client": [client]}})
            with yt_dlp.YoutubeDL({"extract_flat": True, "quiet": True, "extractor_args": opts["extractor_args"]}) as ydl:
                found = ydl.extract_info(f"ytsearch5:{query}", download=False)["entries"]
            songs = [e for e in found if e.get("duration") and e["duration"] <= 900]
            if not songs:
                continue
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([songs[0]["url"]])
            files = glob.glob(os.path.join(music_dir, "*.mp3"))
            if files:
                return files[0], songs[0]["title"]
        except Exception as e:
            errors.append(str(e)[:120])
    # 사운드클라우드에서 찾기
    try:
        with yt_dlp.YoutubeDL(base) as ydl:
            info = ydl.extract_info(f"scsearch1:{query}", download=True)
        files = glob.glob(os.path.join(music_dir, "*.mp3"))
        if files:
            entry = info["entries"][0] if info.get("entries") else info
            return files[0], entry.get("title", query)
    except Exception as e:
        errors.append(str(e)[:120])
    raise RuntimeError("노래를 찾지 못했어요. " + " / ".join(errors[-2:]))

async def music_command(message, text):
    if text in ("정지", "그만"):
        vc = message.guild.voice_client if message.guild else None
        if vc:
            vc.stop(); await vc.disconnect()
        await message.reply("노래를 멈췄어요.")
        return
    if message.guild is None or message.author.voice is None or message.author.voice.channel is None:
        await message.reply("음성 채널에 먼저 들어가줘.")
        return
    # 제미나이가 노래 검색어를 뽑음
    query = text
    try:
        cfg = types.GenerateContentConfig(
            response_mime_type="application/json",
            system_instruction='반드시 JSON 하나로만 답한다. 형식: {"action":"play" 또는 "stop" 또는 "chat","query":"","reply":""}. 노래를 틀어 달라면 play, query에 유튜브 검색어. 그만이면 stop. 그 밖에는 chat, reply에 짧은 대답.',
        )
        resp = await ai.aio.models.generate_content(model=MODEL, contents=text, config=cfg)
        data = json.loads(resp.text)
        if data.get("action") == "stop":
            await music_command(message, "정지"); return
        if data.get("action") == "chat":
            await message.reply(data.get("reply") or "다시 말해 주세요."); return
        query = data.get("query") or text
    except Exception as e:
        print("음악 판단 오류:", e)
    await message.reply("노래를 찾고 있어요.")
    try:
        async with music_lock:
            path, title = await asyncio.to_thread(download_song, query)
            channel = message.author.voice.channel
            vc = message.guild.voice_client
            if vc is None:
                vc = await channel.connect()
            elif vc.channel != channel:
                await vc.move_to(channel)
            if vc.is_playing():
                vc.stop()
            vc.play(discord.FFmpegPCMAudio(path))
            await message.reply(f"재생할게요: {title}")
            while vc.is_playing():
                await asyncio.sleep(1)
            await vc.disconnect()
    except Exception as e:
        print("음악 오류:", e)
        await message.reply(f"재생하지 못했어요. 오류: {str(e)[:300]}")

bot.run(DISCORD_TOKEN)
