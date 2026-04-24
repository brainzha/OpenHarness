from tools.base import BaseTool


class FileTool(BaseTool):
    name = "file"

    def run(self, payload: dict):
        action = payload.get("action")
        path = payload.get("path")

        if action == "read":
            with open(path, "r", encoding="utf-8") as f:
                return f.read()

        if action == "write":
            content = payload.get("content", "")
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            return "write success"

        return "unsupported file action"