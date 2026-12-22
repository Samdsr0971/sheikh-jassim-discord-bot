"""Sheikh Jassim - official Discord bot (first testable version).

Honest scope of this version:
- Replies in Persian only when mentioned or when an explicit command is used.
- Can join / leave the caller's voice channel.
- Can speak a short Persian phrase in voice (experimental, free TTS).
- It does NOT hear voice and does NOT hold a live voice conversation.
- Text replies are fixed phrases for now; the bot is not yet connected
  to Muse's conversation brain.

Privacy:
- The bot token is read only from the DISCORD_BOT_TOKEN environment
  variable. It is never hard-coded and must never be sent in chat.
- Message content is never stored and never written to logs.
"""

import asyncio
import logging
import os
import sys
import tempfile
import wave
from pathlib import Path

import discord
from discord.ext import commands

try:
    from piper import PiperVoice
except ImportError:  # local TTS is optional; the rest of the bot still runs.
    PiperVoice = None

try:
    import edge_tts
except ImportError:  # fallback TTS is optional too.
    edge_tts = None

TOKEN_ENV_VAR = "DISCORD_BOT_TOKEN"
COMMAND_PREFIX = "!"
MAX_SPEAK_CHARS = 180
# Local, free Persian TTS (Piper). Model file lives next to bot.py in
# voices/ unless SHEIKH_TTS_MODEL points elsewhere.
TTS_MODEL_PATH = Path(
    os.environ.get(
        "SHEIKH_TTS_MODEL",
        Path(__file__).parent / "voices" / "fa_IR-gyro-medium.onnx",
    )
)
EDGE_TTS_VOICE = "fa-IR-FaridNeural"  # free fallback if Piper is unavailable

_piper_voice = None

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("sheikh-jassim")

HELP_TEXT = (
    "سلام رضا، من شیخ جاسمم. دستورهام این‌هاست:\n"
    "`!سلام` — سلام و احوال‌پرسی\n"
    "`!کمک` — همین راهنما\n"
    "`!بیا` — میام توی کانال ویس تو\n"
    "`!بگو <متن>` — متن کوتاه رو توی ویس می‌خونم (آزمایشی)\n"
    "`!برو` — از کانال ویس می‌رم بیرون\n"
    "اگه منشنم کنی هم جواب می‌دم. فعلاً صدای ویس رو نمی‌شنوم و "
    "گفت‌وگوی زنده صوتی ندارم."
)


def build_intents() -> discord.Intents:
    """Least-privilege intents.

    Only Message Content is enabled on top of the defaults, because
    prefix commands and mentions need the text of the message that
    triggered them. Presence and Server Members stay off.
    """
    intents = discord.Intents.default()
    intents.message_content = True
    intents.presences = False
    intents.members = False
    return intents


bot = commands.Bot(
    command_prefix=COMMAND_PREFIX,
    intents=build_intents(),
    help_command=None,
)


@bot.event
async def on_ready() -> None:
    log.info("Logged in as %s (id=%s)", bot.user, bot.user.id if bot.user else "?")


@bot.event
async def on_message(message: discord.Message) -> None:
    if message.author.bot:
        return

    ctx = await bot.get_context(message)
    if ctx.valid:
        await bot.process_commands(message)
        return

    if bot.user is not None and bot.user in message.mentions:
        text = message.content.lower()
        if "سلام" in text:
            await message.reply("سلام رضا، شیخ جاسم اینجاست. `!کمک` رو بزن تا دستورهام رو ببینی.")
        else:
            await message.reply(
                "جانم رضا، شیخ جاسمم. فعلاً با دستورها کار می‌کنم؛ `!کمک` رو بزن."
            )


@bot.command(name="سلام", aliases=["salam", "hello"])
async def salam(ctx: commands.Context) -> None:
    await ctx.reply("سلام رضا، عفیه علیک. شیخ جاسم در خدمته.")


@bot.command(name="کمک", aliases=["help"])
async def komak(ctx: commands.Context) -> None:
    await ctx.reply(HELP_TEXT)


def load_opus_if_needed() -> None:
    if discord.opus.is_loaded():
        return
    for name in ("libopus.so.0", "opus", "libopus-0.dll"):
        try:
            discord.opus.load_opus(name)
            return
        except Exception:
            continue


def synthesize_piper(text: str, out_path: str) -> bool:
    """Local free Persian TTS. Returns False if Piper/model unavailable."""
    global _piper_voice
    if PiperVoice is None or not TTS_MODEL_PATH.exists():
        return False
    if _piper_voice is None:
        _piper_voice = PiperVoice.load(str(TTS_MODEL_PATH))
    with wave.open(out_path, "wb") as wav_file:
        _piper_voice.synthesize_wav(text, wav_file)
    return True


