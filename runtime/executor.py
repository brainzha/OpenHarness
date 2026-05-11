import json
import re


class NodeExecutor:
    """
    Runtime 层：执行单个 DAG Node。

    职责：
    - shell/test: 转成 bash action，交给 Sandbox
    - codegen: 调 ExecuteAgent 生成 files/commands，再转成 Sandbox action
    - 不负责 prompt 构建
    - 不直接写文件
    """

    def __init__(self, sandbox, execute_agent=None,resume_manager=None, codegen_batch_size=1):
        self.sandbox = sandbox
        self.execute_agent = execute_agent
        self.resume_manager = resume_manager
        self.codegen_batch_size = codegen_batch_size

    def execute(self, node):
        step = node.step
        node_id = step.get("id")
        executor = step.get("executor")

        print(f"[NodeExecutor] execute node={node_id}, executor={executor}")

        if executor == "shell":
            result =  self._execute_shell(node)

        if executor == "test":
            result =  self._execute_shell(node)

        if executor == "codegen":
            result =  self._execute_codegen(node)

        if executor == "noop":
            return {
                "success": True,
                "node_id": node_id,
                "message": "noop",
            }
        if result["success"]:
            self.resume_manager.mark_node_completed(
                node_id=node_id,
                result_data=result,
            )
        else:
            self.resume_manager.mark_node_failed(
                node_id=node_id,
                error=result.get("error"),
            )
        return result

    def _execute_shell(self, node):
        step = node.step
        node_id = step["id"]
        commands = step.get("command", [])

        if isinstance(commands, str):
            commands = [commands]

        if not commands:
            return {
                "success": True,
                "node_id": node_id,
                "message": "no command",
                "results": [],
            }

        results = []

        for command in commands:
            print(f"[NodeExecutor] shell node={node_id}: {command}")

            res = self.sandbox.apply({
                "type": "bash",
                "command": command,
                "cwd": ".",
                "files": [],
            })

            result_dict = self._result_to_dict(res)
            results.append(result_dict)

            if result_dict.get("returncode", 1) != 0:
                return {
                    "success": False,
                    "node_id": node_id,
                    "error": result_dict.get("stderr", "shell command failed"),
                    "results": results,
                }

        return {
            "success": True,
            "node_id": node_id,
            "results": results,
        }

    def _execute_codegen(self, node):
        step = node.step
        node_id = step["id"]

        if self.execute_agent is None:
            return {
                "success": False,
                "node_id": node_id,
                "error": "execute_agent is required for codegen executor",
            }
        if self.resume_manager:
            self.resume_manager.mark_node_running(
                node_id=node_id,
                executor="codegen",
            )
            
        outputs = step.get("outputs", [])
        
        completed_files = []
        print(f"[NodeExecutor] _execute_codegen outputs {outputs} {self.resume_manager}")
        if self.resume_manager:
            completed_files = self.resume_manager.get_completed_files(node_id)
            print(f"[NodeExecutor] completed_files {completed_files} node id {node_id}")
        outputs = self._filter_completed_outputs(
            outputs=outputs,
            completed_files=completed_files,
        )
        
        if not outputs:
            if self.resume_manager:
                self.resume_manager.mark_node_completed(node_id)

            return {
                "success": True,
                "node_id": node_id,
                "message": "all files already completed",
                "files": completed_files,
            }
        
        
        batches = self._split_outputs(outputs, self.codegen_batch_size)

        all_files = []
        all_results = []

        for batch_index, batch_outputs in enumerate(batches):
            print(
                f"[NodeExecutor] codegen node={node_id} "
                f"batch={batch_index + 1}/{len(batches)}"
            )
            if self.resume_manager:
                self.resume_manager.mark_batch_started(
                    node_id=node_id,
                    batch_outputs=[
                        self._normalize_file_path(p)
                        for p in batch_outputs
                    ],
                )
            batch_step = dict(step)
            batch_step["outputs"] = batch_outputs
            batch_step["description"] = (
                f"{step.get('description', '')}\n\n"
                f"当前只生成以下文件：\n"
                + "\n".join(f"- {p}" for p in batch_outputs)
            )

            workspace_tree = ""
            if hasattr(self.sandbox, "get_workspace_tree"):
                workspace_tree = self.sandbox.get_workspace_tree()

            try:
                response = self.execute_agent.generate_codegen(
                    step=batch_step,
                    workspace_tree=workspace_tree,
                )
            except Exception as e:
                return {
                    "success": False,
                    "node_id": node_id,
                    "error": f"execute_agent failed at batch {batch_index}: {e}",
                    "completed_files": all_files,
                    "batch_outputs": batch_outputs,
                }

            try:
                result = self._parse_json_response(response)
            except Exception as e:
                return {
                    "success": False,
                    "node_id": node_id,
                    "error": f"JSON parse failed at batch {batch_index}: {e}",
                    "raw_response": response,
                    "completed_files": all_files,
                    "batch_outputs": batch_outputs,
                }

            files = result.get("files", [])
            commands = result.get("commands", [])

            file_result = self._apply_files_action(
                node_id=node_id,
                files=files,
            )

            if not file_result["success"]:
                error = file_result.get("error", "write files failed")
                if self.resume_manager:
                    self.resume_manager.mark_node_failed(
                        node_id=node_id,
                        error=error,
                        failed_files=batch_outputs,
                    )
                return {
                    "success": False,
                    "node_id": node_id,
                    "error": error,
                    "completed_files": all_files,
                    "batch_outputs": batch_outputs,
                    "file_result": file_result,
                }

            written_files = file_result.get("files", [])

            if self.resume_manager:
                self.resume_manager.mark_files_completed(
                    node_id=node_id,
                    files=written_files,
                )

            all_files.extend(written_files)
            all_results.append(file_result)

            command_result = self._apply_commands(
                node_id=node_id,
                commands=commands,
            )

            if not command_result["success"]:
                return {
                    "success": False,
                    "node_id": node_id,
                    "error": command_result.get("error", "commands failed"),
                    "completed_files": all_files,
                    "batch_outputs": batch_outputs,
                    "command_result": command_result,
                }

        return {
            "success": True,
            "node_id": node_id,
            "files": all_files,
            "batch_count": len(batches),
            "results": all_results,
        }
        
    def _filter_completed_outputs(self, outputs, completed_files):
        """
        过滤已经成功生成的文件，避免重复生成
        """

        completed_set = {
            self._normalize_file_path(path)
            for path in completed_files
        }

        pending_outputs = []

        for path in outputs:
            normalized = self._normalize_file_path(path)

            if normalized in completed_set:
                print(f"[NodeExecutor] skip completed file: {path}")
                continue

            pending_outputs.append(path)

        return pending_outputs

    def _split_outputs(self, outputs, batch_size):
        if not outputs:
            return [[]]

        return [
            outputs[i:i + batch_size]
            for i in range(0, len(outputs), batch_size)
        ]

    def _apply_files_action(self, node_id, files):
        """
        将 codegen 返回的 files 转交给 Sandbox 写入。

        兼容你当前 Sandbox.apply(action) 的结构：
        {
            "type": "bash",
            "files": [...],
            "command": "",
            "cwd": "./webapp"
        }
        """

        if not files:
            return {
                "success": True,
                "node_id": node_id,
                "message": "no files",
                "files": [],
            }

        normalized_files = []

        for file_item in files:
            if not isinstance(file_item, dict):
                return {
                    "success": False,
                    "node_id": node_id,
                    "error": f"file item must be dict: {file_item}",
                }

            path = file_item.get("path")
            content = file_item.get("content")

            if not path:
                return {
                    "success": False,
                    "node_id": node_id,
                    "error": f"missing file path: {file_item}",
                }

            if content is None:
                return {
                    "success": False,
                    "node_id": node_id,
                    "error": f"missing file content: {path}",
                }

            normalized_files.append({
                "path": self._normalize_file_path(path),
                "content": content,
            })

        res = self.sandbox.apply({
            "type": "bash",
            "files": normalized_files,
            "command": "",
            "cwd": "./webapp",
        })

        result_dict = self._result_to_dict(res)

        if result_dict.get("returncode", 0) != 0:
            return {
                "success": False,
                "node_id": node_id,
                "error": result_dict.get("stderr", "write files failed"),
                "result": result_dict,
                "files": [f["path"] for f in normalized_files],
            }

        return {
            "success": True,
            "node_id": node_id,
            "result": result_dict,
            "files": [f["path"] for f in normalized_files],
        }

    def _apply_commands(self, node_id, commands):
        if not commands:
            return {
                "success": True,
                "node_id": node_id,
                "message": "no commands",
                "results": [],
            }

        results = []

        for command in commands:
            if not command:
                continue

            print(f"[NodeExecutor] codegen command node={node_id}: {command}")

            res = self.sandbox.apply({
                "type": "bash",
                "command": command,
                "cwd": ".",
                "files": [],
            })

            result_dict = self._result_to_dict(res)
            results.append(result_dict)

            if result_dict.get("returncode", 1) != 0:
                return {
                    "success": False,
                    "node_id": node_id,
                    "error": result_dict.get("stderr", "command failed"),
                    "results": results,
                }

        return {
            "success": True,
            "node_id": node_id,
            "results": results,
        }

    def _normalize_file_path(self, path):
        """
        返回相对 ./webapp 的路径，交给 Sandbox 在 cwd=./webapp 下写入。

        支持：
        - src/App.tsx
        - ./src/App.tsx
        - webapp/src/App.tsx
        - ./webapp/src/App.tsx
        """

        normalized = path.replace("\\", "/").strip()

        if normalized.startswith("./"):
            normalized = normalized[2:]

        if normalized.startswith("webapp/"):
            normalized = normalized[len("webapp/"):]

        return normalized

    def _parse_json_response(self, text):
        if not isinstance(text, str):
            raise TypeError("response must be string")

        cleaned = text.strip()

        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?", "", cleaned)
            cleaned = re.sub(r"```$", "", cleaned).strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            start = cleaned.find("{")
            end = cleaned.rfind("}")

            if start == -1 or end == -1 or end <= start:
                raise

            return json.loads(cleaned[start:end + 1])

    def _result_to_dict(self, res):
        if hasattr(res, "to_dict"):
            return res.to_dict()

        if isinstance(res, dict):
            return res

        return {
            "returncode": getattr(res, "returncode", 1),
            "stdout": getattr(res, "stdout", ""),
            "stderr": getattr(res, "stderr", ""),
        }