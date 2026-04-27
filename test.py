_execute_step context 
    ## 项目规范（AGENTS.md）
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

    ## 项目目标（Goal）
    构建一个现代 Web 应用，技术栈：React 18 + TypeScript + Vite：
 
功能需求：
1. 用户认证（前端 mock：本地存储 token）
2. CRUD：创建、查看、编辑、删除
3. 按状态过滤（全部 / 未完成 / 已完成）
4. 深色 / 浅色模式切换
5. 拖拽排序（使用 HTML5 DnD API）
6. 本地持久化（localStorage）
 
UI 风格：
- 极简设计，黑白主色调
- 流畅的 CSS 过渡动画
- 响应式布局（支持移动端）
- 无障碍（ARIA 标签）
 
代码规范：
- TypeScript strict 模式
- CSS Modules
- 函数式组件 + Hooks
- 每个组件配套测试文件

    ## 已完成步骤（Completed Steps）

    无

    ## 当前项目文件树（Workspace Tree）

    当前为空项目

    请基于以上完整上下文继续开发，
    不要重复创建已有文件，
    不要重复实现已有逻辑，
    保持整个项目架构一致。
    
[Qwen] Model: qwen3.6-plus
[Qwen] Base URL: https://dashscope.aliyuncs.com/compatible-mode/v1

[Qwen Streaming Start]

^CTraceback (most recent call last):
  File "/home/kevin/develop/coding-agent/OpenHarness/main.py", line 64, in <module>
    main()
  File "/home/kevin/develop/coding-agent/OpenHarness/main.py", line 57, in main
    result = agent.run(goal)
  File "/home/kevin/develop/coding-agent/OpenHarness/agent/agent.py", line 411, in run
    result = self._execute_step(idx, step)
  File "/home/kevin/develop/coding-agent/OpenHarness/agent/agent.py", line 198, in _execute_step
    file_paths = self._generate_file_paths(step, context)
  File "/home/kevin/develop/coding-agent/OpenHarness/agent/agent.py", line 309, in _generate_file_paths
    llm_output = self.model.execute_task(
  File "/home/kevin/develop/coding-agent/OpenHarness/model/qwen.py", line 247, in execute_task
    return self.complete(
  File "/home/kevin/develop/coding-agent/OpenHarness/model/qwen.py", line 139, in complete
    return self._stream_complete(
  File "/home/kevin/develop/coding-agent/OpenHarness/model/qwen.py", line 185, in _stream_complete
    for chunk in response:
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/openai/_streaming.py", line 49, in __iter__
    for item in self._iterator:
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/openai/_streaming.py", line 62, in __stream__
    for sse in iterator:
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/openai/_streaming.py", line 53, in _iter_events
    yield from self._decoder.iter_bytes(self.response.iter_bytes())
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/openai/_streaming.py", line 297, in iter_bytes
    for chunk in self._iter_chunks(iterator):
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/openai/_streaming.py", line 308, in _iter_chunks
    for chunk in iterator:
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/httpx/_models.py", line 897, in iter_bytes
    for raw_bytes in self.iter_raw():
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/httpx/_models.py", line 951, in iter_raw
    for raw_stream_bytes in self.stream:
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/httpx/_client.py", line 153, in __iter__
    for chunk in self._stream:
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/httpx/_transports/default.py", line 127, in __iter__
    for part in self._httpcore_stream:
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/httpcore/_sync/connection_pool.py", line 407, in __iter__
    raise exc from None
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/httpcore/_sync/connection_pool.py", line 403, in __iter__
    for part in self._stream:
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/httpcore/_sync/http11.py", line 342, in __iter__
    raise exc
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/httpcore/_sync/http11.py", line 334, in __iter__
    for chunk in self._connection._receive_response_body(**kwargs):
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/httpcore/_sync/http11.py", line 203, in _receive_response_body
    event = self._receive_event(timeout=timeout)
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/httpcore/_sync/http11.py", line 217, in _receive_event
    data = self._network_stream.read(
  File "/home/kevin/develop/coding-agent/venv/lib/python3.10/site-packages/httpcore/_backends/sync.py", line 128, in read
    return self._sock.recv(max_bytes)
  File "/usr/lib/python3.10/ssl.py", line 1288, in recv
    return self.read(buflen)
  File "/usr/lib/python3.10/ssl.py", line 1161, in read
    return self._sslobj.read(len)
KeyboardInterrupt