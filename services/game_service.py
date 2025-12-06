import asyncio
import uuid
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime

from redis_managers import redis_client, GameStateManager
from models import Player, Game, GameResult, async_session
from schemas import Question, GameStartedResponse, QuestionResponse, ResultResponse, GameOverResponse
from settings import settings


class GameService:
    # Sample quiz questions with answers
    QUESTIONS = [
        Question(
            id=1,
            text="What is the capital of France?",
            options=["A. London", "B. Paris", "C. Rome", "D. Berlin"],
            correct_answer="B"
        ),
        Question(
            id=2,
            text="Which planet is known as the Red Planet?",
            options=["A. Venus", "B. Mars", "C. Jupiter", "D. Saturn"],
            correct_answer="B"
        ),
        Question(
            id=3,
            text="What is 2 + 2 × 3?",
            options=["A. 8", "B. 12", "C. 6", "D. 10"],
            correct_answer="A"
        ),
        Question(
            id=4,
            text="Who wrote 'Romeo and Juliet'?",
            options=["A. Charles Dickens", "B. William Shakespeare", "C. Jane Austen", "D. Mark Twain"],
            correct_answer="B"
        ),
        Question(
            id=5,
            text="What is the largest ocean on Earth?",
            options=["A. Atlantic Ocean", "B. Indian Ocean", "C. Arctic Ocean", "D. Pacific Ocean"],
            correct_answer="D"
        ),
        Question(
            id=6,
            text="Which element has the chemical symbol 'O'?",
            options=["A. Gold", "B. Oxygen", "C. Silver", "D. Iron"],
            correct_answer="B"
        ),
        Question(
            id=7,
            text="In what year did World War II end?",
            options=["A. 1945", "B. 1939", "C. 1950", "D. 1941"],
            correct_answer="A"
        ),
        Question(
            id=8,
            text="What is the square root of 144?",
            options=["A. 10", "B. 12", "C. 14", "D. 16"],
            correct_answer="B"
        ),
        Question(
            id=9,
            text="Which country is famous for the Great Wall?",
            options=["A. Japan", "B. China", "C. India", "D. Russia"],
            correct_answer="B"
        ),
        Question(
            id=10,
            text="What is the fastest land animal?",
            options=["A. Lion", "B. Cheetah", "C. Leopard", "D. Tiger"],
            correct_answer="B"
        ),
        Question(
            id=11,
            text="Which programming language was created by Guido van Rossum?",
            options=["A. Java", "B. C++", "C. Python", "D. JavaScript"],
            correct_answer="C"
        )
    ]

    @staticmethod
    def get_question(question_id: int) -> Optional[Question]:
        """Get a question by ID"""
        for q in GameService.QUESTIONS:
            if q.id == question_id:
                return q
        return None

    @staticmethod
    async def join_game(username: str) -> str:
        """Player joins the game and gets a token"""
        token = str(uuid.uuid4())

        # Store player token in Redis
        await redis_client.store_player_token(token, username)

        # Create or update player in database
        async with async_session() as session:
            # Check if player exists
            result = await session.execute(
                session.query(Player).filter(Player.username == username)
            )
            player = result.scalar_one_or_none()

            if player:
                # Update last seen
                player.last_seen = datetime.utcnow()
            else:
                # Create new player
                player = Player(id=token, username=username)
                session.add(player)

            await session.commit()

        return token

    @staticmethod
    async def start_matchmaking(token: str) -> None:
        """Add player to matchmaking queue"""
        username = await redis_client.get_player_username(token)
        if username:
            await redis_client.add_to_queue(token, username)

    @staticmethod
    async def find_match(token: str) -> Optional[Dict[str, str]]:
        """Try to find a match for the player"""
        opponent = await redis_client.find_opponent(token)
        if opponent:
            # Remove current player from queue
            await redis_client.remove_from_queue(token)
            return opponent
        return None

    @staticmethod
    async def create_game_session(player1_token: str, player2_token: str) -> str:
        """Create a new game session"""
        return await GameStateManager.create_game(player1_token, player2_token)

    @staticmethod
    async def start_game(game_id: str) -> None:
        """Start the game"""
        await GameStateManager.start_game(game_id)

    @staticmethod
    async def get_current_question(game_id: str) -> int:
        """Get current question number"""
        return await GameStateManager.get_current_question(game_id)

    @staticmethod
    async def send_question_to_players(game_id: str, question_id: int,
                                    player_connections: Dict[str, Any]) -> None:
        """Send question to both players"""
        question = GameService.get_question(question_id)
        if not question:
            return

        question_msg = QuestionResponse(
            type="question",
            question_id=question.id,
            text=question.text,
            options=question.options,
            time_limit=settings.question_time_limit
        )

        # Send to both players
        player_tokens = await GameStateManager.get_player_tokens_in_game(game_id)
        for token in player_tokens:
            if token in player_connections:
                await player_connections[token].send_json(question_msg.dict())

        # Set question timer
        await redis_client.set_question_timer(game_id, question_id)

    @staticmethod
    async def submit_answer(game_id: str, player_token: str, question_id: int,
                          answer: str, player_connections: Dict[str, Any]) -> None:
        """Process player answer submission"""
        question = GameService.get_question(question_id)
        if not question:
            return

        is_correct = answer == question.correct_answer

        # Submit answer to game state
        is_first, _ = await GameStateManager.submit_answer(game_id, player_token, question_id, answer)

        if is_correct and is_first:
            # First correct answer gets the point
            await GameStateManager.update_score(game_id, player_token, 1)

        # Send result to both players
        player_score = await GameStateManager.get_player_score(game_id, player_token)
        opponent_info = await GameStateManager.get_opponent_info(game_id, player_token)

        if opponent_info:
            result_msg = ResultResponse(
                type="result",
                correct_answer=question.correct_answer,
                player_score=player_score,
                opponent_score=opponent_info["score"]
            )

            # Send to both players
            player_tokens = await GameStateManager.get_player_tokens_in_game(game_id)
            for token in player_tokens:
                if token in player_connections:
                    await player_connections[token].send_json(result_msg.dict())

            # Check if both players have answered or time is up
            await GameService._check_question_completion(game_id, question_id, player_connections)

    @staticmethod
    async def _check_question_completion(game_id: str, question_id: int,
                                       player_connections: Dict[str, Any]) -> None:
        """Check if question is complete and move to next or end game"""
        # Wait a bit for both answers or timer expiry
        await asyncio.sleep(1)

        current_question = await GameStateManager.get_current_question(game_id)

        if current_question >= settings.total_questions:
            # Game is finished
            await GameService._end_game(game_id, player_connections)
        else:
            # Move to next question
            next_q = await GameStateManager.next_question(game_id)
            await GameService.send_question_to_players(game_id, next_q, player_connections)

    @staticmethod
    async def _end_game(game_id: str, player_connections: Dict[str, Any]) -> None:
        """End the game and send final results"""
        game_results = await GameStateManager.end_game(game_id)

        if game_results:
            player_tokens = list(game_results["players"].keys())

            for token in player_tokens:
                player_info = game_results["players"][token]
                opponent_info = await GameStateManager.get_opponent_info(game_id, token)

                if opponent_info:
                    final_score = {
                        "you": player_info["score"],
                        "opponent": opponent_info["score"]
                    }

                    if player_info["score"] > opponent_info["score"]:
                        winner = "you"
                    elif player_info["score"] < opponent_info["score"]:
                        winner = "opponent"
                    else:
                        winner = "tie"

                    game_over_msg = GameOverResponse(
                        type="game_over",
                        final_score=final_score,
                        winner=winner
                    )

                    if token in player_connections:
                        await player_connections[token].send_json(game_over_msg.dict())

            # Persist game results to database
            await GameService._persist_game_results(game_id, game_results)

    @staticmethod
    async def _persist_game_results(game_id: str, game_results: Dict[str, Any]) -> None:
        """Persist game results to PostgreSQL"""
        async with async_session() as session:
            try:
                players_data = game_results["players"]

                # Create game record
                player_tokens = list(players_data.keys())
                game = Game(
                    id=game_id,
                    player1_id=player_tokens[0],
                    player2_id=player_tokens[1],
                    ended_at=datetime.utcnow()
                )

                # Determine winner
                score1 = players_data[player_tokens[0]]["score"]
                score2 = players_data[player_tokens[1]]["score"]

                if score1 > score2:
                    game.winner_id = player_tokens[0]
                elif score2 > score1:
                    game.winner_id = player_tokens[1]
                # Tie case: winner_id remains None

                session.add(game)

                # Create game result records
                for token, info in players_data.items():
                    result = GameResult(
                        game_id=game_id,
                        player_id=token,
                        score=info["score"],
                        correct_answers=info["score"],  # Assuming 1 point per correct answer
                        total_questions=settings.total_questions
                    )
                    session.add(result)

                await session.commit()

            except Exception as e:
                print(f"Error persisting game results: {e}")
                await session.rollback()

    @staticmethod
    async def handle_player_disconnect(token: str, game_id: Optional[str] = None) -> None:
        """Handle player disconnection"""
        # Remove from matchmaking queue if present
        await redis_client.remove_from_queue(token)

        # If in a game, handle game termination
        if game_id:
            # For now, just end the game
            # In a more sophisticated implementation, we could wait for reconnection
            await GameStateManager.end_game(game_id)

        # Clean up player token
        await redis_client.remove_player_token(token)
