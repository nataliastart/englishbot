"""
Real English Learning Telegram Bot
Powered by Google Gemini AI (FREE)
"""

import os
import json
import random
import logging
from google import genai

from dotenv import load_dotenv
load_dotenv()

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ── Setup Gemini ──────────────────────────────────────────────────────────────
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]

# ── In-memory user state ──────────────────────────────────────────────────────
user_state: dict = {}
LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2"]


def get_state(user_id: int) -> dict:
    if user_id not in user_state:
        user_state[user_id] = {"level": "B1", "history": [], "quiz_answer": None}
    return user_state[user_id]


# ── Gemini helper ─────────────────────────────────────────────────────────────

def ask_gemini(prompt: str) -> str:
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        return response.text.strip()
    except Exception as e:
        logger.error(f"Gemini error: {e}")
        return "Sorry, I had trouble generating a response. Please try again!"


# ── Lesson generators ─────────────────────────────────────────────────────────

def generate_vocab(level: str) -> str:
    return ask_gemini(
        f"You are a friendly English teacher. Give a vocabulary lesson for level {level}. "
        "Pick ONE interesting, real-world word. Include:\n"
        "1. Word + pronunciation (IPA)\n"
        "2. Part of speech\n"
        "3. Clear definition\n"
        "4. Two natural example sentences\n"
        "5. A memory tip or collocations\n"
        "Use emojis to make it visually engaging. Respond ONLY with the lesson."
    )


def generate_idiom(level: str) -> str:
    return ask_gemini(
        f"You are a friendly English teacher. Teach ONE English idiom or phrase for level {level}. Include:\n"
        "1. The idiom/phrase\n"
        "2. Meaning in plain English\n"
        "3. Origin or fun fact (1 sentence)\n"
        "4. Two example sentences showing real usage\n"
        "5. A similar idiom to expand vocabulary\n"
        "Use emojis. Respond ONLY with the lesson."
    )


def generate_grammar_quiz(level: str) -> tuple[str, str, list[str]]:
    raw = ask_gemini(
        f"You are an English teacher. Create a grammar quiz question for level {level}. "
        "Return ONLY valid JSON with keys: question (str), options (list of 4 str), correct (str). "
        "The correct value must exactly match one of the options. No markdown, no extra text."
    )
    try:
        clean = raw.replace("```json", "").replace("```", "").strip()
        data = json.loads(clean)
        options = data["options"]
        random.shuffle(options)
        return data["question"], data["correct"], options
    except Exception:
        return (
            "Choose the correct sentence:",
            "She doesn't know the answer.",
            [
                "She doesn't know the answer.",
                "She don't know the answer.",
                "She not know the answer.",
                "She doesn't knows the answer.",
            ],
        )


# ── Handlers ──────────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    get_state(user.id)

    keyboard = [
        [InlineKeyboardButton("📖 Word of the Day", callback_data="vocab")],
        [InlineKeyboardButton("💬 Idiom of the Day", callback_data="idiom")],
        [InlineKeyboardButton("🧠 Grammar Quiz", callback_data="quiz")],
        [InlineKeyboardButton("🗣️ Practice Conversation", callback_data="chat")],
        [InlineKeyboardButton("⚙️ Set My Level", callback_data="set_level")],
    ]

    await update.message.reply_text(
        f"👋 Hello, {user.first_name}! Welcome to *Real English Bot*!\n\n"
        "I'll help you learn *real, natural English* — the kind native speakers actually use.\n\n"
        "Choose what you'd like to do:",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "📚 *Real English Bot — Commands*\n\n"
        "/start — Main menu\n"
        "/vocab — Word of the day\n"
        "/idiom — Idiom of the day\n"
        "/quiz — Grammar quiz\n"
        "/chat — Practice conversation with AI\n"
        "/level — Set your English level\n"
        "/help — Show this message",
        parse_mode="Markdown",
    )


async def vocab_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message or update.callback_query.message
    state = get_state(update.effective_user.id)
    await msg.reply_text("📖 Loading your word of the day…")
    lesson = generate_vocab(state["level"])
    await msg.reply_text(lesson)


async def idiom_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message or update.callback_query.message
    state = get_state(update.effective_user.id)
    await msg.reply_text("💬 Loading your idiom of the day…")
    lesson = generate_idiom(state["level"])
    await msg.reply_text(lesson)


