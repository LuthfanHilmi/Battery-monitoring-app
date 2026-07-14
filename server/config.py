import os
import yaml

from dotenv import load_dotenv


def load_config(path="config.yaml"):
    load_dotenv()

    with open(path, "r") as f:
        cfg = yaml.safe_load(f)

    cfg["telegram"]["token"] = os.getenv("TELEGRAM_BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")

    user_ids = os.getenv("TELEGRAM_ALLOWED_USER_IDS", "")
    if user_ids:
        cfg["telegram"]["allowed_user_ids"] = [
            int(x.strip()) for x in user_ids.split(",") if x.strip()
        ]

    cfg["api"]["api_key"] = os.getenv("API_KEY", "")

    return cfg
