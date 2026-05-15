PLAN_OUTPUT_RULES = [
    "只输出严格 JSON",
    "不要输出解释",
    "不要输出 Markdown",
    "不要使用 ``` 包裹 JSON",
    "不生成具体文件内容",
    "不生成代码内容",
    "不生成交互式命令",
    "禁止 npm create vite",
    "禁止 npx create-vite",
    "禁止 create-react-app",
    "outputs 必须位于 ./webapp 下",
    "depends_on 必须形成合法 DAG",
]

CODEGEN_OUTPUT_RULES = [
    "只输出 JSON",
    "不要输出 Markdown",
    "不要输出解释性文本",
    "不要使用 ``` 包裹 JSON",
    "files 中必须返回完整文件内容",
    "禁止 placeholder",
    "禁止 TODO",
    "禁止省略号",
    "禁止 diff",
    "禁止 patch",
]

REPAIR_OUTPUT_RULES = [
    "只输出 JSON",
    "不要输出 Markdown",
    "不要解释",
    "不要使用 ``` 包裹 JSON",
    "只修复当前失败",
    "不要重写整个项目",
    "不要修改与错误无关的文件",
    "files 中必须返回完整文件内容",
]

STRICT_JSON_RULES = [
    "只返回 JSON",
    "不要返回 Markdown",
    "不要使用 ```json",
    "不要在 JSON 外输出任何内容",
]

NO_DIFF_RULES = [
    "不要返回 diff",
    "不要返回 patch",
    "不要返回 unified diff",
]

NO_PLACEHOLDER_RULES = [
    "不要返回 TODO",
    "不要返回 placeholder",
    "不要返回省略号",
    "不要返回 'same as before'",
    "content 必须是完整文件内容",
]