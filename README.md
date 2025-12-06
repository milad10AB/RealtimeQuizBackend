# Quiz Game Backend

A real-time multiplayer quiz game backend built with FastAPI and WebSockets, similar to "Quiz of Kings".

## Features

- Real-time multiplayer quiz games via WebSockets
- Automatic matchmaking system
- 11 multiple-choice questions per game
- First correct answer scoring system
- PostgreSQL persistence for game results
- Redis for real-time state management

## Tech Stack

- **Framework**: FastAPI (async)
- **WebSockets**: Built-in FastAPI WebSocket support
- **Database**: PostgreSQL with SQLAlchemy (async)
- **Cache**: Redis for game state and matchmaking
- **Validation**: Pydantic

## Project Structure

```
TEST-NEWHORIZON 2/
├── api/                 # FastAPI app and WebSocket endpoints
├── models/             # SQLAlchemy ORM models
├── redis_managers/     # Redis client and game state management
├── schemas/            # Pydantic models for messages
├── services/           # Business logic and game service
├── tests/              # Unit and integration tests
├── venv/               # Virtual environment
├── settings.py         # Configuration management
├── run.py             # Application runner
└── requirements.txt    # Python dependencies
```

## Setup

1. **Create virtual environment:**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Set up PostgreSQL database:**
   ```sql
   CREATE DATABASE quiz_game;
   CREATE USER quiz_user WITH PASSWORD 'your_password';
   GRANT ALL PRIVILEGES ON DATABASE quiz_game TO quiz_user;
   ```

4. **Set up Redis:**
   Make sure Redis is running on localhost:6379 (default)

5. **Configure environment variables:**
   Create a `.env` file in the root directory:
   ```env
   DATABASE_URL=postgresql+asyncpg://quiz_user:your_password@localhost:5432/quiz_game
   REDIS_URL=redis://localhost:6379
   HOST=0.0.0.0
   PORT=8000
   ```

## Running the Application

```bash
python run.py
```

Or directly with uvicorn:
```bash
uvicorn api.main:app --reload
```

The server will start on `http://localhost:8000`

## API Endpoints

- `GET /health` - Health check endpoint
- `WebSocket /ws/{token}` - Game WebSocket endpoint

## WebSocket Message Format

### Client → Server

**Join Game:**
```json
{
  "action": "join",
  "username": "PlayerName"
}
```

**Start Matchmaking:**
```json
{
  "action": "start_match"
}
```

**Submit Answer:**
```json
{
  "action": "answer",
  "question_id": 1,
  "option": "B"
}
```

### Server → Client

**Token Response:**
```json
{
  "type": "token",
  "token": "uuid-here"
}
```

**Waiting for Opponent:**
```json
{
  "type": "waiting_for_opponent"
}
```

**Game Started:**
```json
{
  "type": "game_started",
  "opponent": "OpponentName",
  "game_id": "game-uuid"
}
```

**Question:**
```json
{
  "type": "question",
  "question_id": 1,
  "text": "What is the capital of France?",
  "options": ["A. London", "B. Paris", "C. Rome", "D. Berlin"],
  "time_limit": 10
}
```

**Result:**
```json
{
  "type": "result",
  "correct_answer": "B",
  "player_score": 1,
  "opponent_score": 0
}
```

**Game Over:**
```json
{
  "type": "game_over",
  "final_score": {"you": 6, "opponent": 5},
  "winner": "you"
}
```

## Game Flow

1. Player connects via WebSocket with a temporary token
2. Player sends `join` message with username, receives permanent token
3. Player sends `start_match` to enter matchmaking queue
4. When two players are matched, game starts automatically
5. Questions are sent to both players simultaneously
6. First player with correct answer gets 1 point
7. After 11 questions, final scores are sent and game ends
8. Results are persisted to PostgreSQL

## Testing

```bash
pytest tests/
```

## Development

- All async/await operations use proper asyncio patterns
- Race conditions in real-time gameplay are handled via Redis atomic operations
- Player disconnections are handled gracefully
- Game state is maintained in Redis for fast access
- Final results are persisted to PostgreSQL for analytics
# RealtimeQuizBackend
