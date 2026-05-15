# agent/prompts/guards/codegen_rules.py

CODEGEN_FILE_RULES = [
    "files 中每个文件都必须返回完整文件内容",
    "path 必须是项目内相对路径",
    "不要写入项目目录之外的文件",
    "不要生成空文件，除非任务明确要求",
    "不要删除已有功能",
]

CODEGEN_COMMAND_RULES = [
    "commands 只允许包含当前 batch 必需的安装、初始化或生成命令",
    "如果只需要写文件，commands 返回 []",
    "不要把验证命令放入 commands",
    "不要在 commands 中返回 npm run build、npm test、pytest 这类验证命令",
]