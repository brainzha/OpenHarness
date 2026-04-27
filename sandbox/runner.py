import subprocess
import os
from agent.resume.agent_state import  InnerResult

class SandboxRunner:
    """
    Sandbox 执行器（优化版）

    职责：
    1. 执行 bash 命令
    2. 支持动态 cwd
    3. 支持不同命令超时控制
    4. 对 npm install 等命令做提速优化
    5. 返回统一结构：stdout / stderr / returncode
    """

    # --------------------------------------------------
    # 不同命令类型的超时配置（秒）
    # --------------------------------------------------

    TIMEOUT_MAP = {
        "npm install": 300,
        "pip install": 300,
        "npm run build": 180,
        "pytest": 180,
        "default": 60,
    }

    def __init__(self, cwd=None, timeout=60):
        """
        Args:
            cwd: 默认执行目录
            timeout: 默认超时时间
        """

        self.cwd = cwd or os.getcwd()
        self.default_timeout = timeout

    # ==================================================
    # 主入口
    # ==================================================

    def execute(self, command, cwd):
        self.cwd = cwd
        print(f"[SandboxRunner] command: {command}")
        timeout = self._get_timeout(command)

        # -----------------------------------
        # Step 1：命令优化（保留 cd）
        # -----------------------------------

        optimized_command = self._optimize_command(command)

        print(f"[SandboxRunner] original: {command}")
        print(f"[SandboxRunner] optimized: {optimized_command}")
        print(f"[SandboxRunner] cwd: {self.cwd}")
        print(f"[SandboxRunner] timeout: {timeout}s")

        # -----------------------------------
        # Step 2：执行命令
        # -----------------------------------

        try:
            result = subprocess.run(
                optimized_command,
                shell=True,
                timeout=timeout,
                capture_output=True,
                text=True,
                cwd=self.cwd,
            )
            response = self._error_result(stdout = result.stdout.strip(), 
                                    stderr = result.stderr.strip(),
                                    returncode = result.returncode)

            print(f"[SandboxRunner] result: {response}")

            return response

        except subprocess.TimeoutExpired:
            return  self._error_result(stdout = "", 
                                    stderr = f"Command timeout after {timeout}s",
                                    returncode = 1)
        except Exception as e:
            return  self._error_result(stdout = "", 
                                    stderr = str(e),
                                    returncode = 1)
        
    # ==================================================
    # Timeout 控制
    # ==================================================

    def _get_timeout(self, command: str) -> int:
        """
        根据 command 自动匹配 timeout
        """

        for key, timeout in self.TIMEOUT_MAP.items():
            if key != "default" and key in command:
                return timeout

        return self.TIMEOUT_MAP.get(
            "default",
            self.default_timeout
        )

    # ==================================================
    # 命令优化（关键修复）
    # ==================================================

    def _optimize_command(self, command: str) -> str:
        """
        对耗时命令做提速优化

        关键：
        保留：

            cd webapp && npm install

        而不是错误变成：

            npm install

        否则 package.json 找不到
        """

        # 只替换 npm install 本体
        if "npm install" in command:
            command = command.replace(
                "npm install",
                (
                    "npm install "
                    "--prefer-offline "
                    "--no-audit "
                    "--no-fund "
                    "--progress=false"
                ),
                1
            )

        return command

    # ==================================================
    # 错误返回统一格式
    # ==================================================

    def _error_result(self, stdout, stderr,returncode):
        InnerResult(
                    stdout = stdout,
                    stderr = stderr,
                    returncode = returncode
                )
        result = InnerResult

        print(f"[SandboxRunner] error: {result}")

        return result