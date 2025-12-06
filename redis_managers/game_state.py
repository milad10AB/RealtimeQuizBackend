import uuid
from typing import Dict, List, Optional, Tuple, Any
from redis_managers.redis_client import redis_client
from settings import settings


class GameStateManager:
    @staticmethod
    async def create_game(player1_token: str, player2_token: str) -> str:
        """Create a new game and return game ID"""
        game_id = str(uuid.uuid4())

        player1_username = await redis_client.get_player_username(player1_token)
        player2_username = await redis_client.get_player_username(player2_token)

        if not player1_username or not player2_username:
            raise ValueError("Invalid player tokens")

        await redis_client.create_game_session(
            game_id, player1_token, player2_token,
            player1_username, player2_username
        )

        return game_id

    @staticmethod
    async def start_game(game_id: str) -> None:
        """Start the game by setting status to active"""
        game_data = await redis_client.get_game_session(game_id)
        if game_data:
            game_data["status"] = "active"
            game_data["current_question"] = 1
            await redis_client.update_game_session(game_id, game_data)

    @staticmethod
    async def submit_answer(game_id: str, player_token: str, question_id: int, answer: str) -> Tuple[bool, bool]:
        """
        Submit an answer for a player.
        Returns: (is_correct, is_first_correct_answer)
        """
        game_data = await redis_client.get_game_session(game_id)
        if not game_data or game_data["status"] != "active":
            return False, False

        # Check if answer is already submitted for this question
        if player_token in game_data["answers_received"]:
            return False, False

        # Mark answer as received
        game_data["answers_received"].append(player_token)

        # Check if answer is correct (this will be checked in the service layer)
        # For now, just record the answer
        if "answers" not in game_data["players"][player_token]:
            game_data["players"][player_token]["answers"] = []

        game_data["players"][player_token]["answers"].append({
            "question_id": question_id,
            "answer": answer
        })

        await redis_client.update_game_session(game_id, game_data)

        # Return placeholder values - actual correctness will be checked in service
        return True, len(game_data["answers_received"]) == 1

    @staticmethod
    async def update_score(game_id: str, player_token: str, points: int) -> None:
        """Update player score"""
        game_data = await redis_client.get_game_session(game_id)
        if game_data and player_token in game_data["players"]:
            game_data["players"][player_token]["score"] += points
            await redis_client.update_game_session(game_id, game_data)

    @staticmethod
    async def next_question(game_id: str) -> int:
        """Move to next question and return question number"""
        game_data = await redis_client.get_game_session(game_id)
        if game_data:
            game_data["current_question"] += 1
            game_data["answers_received"] = []  # Reset answers for new question
            await redis_client.update_game_session(game_id, game_data)
            return game_data["current_question"]
        return 0

    @staticmethod
    async def get_current_question(game_id: str) -> int:
        """Get current question number"""
        game_data = await redis_client.get_game_session(game_id)
        return game_data["current_question"] if game_data else 0

    @staticmethod
    async def get_game_status(game_id: str) -> str:
        """Get game status"""
        game_data = await redis_client.get_game_session(game_id)
        return game_data["status"] if game_data else "not_found"

    @staticmethod
    async def get_player_score(game_id: str, player_token: str) -> int:
        """Get player score"""
        game_data = await redis_client.get_game_session(game_id)
        if game_data and player_token in game_data["players"]:
            return game_data["players"][player_token]["score"]
        return 0

    @staticmethod
    async def get_opponent_info(game_id: str, player_token: str) -> Optional[Dict[str, Any]]:
        """Get opponent information"""
        game_data = await redis_client.get_game_session(game_id)
        if not game_data:
            return None

        for token, info in game_data["players"].items():
            if token != player_token:
                return {
                    "username": info["username"],
                    "score": info["score"]
                }
        return None

    @staticmethod
    async def end_game(game_id: str) -> Dict[str, Any]:
        """End the game and return final results"""
        game_data = await redis_client.get_game_session(game_id)
        if game_data:
            game_data["status"] = "finished"
            await redis_client.update_game_session(game_id, game_data)

            # Calculate final scores
            player_scores = {}
            for token, info in game_data["players"].items():
                player_scores[token] = info["score"]

            return {
                "game_id": game_id,
                "players": game_data["players"],
                "final_scores": player_scores
            }
        return {}

    @staticmethod
    async def is_game_finished(game_id: str) -> bool:
        """Check if game is finished"""
        status = await GameStateManager.get_game_status(game_id)
        return status == "finished"

    @staticmethod
    async def get_player_tokens_in_game(game_id: str) -> List[str]:
        """Get all player tokens in a game"""
        game_data = await redis_client.get_game_session(game_id)
        return list(game_data["players"].keys()) if game_data else []
