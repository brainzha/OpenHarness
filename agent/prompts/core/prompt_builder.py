from typing import List, Optional


class PromptBuilder:
    def __init__(self):
        self.sections: List[str] = []

    def add_section(self, title: str, content: Optional[str]):
        if not content:
            return self

        self.sections.append(
            f"""
==================================================
# {title}
==================================================

{content.strip()}
""".strip()
        )
        return self

    def add_rules(self, title: str, rules: List[str]):
        if not rules:
            return self

        content = "\n".join(f"- {rule}" for rule in rules)
        return self.add_section(title, content)

    def render(self) -> str:
        return "\n\n".join(self.sections).strip()