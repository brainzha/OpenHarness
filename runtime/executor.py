class NodeExecutor:

    def __init__(self, sandbox, model=None):
        self.sandbox = sandbox
        self.model = model

    def execute(self, node):
        executor = node.step.get("executor")
        print(f"[NodeExecutor] execute node {node}")
        if executor == "shell":
            return self._execute_shell(node)

        if executor == "codegen":
            return self._execute_codegen(node)

        if executor == "test":
            return self._execute_shell(node)

        if executor == "noop":
            return {
                "success": True,
                "message": "noop",
            }

        raise Exception(f"unknown executor: {executor}")

    def _execute_shell(self, node):
        commands = node.step.get("command", [])

        if isinstance(commands, str):
            commands = [commands]

        results = []

        for command in commands:
            print(f"[NodeExecutor] shell: {command}")

            res = self.sandbox.apply({
                "type": "bash",
                "command": command,
                "cwd": ".",
            })

            results.append(res.to_dict() if hasattr(res, "to_dict") else res)

            if getattr(res, "returncode", 1) != 0:
                return {
                    "success": False,
                    "error": getattr(res, "stderr", "shell command failed"),
                    "results": results,
                }

        return {
            "success": True,
            "results": results,
        }

    def _execute_codegen(self, node):
        raise NotImplementedError(
            "codegen executor not implemented yet"
        )