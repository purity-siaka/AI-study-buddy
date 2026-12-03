from typing import Literal

from pydantic import BaseModel, Field

MAX_TEXT = 30_000


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_TEXT)


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=40)


class SummarizeRequest(BaseModel):
    notes: str = Field(min_length=20, max_length=MAX_TEXT)


class QuizRequest(BaseModel):
    source: str = Field(min_length=3, max_length=MAX_TEXT)
    count: int = Field(default=5, ge=1, le=15)
    difficulty: Literal["easy", "medium", "hard"] = "medium"


class CardsRequest(BaseModel):
    source: str = Field(min_length=3, max_length=MAX_TEXT)
    count: int = Field(default=10, ge=1, le=30)


class SettingsRequest(BaseModel):
    provider: str = Field(min_length=1, max_length=30)
    api_key: str = Field(default="", max_length=500)
    model: str = Field(default="", max_length=120)
