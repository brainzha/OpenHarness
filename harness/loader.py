import json

class ConfigLoader:
    def __init__(self, agents_path, rules_path):
        self.agents_path = agents_path
        self.rules_path = rules_path

    def load(self):
        with open(self.agents_path, "r", encoding="utf-8") as f:
            agents_md = f.read()

        with open(self.rules_path, "r", encoding="utf-8") as f:
            rules_json = json.load(f)

        return {
            "agents": agents_md,
            "rules": rules_json
        }