
class ToolSchema:
    def __init__(self, name, schema):
        self.name = name
        self.schema = schema


FILE_SCHEMA = ToolSchema(
    "file",
    {
        "action": ["read", "write"],
        "path": "string",
        "content": "optional"
    }
)