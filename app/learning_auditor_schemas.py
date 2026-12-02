from pydantic import BaseModel, ConfigDict, Field


class LearningAuditInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(..., min_length=1, max_length=10_000)
    student_attempt: str = Field(..., min_length=1, max_length=20_000)
    course_context: str = Field(..., min_length=1, max_length=100_000)
    learning_objective: str = Field(..., min_length=1, max_length=5_000)
    reference_answer: str | None = Field(None, max_length=20_000)


class LearningAuditResponse(BaseModel):
    status: str
    summary: str
    next_actions: list[str]
    artifacts: list[str]
    result: dict
