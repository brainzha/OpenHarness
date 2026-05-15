# agent/prompts/contracts/codegen_contract.py

CODEGEN_OUTPUT_CONTRACT = """
返回 STRICT JSON ONLY。

JSON 结构必须是：

{
  "files": [
    {
      "path": "src/App.tsx",
      "content": "完整文件内容"
    }
  ],
  "commands": [],
  "verify_commands": [],
  "summary": "当前 batch 完成内容"
}

字段要求：
- files 必须是 list
- files 中每个对象必须包含 path 和 content
- path 必须是 string
- content 必须是 string
- commands 必须是 list
- verify_commands 必须是 list
- summary 必须是 string
"""