async def quiz_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message or update.callback_query.message
    user_id = update.effective_user.id
    state = get_state(user_id)

    await msg.reply_text("🧠 Generating your quiz question…")
    question, correct, options = generate_grammar_quiz(state["level"])
    state["quiz_answer"] = correct

    keyboard = [[InlineKeyboardButton(opt, callback_data=f"ans:{opt}")] for opt in options]
    await msg.reply_text(
        f"*Grammar Quiz* (Level {state['level']})\n\n{question}",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def set_level_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message or update.callback_query.message
    keyboard = [
        [InlineKeyboardButton(lv, callback_data=f"level:{lv}") for lv in LEVELS[:3]],
        [InlineKeyboardButton(lv, callback_data=f"level:{lv}") for lv in LEVELS[3:]],
    ]
    await msg.reply_text(
        "⚙️ *Choose your English level:*\n\n"
        "A1–A2 = Beginner | B1–B2 = Intermediate | C1–C2 = Advanced",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def chat_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message or update.callback_query.message
    state = get_state(update.effective_user.id)
    state["mode"] = "chat"
    await msg.reply_text(
        "🗣️ *Conversation Practice Mode*\n\n"
        "Just type anything in English! I'll respond naturally and gently correct mistakes.\n\n"
        "Type /start to go back to the menu.",
        parse_mode="Markdown",
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    state = get_state(user_id)
    text = update.message.text

    history = state.get("history", [])

    # Build conversation context from history
    history_text = ""
    for entry in history[-6:]:
        history_text += f"{entry['role'].capitalize()}: {entry['content']}\n"

    prompt = (
        f"You are a friendly English conversation partner and teacher. "
        f"The student's level is {state['level']}. "
        "Respond naturally to what they say. If they make grammar or vocabulary mistakes, "
        "gently point them out AFTER your natural response using a 💡 tip. "
        "Keep responses concise and encouraging.\n\n"
        f"{history_text}"
        f"Student: {text}\nTeacher:"
    )

    reply = ask_gemini(prompt)

    history.append({"role": "student", "content": text})
    history.append({"role": "teacher", "content": reply})
    state["history"] = history[-10:]

    await update.message.reply_text(reply)


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data
    user_id = update.effective_user.id
    state = get_state(user_id)

    if data == "vocab":
        await vocab_command(update, context)
    elif data == "idiom":
        await idiom_command(update, context)
    elif data == "quiz":
        await quiz_command(update, context)
    elif data == "chat":
        await chat_mode(update, context)
    elif data == "set_level":
        await set_level_command(update, context)
    elif data.startswith("level:"):
        level = data.split(":")[1]
        state["level"] = level
        await query.message.reply_text(
            f"✅ Level set to *{level}*! All lessons will now be tailored for you.",
            parse_mode="Markdown",
        )
    elif data.startswith("ans:"):
        answer = data.split("ans:")[1]
        correct = state.get("quiz_answer")
        if correct is None:
            await query.message.reply_text("Please start a new quiz with /quiz.")
            return

        if answer == correct:
            explanation = ask_gemini(
                f"The correct answer is: '{correct}'. Give a 1-2 sentence explanation of WHY this is correct grammar. Be encouraging and concise."
            )
            await query.message.reply_text(
                f"✅ *Correct!* Well done!\n\n{explanation}",
                parse_mode="Markdown",
            )
        else:
            explanation = ask_gemini(
                f"A student chose '{answer}' but the correct answer is '{correct}'. "
                "Explain in 2 sentences why the chosen answer is wrong and why the correct one is right. Be kind."
            )
            await query.message.reply_text(
                f"❌ Not quite! The correct answer is:\n*{correct}*\n\n{explanation}",
                parse_mode="Markdown",
            )
        state["quiz_answer"] = None


# ── Daily push notifications ──────────────────────────────────────────────────

async def send_daily_lesson(app: Application) -> None:
    for user_id, state in user_state.items():
        try:
            lesson = generate_vocab(state.get("level", "B1"))
            await app.bot.send_message(
                chat_id=user_id,
                text=f"🌅 *Good morning! Your daily English lesson:*\n\n{lesson}",
                parse_mode="Markdown",
            )
        except Exception as e:
            logger.warning(f"Could not send daily lesson to {user_id}: {e}")


# ── Main ──────────────────────────────────────────────────────────────────────

async def post_init(app: Application) -> None:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(send_daily_lesson, trigger="cron", hour=9, minute=0, args=[app])
    scheduler.start()
    logger.info("Scheduler started.")


def main() -> None:
    app = Application.builder().token(TELEGRAM_TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("vocab", vocab_command))
    app.add_handler(CommandHandler("idiom", idiom_command))
    app.add_handler(CommandHandler("quiz", quiz_command))
    app.add_handler(CommandHandler("chat", chat_mode))
    app.add_handler(CommandHandler("level", set_level_command))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("Bot is running…")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()