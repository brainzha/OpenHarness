# AGENTS.md

## 技术栈
- React 18 + TypeScript strict
- Vite 构建
- CSS Modules
- Vitest 测试

## 代码规范
- 禁止使用 any
- 组件必须有 Props 类型定义
- 文件命名：PascalCase 组件，camelCase 工具函数

## 项目结构
根目录为：./webapp
src/
  components/   # UI 组件
  hooks/        # 自定义 Hooks
  api/          # Mock API 层
  types/        # 类型定义

## 注意事项
- 所有组件必须支持深色模式
- 必须添加 ARIA 标签
- localStorage key 统一使用 "Harness-Agent-" 前缀

## Rule: 所有长时间命令必须使用 timeout

Failure:
Agent 执行 npm install 时无限卡死，
无法判断是网络问题还是依赖错误。

Required:
所有命令必须：

- timeout
- capture stdout/stderr
- non-interactive mode
- fail fast

Forbidden:

subprocess.run(cmd)

Required:

subprocess.run(
    cmd,
    timeout=300,
    capture_output=True,
    text=True
)

## Rule：文件系统读取必须安全（Safe File I/O Policy）

### Failure
Agent 在读取 workspace 时直接遍历所有文件并使用 UTF-8 解码，导致：

- UnicodeDecodeError
- 二进制文件读取崩溃
- node_modules 污染 context
- .git / dist 等无意义内容进入上下文

---

### Required

文件读取必须遵循以下规则：

1. 必须跳过以下目录：
   - node_modules
   - .git
   - dist
   - build
   - __pycache__

2. 必须只读取文本文件（text-safe files）

3. 必须具备 encoding fallback：
   - utf-8
   - utf-16
   - latin-1（兜底）

4. 读取失败必须 fail-safe（忽略，不中断流程）

---

### Forbidden

直接执行：

```python
f.read()