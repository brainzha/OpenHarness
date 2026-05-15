# agent/prompts/guards/command_rules.py

FORBIDDEN_COMMAND_RULES = [
    "禁止执行 scaffold / 初始化项目命令，例如 npm create vite、npx create-vite、create-react-app、yarn create、pnpm create",
    "禁止执行任何交互式命令",
    "禁止执行需要 sudo / 管理员权限的命令",
    "禁止执行危险删除命令，例如 rm -rf",
    "禁止执行会清空、覆盖或重置整个项目的命令",
]

INSTALL_COMMAND_RULES = [
    "只有在确实缺少依赖时，才允许返回安装命令",
    "安装命令必须是非交互式的",
    "安装命令必须只安装必要依赖",
    "不要重复安装 package.json 中已经存在的依赖",
]

VERIFY_COMMAND_RULES = [
    "验证命令不要放入 commands",
    "验证命令应放入 verify_commands",
    "例如 npm run build、npm test、python -m pytest 都属于验证命令",
]

CODEGEN_COMMAND_RULES = [
    "codegen 阶段默认 commands 返回 []",
    "只有当前 batch 必须执行命令时才返回 commands",
    "不要在 codegen 阶段执行项目 scaffold / 初始化命令",
    *INSTALL_COMMAND_RULES,
    *VERIFY_COMMAND_RULES,
    *FORBIDDEN_COMMAND_RULES,
]

REPAIR_COMMAND_RULES = [
    "repair 阶段默认 commands 返回 []",
    "commands 只允许包含修复本身必需的命令，例如安装缺失依赖",
    "如果只需要改文件，commands 返回 []",
    *INSTALL_COMMAND_RULES,
    *VERIFY_COMMAND_RULES,
    *FORBIDDEN_COMMAND_RULES,
]