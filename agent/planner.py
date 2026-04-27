from typing import Dict, List,Any 
class Planner:
    """
    将高层 Goal 拆解为 step-by-step plan
    """
    def __init__(self, model):
        self.model = model
    
    def create_plan(self, goal: str):
        prompt = f"将任务拆解为步骤：{goal}"
        print(f"create plan {prompt}")
        response = self.model.complete(
            system_prompt=self.model.PLAN_SYSTEM,
            user_message=goal
        )
        # print(f"response {response}")
        return response
    
    