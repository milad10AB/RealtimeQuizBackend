from pydantic import BaseModel
from typing import List, Dict, Optional, Literal
from datetime import datetime


# Client to Server Messages
class JoinMessage(BaseModel):
    action: Literal["join"]
    username: str


class StartMatchMessage(BaseModel):
    action: Literal["start_match"]


class AnswerMessage(BaseModel):
    action: Literal["answer"]
    question_id: int
    option: str  # "A", "B", "C", or "D"


# Union type for all client messages
ClientMessage = JoinMessage | StartMatchMessage | AnswerMessage


# Server to Client Messages
class TokenResponse(BaseModel):
    type: Literal["token"]
    token: str


class WaitingForOpponentResponse(BaseModel):
    type: Literal["waiting_for_opponent"]


class GameStartedResponse(BaseModel):
    type: Literal["game_started"]
    opponent: str
    game_id: str


class QuestionResponse(BaseModel):
    type: Literal["question"]
    question_id: int
    text: str
    options: List[str]  # ["A. Option 1", "B. Option 2", "C. Option 3", "D. Option 4"]
    time_limit: int


class ResultResponse(BaseModel):
    type: Literal["result"]
    correct_answer: str  # "A", "B", "C", or "D"
    player_score: int
    opponent_score: int


class GameOverResponse(BaseModel):
    type: Literal["game_over"]
    final_score: Dict[str, int]  # {"you": 6, "opponent": 5}
    winner: str  # "you", "opponent", or "tie"


class ErrorResponse(BaseModel):
    type: Literal["error"]
    message: str


# Union type for all server messages
ServerMessage = (
    TokenResponse | WaitingForOpponentResponse | GameStartedResponse |
    QuestionResponse | ResultResponse | GameOverResponse | ErrorResponse
)


# Database Schemas (optional, for API responses)
class PlayerSchema(BaseModel):
    id: str
    username: str
    created_at: datetime
    last_seen: datetime

    class Config:
        from_attributes = True


class GameSchema(BaseModel):
    id: str
    player1_id: str
    player2_id: str
    started_at: datetime
    ended_at: Optional[datetime]
    winner_id: Optional[str]

    class Config:
        from_attributes = True


class GameResultSchema(BaseModel):
    id: str
    game_id: str
    player_id: str
    score: int
    correct_answers: int
    total_questions: int
    created_at: datetime

    class Config:
        from_attributes = True


# Question Schema
class Question(BaseModel):
    id: int
    text: str
    options: List[str]
    correct_answer: str  # "A", "B", "C", or "D"
