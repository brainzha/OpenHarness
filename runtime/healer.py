# =============================
# runtime/healer.py
# =============================
from .node import ExecutionNode

class GraphHealer:
    """
    Self-healing Runtime
    失败自动重试 / 修复
    """

    def try_heal(self, node: ExecutionNode, error: Exception) -> bool:
        print(f"[Healer] Step failed: {node.id} -> {error}")

        if node.can_retry():
            node.retry_count += 1
            node.status = "pending"
            print(
                f"[Healer] Retry {node.retry_count}/{node.max_retries}"
            )
            return True

        node.status = "failed"
        print("[Healer] Max retries exceeded")
        return False
