import re


class RuleCompiler:
    """
    将 AGENTS.md 编译为可执行规则树
    支持：
    - must / should / forbidden
    - tool constraints
    - test constraints
    - file constraints
    """

    def compile(self, content: str):
        policy = {
            "required": [],
            "forbidden": [],
            "tool_rules": {},
            "post_actions": []
        }

        lines = content.split("
")

        for line in lines:
            text = line.strip().lower()

            if not text:
                continue

            if "必须" in line or "must" in text:
                policy["required"].append(line.strip())

            if "禁止" in line or "forbidden" in text:
                policy["forbidden"].append(line.strip())

            if "测试" in line:
                policy["post_actions"].append("run_tests")

            if "progress.json" in text:
                policy["post_actions"].append("update_progress")

            if "git commit" in text:
                policy["post_actions"].append("git_commit")

        return policy