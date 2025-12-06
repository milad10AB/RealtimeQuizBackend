import redis.asyncio as redis
import json
from typing import Optional, List, Dict, Any
from settings import settings


class RedisClient:
    def __init__(self):
        self.redis = redis.Redis.from_url(settings.redis_url, decode_responses=True)

    async def close(self):
        await self.redis.close()

    # Matchmaking queue operations
    async def add_to_queue(self, player_token: str, username: str) -> None:
        """Add player to matchmaking queue"""
        await self.redis.lpush("matchmaking_queue", json.dumps({
            "token": player_token,
            "username": username
        }))

    async def remove_from_queue(self, player_token: str) -> None:
        """Remove player from matchmaking queue"""
        # Remove from queue by finding and removing the matching entry
        queue_length = await self.redis.llen("matchmaking_queue")
        for i in range(queue_length):
            entry = await self.redis.lindex("matchmaking_queue", i)
            if entry:
                data = json.loads(entry)
                if data["token"] == player_token:
                    await self.redis.lrem("matchmaking_queue", 0, entry)
                    break

    async def get_queue_length(self) -> int:
        """Get current queue length"""
        return await self.redis.llen("matchmaking_queue")

    async def find_opponent(self, player_token: str) -> Optional[Dict[str, str]]:
        """Find an opponent from the queue (excluding the current player)"""
        queue_length = await self.redis.llen("matchmaking_queue")
        for i in range(queue_length):
            entry = await self.redis.lindex("matchmaking_queue", i)
            if entry:
                data = json.loads(entry)
                if data["token"] != player_token:
                    # Remove opponent from queue
                    await self.redis.lrem("matchmaking_queue", 0, entry)
                    return data
        return None

    # Game session operations
    async def create_game_session(self, game_id: str, player1_token: str, player2_token: str,
                                player1_username: str, player2_username: str) -> None:
        """Create a new game session"""
        game_data = {
            "game_id": game_id,
            "players": {
                player1_token: {"username": player1_username, "score": 0, "answers": []},
                player2_token: {"username": player2_username, "score": 0, "answers": []}
            },
            "current_question": 0,
            "question_start_time": None,
            "status": "waiting",  # waiting, active, finished
            "answers_received": []
        }
        await self.redis.set(f"game:{game_id}", json.dumps(game_data))

    async def get_game_session(self, game_id: str) -> Optional[Dict[str, Any]]:
        """Get game session data"""
        data = await self.redis.get(f"game:{game_id}")
        return json.loads(data) if data else None

    async def update_game_session(self, game_id: str, game_data: Dict[str, Any]) -> None:
        """Update game session data"""
        await self.redis.set(f"game:{game_id}", json.dumps(game_data))

    async def delete_game_session(self, game_id: str) -> None:
        """Delete game session"""
        await self.redis.delete(f"game:{game_id}")

    async def set_question_timer(self, game_id: str, question_id: int) -> None:
        """Set timer for current question"""
        await self.redis.setex(f"question_timer:{game_id}:{question_id}",
                             settings.question_time_limit, "active")

    async def check_question_timer(self, game_id: str, question_id: int) -> bool:
        """Check if question timer is still active"""
        return await self.redis.exists(f"question_timer:{game_id}:{question_id}")

    async def clear_question_timer(self, game_id: str, question_id: int) -> None:
        """Clear question timer"""
        await self.redis.delete(f"question_timer:{game_id}:{question_id}")

    # Player token operations
    async def store_player_token(self, token: str, username: str) -> None:
        """Store player token with username"""
        await self.redis.setex(f"player:{token}", 3600, username)  # 1 hour expiry

    async def get_player_username(self, token: str) -> Optional[str]:
        """Get username from token"""
        return await self.redis.get(f"player:{token}")

    async def remove_player_token(self, token: str) -> None:
        """Remove player token"""
        await self.redis.delete(f"player:{token}")


# Global Redis client instance
redis_client = RedisClient()
