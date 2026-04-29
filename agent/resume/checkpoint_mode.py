from enum import Enum


class CheckpointMode(Enum):
    """
    Checkpoint Save Mode

    控制什么时候保存 checkpoint
    不负责恢复策略
    """

    AUTO = "auto"       # step success 自动保存
    ERROR = "error"     # step failure 保存
    MANUAL = "manual"   # 用户主动保存
    EXIT = "exit"       # 程序退出前保存
