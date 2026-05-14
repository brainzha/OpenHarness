FORBIDDEN_COMMAND_RULES = [
    "禁止 npm create vite",
    "禁止 npx create-vite",
    "禁止 create-react-app",
    "禁止 yarn create",
    "禁止 pnpm create",
    "禁止任何 scaffold 命令",
    "禁止任何交互式命令",
    "禁止 sudo",
    "禁止 rm -rf",
]

CODEGEN_COMMAND_RULES = [
    "codegen 阶段默认 commands 返回 []",
    "只有当前 batch 必须执行命令时才返回 commands",
    "不要把验证命令放入 commands，例如不要返回 npm run build",
    *FORBIDDEN_COMMAND_RULES,
]

REPAIR_COMMAND_RULES = [
    "commands 只允许包含修复所必需的命令，例如 npm install xxx",
    "不要把验证命令放入 commands，例如不要返回 npm run build",
    "如果只需要改文件，commands 返回 []",
    *FORBIDDEN_COMMAND_RULES,
]