async def ensure_voice(ctx: commands.Context) -> discord.VoiceClient | None:
    """Join (or move to) the caller's voice channel. None on failure."""
    if ctx.author.voice is None or ctx.author.voice.channel is None:
        await ctx.reply("رضا اول خودت وارد یه کانال ویس شو، بعد بگو `!بیا`.")
        return None

    load_opus_if_needed()
    channel = ctx.author.voice.channel
    voice_client = ctx.voice_client
    try:
        if voice_client is None:
            voice_client = await channel.connect()
        elif voice_client.channel != channel:
            await voice_client.move_to(channel)
    except (discord.ClientException, asyncio.TimeoutError, OSError) as exc:
        log.warning("Voice connect failed: %s", type(exc).__name__)
        await ctx.reply("نتونستم وارد کانال ویس بشم. دسترسی Connect و Speak بات رو چک کن.")
        return None
    return voice_client


@bot.command(name="بیا", aliases=["join"])
async def bia(ctx: commands.Context) -> None:
    voice_client = await ensure_voice(ctx)
    if voice_client is not None:
        await ctx.reply(f"اومدم توی کانال ویس «{voice_client.channel.name}»، رضا.")


@bot.command(name="برو", aliases=["leave"])
async def boro(ctx: commands.Context) -> None:
    if ctx.voice_client is None:
        await ctx.reply("من الان توی هیچ کانال ویسی نیستم رضا.")
        return
    await ctx.voice_client.disconnect()
    await ctx.reply("رفتم بیرون از ویس. هر وقت صدام کردی میام.")


@bot.command(name="بگو", aliases=["speak"])
@commands.cooldown(1, 10, commands.BucketType.user)
async def begoo(ctx: commands.Context, *, text: str = "") -> None:
    """Experimental: speak a short Persian phrase in voice via free TTS."""
    text = text.strip()
    if not text:
        await ctx.reply("چی بگم رضا؟ مثال: `!بگو سلام رضا، شیخ جاسم اینجاست`")
        return
    if len(text) > MAX_SPEAK_CHARS:
        await ctx.reply(f"متنت طولانیه رضا؛ حداکثر {MAX_SPEAK_CHARS} حرف بگو.")
        return
    voice_client = await ensure_voice(ctx)
    if voice_client is None:
        return
    if voice_client.is_playing():
        await ctx.reply("یه لحظه صبر کن رضا، دارم حرف می‌زنم.")
        return

    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    tmp_path = tmp.name
    tmp.close()
    made = False
    try:
        # Primary: local free Piper TTS (no network, no paid service).
        made = await asyncio.to_thread(synthesize_piper, text, tmp_path)
    except Exception as exc:
        log.warning("Piper TTS failed: %s", type(exc).__name__)
    if not made and edge_tts is not None:
        # Fallback: free Edge TTS over the network (experimental).
        try:
            proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
            communicate = edge_tts.Communicate(text, EDGE_TTS_VOICE, proxy=proxy)
            await communicate.save(tmp_path)
            made = True
        except Exception as exc:  # network/TTS service failure
            log.warning("Edge TTS failed: %s", type(exc).__name__)
    if not made:
        os.unlink(tmp_path)
        await ctx.reply("صدا ساخته نشد رضا؛ بخش تبدیل متن به صدا جواب نداد. دوباره امتحان کن.")
        return

    def cleanup(_error: Exception | None) -> None:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    try:
        voice_client.play(discord.FFmpegPCMAudio(tmp_path), after=cleanup)
    except (discord.ClientException, OSError) as exc:
        log.warning("Voice playback failed: %s", type(exc).__name__)
        cleanup(None)
        await ctx.reply("پخش صدا نشد رضا؛ ffmpeg یا دسترسی Speak رو چک کن.")


@bot.event
async def on_command_error(ctx: commands.Context, error: commands.CommandError) -> None:
    if isinstance(error, commands.CommandNotFound):
        return  # stay quiet for unknown commands / other bots' prefixes
    if isinstance(error, commands.CommandOnCooldown):
        await ctx.reply(f"یه کم صبر کن رضا، {error.retry_after:.0f} ثانیه دیگه دوباره بگو.")
        return
    log.warning("Command error: %s", type(error).__name__)
    await ctx.reply("یه مشکلی پیش اومد رضا، دوباره امتحان کن.")


def main() -> int:
    token = os.environ.get(TOKEN_ENV_VAR, "").strip()
    if not token:
        print(
            f"خطا: متغیر محیطی {TOKEN_ENV_VAR} تنظیم نشده. "
            "توکن بات رو فقط از راه امن به‌صورت متغیر محیطی بده؛ "
            "هرگز توی چت یا داخل فایل ننویسش.",
            file=sys.stderr,
        )
        return 1
    bot.run(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
