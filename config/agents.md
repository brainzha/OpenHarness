
# Agent 行为规范
 
## 开发规则
1. 所有代码使用 TypeScript（strict 模式）
2. 新功能必须配套单元测试
3. 提交前运行 `npm test`
4. 每完成一个任务更新 PROGRESS.json
5. 组件使用函数式写法 + React Hooks
6. CSS 使用 CSS Modules（*.module.css）

## 项目结构
```
src/
  components/   # React 组件
  hooks/        # 自定义 Hook
  api/          # API 请求层
  types/        # TypeScript 类型定义
```
## Rule：禁止重复初始化已有项目

Failure:
Agent 每次启动都重新 initialize，
导致：

- AGENTS.md 被覆盖
- PROGRESS.json 丢失
- Git 历史断裂
- 重复执行旧任务

Required:
启动时必须：

1. 检查 workspace 是否存在
2. 若存在则进入 Resume 模式
3. 若不存在才允许 Initialize

Forbidden:
直接调用 initialize()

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