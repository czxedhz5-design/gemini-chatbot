import os
import asyncio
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


bot.run(DISCORD_TOKEN)
