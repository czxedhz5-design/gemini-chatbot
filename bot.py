import os
import asyncio
import tempfile
import os as _os
import discord
from google import genai
from google.genai import types

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "여기에_디스코드_토큰")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "여기에_제미나이_키")
MODEL = "gemini-3.8-flash"

ai = genai.Client(api_key=GEMINI_API_KEY)
config = types.GenerateContentConfig(
    system_instruction="너는 디스코드의 친근한 채팅봇이야. 한국어로 짧게 대답하고, 표와 이모지는 쓰지 마."
)
chats = {}

intents = discord.Intents.default()
intents.message_content = True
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


bot.run(DISCORD_TOKEN)
