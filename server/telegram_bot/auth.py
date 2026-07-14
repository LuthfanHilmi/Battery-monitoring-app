def check_auth(update, allowed_ids):
    user = update.effective_user
    if not user or user.id not in allowed_ids:
        return False
    return True
