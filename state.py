class BotState:
    def __init__(self):
        self.history = {}

    def add_user_message(self, user_id, message):
        self.history.setdefault(user_id, []).append({"role": "user", "content": message})

    def add_assistant_message(self, user_id, message):
        self.history.setdefault(user_id, []).append({"role": "assistant", "content": message})

    def get_history(self, user_id):
        return self.history.get(user_id, [])
