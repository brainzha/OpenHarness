from abc import ABC, abstractmethod
class BaseModel:
    @abstractmethod
    def complete(
            self,
            system_prompt: str,
            user_message: str,
            max_tokens: int = 4000
        ) -> str:
            """
            调用大模型完成任务
            """
            pass