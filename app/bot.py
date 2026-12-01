"""Telegram-бот.

Запуск:
    export TELEGRAM_BOT_TOKEN=...          # від @BotFather
    export ALLOWED_USER_IDS=123456789      # ваш Telegram id (через кому, якщо кілька)
    python -m app.bot

Бот відповідає лише користувачам з ALLOWED_USER_IDS. Незнайомцю він повідомить
його id — допишіть його в ALLOWED_USER_IDS, якщо це ви.
"""
import logging
import os
from datetime import date, time
from zoneinfo import ZoneInfo

from telegram import BotCommand, Update
from telegram.ext import Application, CommandHandler, ContextTypes

from . import commands, db

log = logging.getLogger(__name__)
KYIV = ZoneInfo("Europe/Kyiv")


def allowed_ids() -> set[int]:
    raw = os.environ.get("ALLOWED_USER_IDS", "")
    return {int(x) for x in raw.replace(" ", "").split(",") if x}


def build(token: str, conn=None) -> Application:
    conn = conn or db.connect()
    allowed = allowed_ids()
    app = Application.builder().token(token).build()

    async def guard(update: Update) -> bool:
        uid = update.effective_user.id if update.effective_user else None
        if uid in allowed:
            return True
        if update.effective_message:
            await update.effective_message.reply_text(
                f"⛔ Доступ закрито. Ваш id: {uid} — додайте його в ALLOWED_USER_IDS.")
        return False

    async def help_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if await guard(update):
            await update.effective_message.reply_text(commands.HELP)

    def make(name: str):
        async def handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
            if await guard(update):
                text = commands.run(conn, name, ctx.args or [], date.today())
                await update.effective_message.reply_text(text)
        return handler

    app.add_handler(CommandHandler(["start", "help"], help_cmd))
    for name in commands.COMMANDS:
        app.add_handler(CommandHandler(name, make(name)))

    async def remind(ctx: ContextTypes.DEFAULT_TYPE):
        text = commands.run(conn, "expiring", ["3"], date.today())
        if text.startswith("⏰"):
            for uid in allowed:
                await ctx.bot.send_message(uid, text)

    async def post_init(application: Application):
        await application.bot.set_my_commands([
            BotCommand("pay", "якою карткою платити"),
            BotCommand("fuel", "де заправитись"),
            BotCommand("cbs", "активні кешбеки"),
            BotCommand("fuels", "знижки на пальне"),
            BotCommand("cards", "мої картки"),
            BotCommand("buy", "записати покупку"),
            BotCommand("expiring", "що скоро закінчується"),
            BotCommand("help", "усі команди"),
        ])

    app.post_init = post_init
    app.job_queue.run_daily(remind, time(9, 0, tzinfo=KYIV), name="expiring")
    return app


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Задайте TELEGRAM_BOT_TOKEN (токен від @BotFather)")
    if not allowed_ids():
        log.warning("ALLOWED_USER_IDS порожній — бот лише повідомлятиме id користувачам")
    build(token).run_polling()


if __name__ == "__main__":
    main()
