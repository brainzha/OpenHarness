CODEGEN_OUTPUT_CONTRACT = """
返回 STRICT JSON ONLY：

{
  "files": [
    {
      "path": "src/App.tsx",
      "content": "完整文件内容"
    }
  ],
  "commands": [],
  "summary": "当前 batch 完成内容"
}

字段要求：

- files 必须是 list
- files 中每个对象必须包含 path 和 content
- content 必须是完整文件内容
- commands 必须是 list
- summary 必须是 string

禁止：

- Markdown
- 解释
- 代码块
- diff
- patch
- placeholder
- TODO
- 省略号
"""