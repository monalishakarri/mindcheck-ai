from pydantic import BaseModel, Field
from typing import List, Optional


class QuizGenerateRequest(BaseModel):
    document_id: str
    num_questions: int = Field(default=5, ge=1, le=20)
    difficulty: str = "medium"  # easy, medium, hard
    topics: Optional[List[str]] = None
    question_types: Optional[List[str]] = ["memory", "understanding", "application"]
    mode: str = "practice"  # practice or assessment


class AnswerSubmit(BaseModel):
    question_id: str
    answer: str


class QuizSubmitRequest(BaseModel):
    quiz_id: str
    answers: List[AnswerSubmit]
    mode: str = "assessment"  # practice or assessment


class QuizRetakeRequest(BaseModel):
    result_id: str
    topics: Optional[List[str]] = None
    mode: str = "practice"  # practice or assessment
    num_questions: int = Field(default=5, ge=1, le=15)
