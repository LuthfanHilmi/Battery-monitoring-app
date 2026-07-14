import logging

from telegram.ext import ApplicationBuilder

from .handlers import Handlers

logger = logging.getLogger(__name__)


def setup_bot(config, storage, adb_manager):
    token = config["telegram"]["token"]
    if token == "YOUR_BOT_TOKEN_HERE":
        logger.warning("Telegram token not configured! Bot will not work.")

    app = ApplicationBuilder().token(token).build()

    handlers_obj = Handlers(storage, adb_manager, config)
    for handler in handlers_obj.get_handlers():
        app.add_handler(handler)

    return app
