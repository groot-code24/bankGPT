from pydantic import BaseModel, Field


class WorkflowCreate(BaseModel):
    request: str = Field(min_length=2, max_length=500)


class ApprovalDecision(BaseModel):
    approve: bool
    decided_by: str = "demo-user"
    reason: str = ""


class EvalRequest(BaseModel):
    seed: int = 42
    task_count: int = 100
    chaos_rate: float = 0.08
