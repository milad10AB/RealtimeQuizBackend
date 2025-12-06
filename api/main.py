import asyncio
import json
from typing import Dict, Any, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from services.game_service import GameService
from redis_managers import redis_client
from schemas import (
    ClientMessage, JoinMessage, StartMatchMessage, AnswerMessage,
    TokenResponse, WaitingForOpponentResponse, GameStartedResponse, ErrorResponse
)
from models import init_db
from settings import settings


# Global connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
        self.player_games: Dict[str, str] = {}  # token -> game_id

    async def connect(self, websocket: WebSocket, token: str):
        await websocket.accept()
        self.active_connections[token] = websocket

    def disconnect(self, token: str):
        if token in self.active_connections:
            del self.active_connections[token]
        if token in self.player_games:
            del self.player_games[token]

    async def send_personal_message(self, message: Dict[str, Any], token: str):
        if token in self.active_connections:
            await self.active_connections[token].send_json(message)

    def set_player_game(self, token: str, game_id: str):
        self.player_games[token] = game_id

    def get_player_game(self, token: str) -> Optional[str]:
        return self.player_games.get(token)


manager = ConnectionManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    yield
    # Shutdown
    await redis_client.close()


app = FastAPI(lifespan=lifespan)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify your frontend domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check():
    return {"status": "healthy"}


@app.websocket("/ws/{token}")
async def websocket_endpoint(websocket: WebSocket, token: str):
    await manager.connect(websocket, token)

    try:
        while True:
            # Receive message from client
            data = await websocket.receive_text()
            try:
                message_data = json.loads(data)
                await handle_message(token, message_data, websocket)
            except json.JSONDecodeError:
                await manager.send_personal_message(
                    ErrorResponse(type="error", message="Invalid JSON format").dict(),
                    token
                )
            except Exception as e:
                print(f"Error handling message: {e}")
                await manager.send_personal_message(
                    ErrorResponse(type="error", message="Internal server error").dict(),
                    token
                )

    except WebSocketDisconnect:
        print(f"Player {token} disconnected")
        game_id = manager.get_player_game(token)
        await GameService.handle_player_disconnect(token, game_id)
        manager.disconnect(token)


async def handle_message(token: str, message_data: Dict[str, Any], websocket: WebSocket):
    """Handle incoming WebSocket messages"""

    try:
        # Validate player token
        username = await redis_client.get_player_username(token)
        if not username:
            await manager.send_personal_message(
                ErrorResponse(type="error", message="Invalid token").dict(),
                token
            )
            return

        action = message_data.get("action")
        if not action:
            await manager.send_personal_message(
                ErrorResponse(type="error", message="Missing action field").dict(),
                token
            )
            return

        if action == "join":
            # Player is joining with username
            join_msg = JoinMessage(**message_data)
            username = join_msg.username

            # Generate new token and join game
            new_token = await GameService.join_game(username)

            # Send new token back to client
            token_response = TokenResponse(type="token", token=new_token)
            await manager.send_personal_message(token_response.dict(), token)

            # Update connection manager with new token
            manager.disconnect(token)
            await manager.connect(websocket, new_token)

            return

        elif action == "start_match":
            # Player wants to start matchmaking
            await GameService.start_matchmaking(token)

            # Try to find a match immediately
            opponent = await GameService.find_match(token)

            if opponent:
                # Found opponent, create game
                game_id = await GameService.create_game_session(token, opponent["token"])

                # Set game for both players
                manager.set_player_game(token, game_id)
                manager.set_player_game(opponent["token"], game_id)

                # Send game started messages
                game_started_msg = GameStartedResponse(
                    type="game_started",
                    opponent=opponent["username"],
                    game_id=game_id
                )

                await manager.send_personal_message(game_started_msg.dict(), token)
                await manager.send_personal_message(game_started_msg.dict(), opponent["token"])

                # Start the game
                await GameService.start_game(game_id)

                # Send first question
                await GameService.send_question_to_players(game_id, 1, manager.active_connections)

            else:
                # No opponent found, waiting
                waiting_msg = WaitingForOpponentResponse(type="waiting_for_opponent")
                await manager.send_personal_message(waiting_msg.dict(), token)

                # Start background task to check for matches
                asyncio.create_task(check_for_match(token))

        elif action == "answer":
            # Player submitted an answer
            answer_msg = AnswerMessage(**message_data)
            game_id = manager.get_player_game(token)

            if not game_id:
                await manager.send_personal_message(
                    ErrorResponse(type="error", message="Not in a game").dict(),
                    token
                )
                return

            await GameService.submit_answer(
                game_id, token, answer_msg.question_id,
                answer_msg.option, manager.active_connections
            )

        else:
            await manager.send_personal_message(
                ErrorResponse(type="error", message=f"Unknown action: {action}").dict(),
                token
            )

    except Exception as e:
        print(f"Error in handle_message: {e}")
        await manager.send_personal_message(
            ErrorResponse(type="error", message="Invalid message format").dict(),
            token
        )


async def check_for_match(player_token: str):
    """Background task to continuously check for matches"""
    max_attempts = 30  # 30 seconds max wait
    attempt = 0

    while attempt < max_attempts:
        await asyncio.sleep(1)
        attempt += 1

        # Check if player is still connected
        if player_token not in manager.active_connections:
            break

        # Check if player already has a game
        if manager.get_player_game(player_token):
            break

        # Try to find opponent
        opponent = await GameService.find_match(player_token)

        if opponent:
            # Found opponent, create game
            game_id = await GameService.create_game_session(player_token, opponent["token"])

            # Set game for both players
            manager.set_player_game(player_token, game_id)
            manager.set_player_game(opponent["token"], game_id)

            # Send game started messages
            game_started_msg = GameStartedResponse(
                type="game_started",
                opponent=opponent["username"],
                game_id=game_id
            )

            await manager.send_personal_message(game_started_msg.dict(), player_token)
            await manager.send_personal_message(game_started_msg.dict(), opponent["token"])

            # Start the game
            await GameService.start_game(game_id)

            # Send first question
            await GameService.send_question_to_players(game_id, 1, manager.active_connections)
            break


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api.main:app",
        host=settings.host,
        port=settings.port,
        reload=True
    )
