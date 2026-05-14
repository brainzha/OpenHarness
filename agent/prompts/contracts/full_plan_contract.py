FULL_PLAN_CONTRACT = """
请返回严格 JSON：

{
  "version": 1,
  "data": [
    {
      "id": "project_structure",
      "name": "生成项目结构",
      "description": "当前节点的目标描述",
      "type": "project_structure",
      "executor": "codegen",
      "command": [],
      "depends_on": [],
      "outputs": [
        "./webapp/package.json"
      ]
    }
  ]
}

每个节点必须包含：

- id
- name
- description
- type
- executor
- command
- depends_on
- outputs

executor 只能是：

- shell
- codegen
- test
- noop

字段要求：

- codegen 节点 command 必须为 []
- shell/test 节点 command 必须为 list
- noop 节点 command 必须为 []
- outputs 必须位于 ./webapp 下
- depends_on 只能引用已有节点 id
- depends_on 不能引用自己
- 不允许循环依赖
"""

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
  "summary": "本次修复摘要"
}

字段要求：

- files 必须是 list
- commands 必须是 list
- summary 必须是 string
- files 中必须返回完整文件内容
- 不要返回 diff
- 不要返回 patch
"""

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


