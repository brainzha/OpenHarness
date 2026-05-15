REPAIR_OUTPUT_CONTRACT = """
必须返回 JSON：

{
  "files": [
    {
      "path": "src/App.tsx",
      "content": "完整文件内容"
    }
  ],
  "commands": [],
  "verify_commands": [],
  "summary": "本次修复摘要"
}

字段要求：

- files 必须是 list
- commands 必须是 list
- verify_commands 必须是 list
- summary 必须是 string
- files 中必须返回完整文件内容
- 不要返回 diff
- 不要返回 patch
"""