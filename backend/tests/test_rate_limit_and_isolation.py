import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import HTTPException

from app.routes import learning_routes, quiz_routes
from app.services import evaluation_service, groq_client


class _FakeRateLimitError(Exception):
    def __init__(self, message: str, headers=None, status_code=429):
        super().__init__(message)
        self.status_code = status_code
        self.response = SimpleNamespace(status_code=status_code, headers=headers or {})


class TestGroqRateLimitAndReliability(unittest.TestCase):
    def setUp(self):
        groq_client.reset_rate_limit_cooldown()

    def tearDown(self):
        groq_client.reset_rate_limit_cooldown()

    def test_shared_model_and_client_config(self):
        self.assertEqual(groq_client.GROQ_MODEL, "openai/gpt-oss-20b")
        client = groq_client.get_groq_client()
        if client is not None:
            self.assertEqual(getattr(client, "max_retries", None), 0)

    def test_parse_retry_after_headers_and_message(self):
        err_ms = _FakeRateLimitError("429", headers={"retry-after-ms": "2500"})
        self.assertAlmostEqual(groq_client.parse_retry_after(err_ms), 2.5)

        err_sec = _FakeRateLimitError("429", headers={"Retry-After": "4"})
        self.assertAlmostEqual(groq_client.parse_retry_after(err_sec), 4.0)

        err_msg = _FakeRateLimitError("Rate limit reached. Please try again in 320ms.")
        self.assertAlmostEqual(groq_client.parse_retry_after(err_msg), 0.32)

    def test_429_retries_then_activates_cooldown_without_hammering_api(self):
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = _FakeRateLimitError(
            "Error code: 429 - rate_limit_exceeded. Please try again in 150ms."
        )

        with patch("app.services.groq_client.time.sleep") as mock_sleep:
            text1, limited1 = groq_client.groq_chat_completion(
                [{"role": "user", "content": "hi"}],
                max_retries=2,
                base_delay=0.05,
                max_retry_wait=0.5,
                client_override=mock_client,
            )
            # Initial try + 2 retries = 3 calls
            self.assertIsNone(text1)
            self.assertTrue(limited1)
            self.assertEqual(mock_client.chat.completions.create.call_count, 3)
            self.assertEqual(mock_sleep.call_count, 2)

            # Second request immediately afterwards should be skipped due to active cooldown
            text2, limited2 = groq_client.groq_chat_completion(
                [{"role": "user", "content": "hi again"}],
                max_retries=2,
                client_override=mock_client,
            )
            self.assertIsNone(text2)
            self.assertTrue(limited2)
            self.assertEqual(mock_client.chat.completions.create.call_count, 3)

    def test_ai_feedback_fallback_preserves_analysis_and_sets_notice(self):
        analysis = {
            "overall_score": 45.0,
            "weak_topics": ["Paging"],
            "category_scores": {"memory": 50.0, "understanding": 40.0},
        }
        with patch.object(evaluation_service, "groq_chat_completion", return_value=(None, True)):
            fb = evaluation_service.generate_ai_feedback_with_status(analysis)

        self.assertFalse(fb["ai_feedback_available"])
        self.assertTrue(fb["rate_limited"])
        self.assertIn("temporarily unavailable", fb["ai_feedback_notice"].lower())
        self.assertIn("Paging", fb["feedback"])


class TestUserIsolation(unittest.IsolatedAsyncioTestCase):
    async def test_cross_user_access_denied_for_quiz_and_results(self):
        # User B tries to fetch User A's quiz/result -> model scoped by user_id returns None -> 404
        with patch.object(quiz_routes.QuizModel, "find_by_id_and_user", new=AsyncMock(return_value=None)):
            with self.assertRaises(HTTPException) as ctx_q:
                await quiz_routes.get_quiz("quiz-of-user-a", user={"user_id": "user-b"})
            self.assertEqual(ctx_q.exception.status_code, 404)

        with patch.object(quiz_routes.ResultModel, "find_by_id_and_user", new=AsyncMock(return_value=None)):
            with self.assertRaises(HTTPException) as ctx_r:
                await quiz_routes.get_result_detail("result-of-user-a", user={"user_id": "user-b"})
            self.assertEqual(ctx_r.exception.status_code, 404)

    async def test_resolve_document_does_not_leak_unrelated_document(self):
        # User only has an OS document, asks Doubt Solver about unrelated topic "Ancient Rome"
        os_doc_summary = {"_id": "doc-os", "filename": "os.pdf", "topics": ["Paging", "TLB"]}
        os_doc_full = {
            "_id": "doc-os",
            "user_id": "user-a",
            "filename": "os.pdf",
            "topics": ["Paging", "TLB"],
            "text": "Virtual memory uses paging and translation lookaside buffers.",
            "chunks": ["Virtual memory uses paging."],
        }
        with patch.object(learning_routes.DocumentModel, "find_by_id_and_user", new=AsyncMock(return_value=os_doc_full)), \
             patch.object(learning_routes.TopicProgressModel, "get_topic", new=AsyncMock(return_value=None)), \
             patch.object(learning_routes.DocumentModel, "list_by_user", new=AsyncMock(return_value=[os_doc_summary])):
            unrelated = await learning_routes._resolve_document_for_topic("user-a", "Ancient Rome", "")
            matched_subtopic = await learning_routes._resolve_document_for_topic("user-a", "translation lookaside", "")

        self.assertIsNone(unrelated)
        self.assertIsNotNone(matched_subtopic)
        self.assertEqual(matched_subtopic["_id"], "doc-os")


if __name__ == "__main__":
    unittest.main()
