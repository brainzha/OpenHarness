from model.base import BaseModel


class OpenAIModel(BaseModel):
    def __init__(self, model_name="gpt-4o-mini"):
        self.model_name = model_name

    def generate(self, prompt: str):
        # Demo stub
        return "echo Step1\necho Step2\necho Step3"