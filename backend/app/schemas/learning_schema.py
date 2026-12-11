from typing import Optional
from pydantic import BaseModel, Field


class TopicLearnRequest(BaseModel):
    topic: str = Field(..., min_length=1, max_length=200)
    document_id: Optional[str] = ""
    force_refresh: bool = False


class TopicPracticeRequest(BaseModel):
    topic: str = Field(..., min_length=1, max_length=200)
    document_id: Optional[str] = ""
    num_questions: int = Field(default=5, ge=1, le=15)
    difficulty: str = "medium"


class DoubtAskRequest(BaseModel):
    topic: str = Field(..., min_length=1, max_length=200)
    question: str = Field(..., min_length=2, max_length=1500)
    document_id: Optional[str] = ""


class FlashcardGenerateRequest(BaseModel):
    topic: str = Field(..., min_length=1, max_length=200)
    document_id: Optional[str] = ""
    count: int = Field(default=6, ge=2, le=12)


class FlashcardStatusRequest(BaseModel):
    status: str = Field(..., pattern="^(known|revision)$")


class StudyPlanUpdateRequest(BaseModel):
    daily_goal_topics: int = Field(default=2, ge=1, le=10)
    daily_goal_quizzes: int = Field(default=1, ge=1, le=10)


class StudyActivityLogRequest(BaseModel):
    activity_type: str = Field(..., min_length=1, max_length=80)
    topic: str = Field(..., min_length=1, max_length=200)
