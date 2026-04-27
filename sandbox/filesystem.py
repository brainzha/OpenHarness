from pathlib import Path


class FileSystemManager:
    """
    文件系统管理器
    负责：
    - 创建目录
    - 写文件
    - 读文件
    """

    def create_dir(self, path: str):
        Path(path).mkdir(parents=True, exist_ok=True)

        return {
            "success": True,
            "message": f"Directory created: {path}"
        }

    def write_file(self, path: str, content: str):
        file_path = Path(path)

        # 自动创建父目录
        file_path.parent.mkdir(parents=True, exist_ok=True)

        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)

        return {
            "success": True,
            "message": f"File written: {path}"
        }

    def read_file(self, path: str):
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()

            return {
                "success": True,
                "content": content
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
