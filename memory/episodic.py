import json
import os


class EpisodicMemory:
    def __init__(self, path="memory/episodes.json"):
        self.path = path

    def append(self, event: dict):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)

        history = []
        if os.path.exists(self.path):
            with open(self.path, "r", encoding="utf-8") as f:
                history = json.load(f)

        history.append(event)

        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=2)