import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.models.learning import (
    StudyPlanModel,
    TopicProgressModel,
    classify_topic_mastery,
    compute_next_review_date,
)
from app.services import evaluation_service, learning_service, rag_service


SAMPLE_DOC_TEXT = (
    "Backpropagation computes gradients of the loss function with respect to neural network weights "
    "using the chain rule of calculus. Gradient descent updates parameters in the opposite direction "
    "of the gradient to minimize loss. Vanishing gradients occur when repeated sigmoid derivatives "
    "shrink error signals across deep layers, whereas ReLU mitigates this saturation."
)


class _AsyncCursor:
    def __init__(self, items):
        self._items = list(items)

    def sort(self, *_args, **_kwargs):
        return self

    def limit(self, n):
        self._items = self._items[:n]
        return self

    def __aiter__(self):
        self._idx = 0
        return self

    async def __anext__(self):
        if self._idx >= len(self._items):
            raise StopAsyncIteration
        item = self._items[self._idx]
        self._idx += 1
        return item


class TestWeakTopicAndSpacedRepetition(unittest.TestCase):
    def test_weak_topic_classification_and_insufficient_attempts_guard(self):
        # Fewer than 2 questions must NOT prematurely classify topic as Weak or Mastered
        self.assertEqual(classify_topic_mastery(0.0, total_questions=1, attempt_count=1), "Needs Practice")
        self.assertEqual(classify_topic_mastery(100.0, total_questions=1, attempt_count=1), "Needs Practice")
        # >=2 questions and <60% -> Weak
        self.assertEqual(classify_topic_mastery(50.0, total_questions=2, attempt_count=1), "Weak")
        # 60-79% -> Needs Practice
        self.assertEqual(classify_topic_mastery(75.0, total_questions=4, attempt_count=1), "Needs Practice")
        # >=80% with sufficient evidence (>=3 questions or >=2 attempts) -> Mastered
        self.assertEqual(classify_topic_mastery(90.0, total_questions=3, attempt_count=1), "Mastered")
        self.assertEqual(classify_topic_mastery(85.0, total_questions=2, attempt_count=2), "Mastered")

    def test_evaluate_answers_identifies_weak_strong_and_needs_practice_topics(self):
        questions = [
            {"id": "q1", "question": "Q1", "options": ["A", "B", "C", "D"], "correct_answer": "A", "topic": "Backpropagation", "question_type": "memory"},
            {"id": "q2", "question": "Q2", "options": ["A", "B", "C", "D"], "correct_answer": "A", "topic": "Backpropagation", "question_type": "understanding"},
            {"id": "q3", "question": "Q3", "options": ["A", "B", "C", "D"], "correct_answer": "A", "topic": "ReLU", "question_type": "memory"},
            {"id": "q4", "question": "Q4", "options": ["A", "B", "C", "D"], "correct_answer": "A", "topic": "ReLU", "question_type": "application"},
            {"id": "q5", "question": "Q5", "options": ["A", "B", "C", "D"], "correct_answer": "A", "topic": "Chain Rule", "question_type": "memory"},
        ]
        answers = {
            "q1": "B",  # wrong (Backpropagation: 0/2 -> 0% Weak)
            "q2": "C",  # wrong
            "q3": "A",  # right (ReLU: 2/2 -> 100% Strong)
            "q4": "A",  # right
            "q5": "B",  # wrong (Chain Rule: 0/1 -> single Q goes to needs_practice, NOT weak)
        }
        analysis = evaluation_service.evaluate_answers(questions, answers)
        self.assertEqual(analysis["topic_scores"]["Backpropagation"], 0.0)
        self.assertEqual(analysis["topic_scores"]["ReLU"], 100.0)
        self.assertIn("Backpropagation", analysis["weak_topics"])
        self.assertIn("ReLU", analysis["strong_topics"])
        self.assertIn("Chain Rule", analysis["needs_practice_topics"])
        self.assertNotIn("Chain Rule", analysis["weak_topics"])

    def test_spaced_repetition_review_intervals(self):
        now = datetime.utcnow()
        weak_next = compute_next_review_date(45.0, attempt_count=1)
        practice_next = compute_next_review_date(70.0, attempt_count=1)
        mastered_next = compute_next_review_date(92.0, attempt_count=2)

        self.assertAlmostEqual((weak_next - now).total_seconds(), timedelta(days=1).total_seconds(), delta=15)
        self.assertAlmostEqual((practice_next - now).total_seconds(), timedelta(days=3).total_seconds(), delta=15)
        self.assertAlmostEqual((mastered_next - now).total_seconds(), timedelta(days=9).total_seconds(), delta=15)
        # Interval caps cleanly at 14 days
        capped = compute_next_review_date(100.0, attempt_count=20)
        self.assertAlmostEqual((capped - now).total_seconds(), timedelta(days=14).total_seconds(), delta=15)


class TestStudyPlannerAndProgress(unittest.IsolatedAsyncioTestCase):
    async def test_study_plan_goals_and_activity_tracking(self):
        stored = {}

        async def fake_find_one(q):
            return stored.get(q["user_id"])

        async def fake_update_one(q, update, upsert=False):
            uid = q["user_id"]
            doc = stored.setdefault(uid, {"user_id": uid, "daily_goal_topics": 2, "daily_goal_quizzes": 1, "completed_activities": []})
            if "$set" in update:
                doc.update(update["$set"])
            if "$push" in update:
                entries = update["$push"]["completed_activities"]["$each"]
                doc["completed_activities"].extend(entries)

        fake_col = MagicMock()
        fake_col.find_one = AsyncMock(side_effect=fake_find_one)
        fake_col.update_one = AsyncMock(side_effect=fake_update_one)

        with patch("app.models.learning.study_plans_collection", fake_col):
            updated = await StudyPlanModel.update_goals("user-1", daily_goal_topics=4, daily_goal_quizzes=2)
            self.assertEqual(updated["daily_goal_topics"], 4)
            self.assertEqual(updated["daily_goal_quizzes"], 2)

            after_log = await StudyPlanModel.log_activity("user-1", "studied_notes", "Backpropagation")
            self.assertEqual(len(after_log["completed_activities"]), 1)
            self.assertEqual(after_log["completed_activities"][0]["topic"], "Backpropagation")
            self.assertEqual(after_log["completed_activities"][0]["date"], datetime.utcnow().date().isoformat())

    async def test_topic_progress_tracks_improvement_percentage(self):
        stored = {}

        async def fake_find_one(q):
            return stored.get((q["user_id"], q["topic_key"]))

        async def fake_insert_one(doc):
            copied = dict(doc)
            copied["_id"] = "tp-1"
            stored[(doc["user_id"], doc["topic_key"])] = copied
            return SimpleNamespace(inserted_id="tp-1")

        async def fake_update_one(q, update):
            for doc in stored.values():
                if doc.get("_id") == q.get("_id"):
                    doc.update(update["$set"])
                    break

        fake_col = MagicMock()
        fake_col.find_one = AsyncMock(side_effect=fake_find_one)
        fake_col.insert_one = AsyncMock(side_effect=fake_insert_one)
        fake_col.update_one = AsyncMock(side_effect=fake_update_one)

        with patch("app.models.learning.topic_progress_collection", fake_col):
            await TopicProgressModel.record_attempt_topics(
                user_id="user-1",
                document_id="doc-1",
                document_filename="dl.pdf",
                result_id="res-1",
                detailed_results=[
                    {"topic": "Backpropagation", "is_correct": False, "question_type": "memory", "question": "Q1", "user_answer": "X", "correct_answer": "Y"},
                    {"topic": "Backpropagation", "is_correct": False, "question_type": "understanding", "question": "Q2", "user_answer": "X", "correct_answer": "Y"},
                ],
            )
            first = stored[("user-1", "backpropagation")]
            self.assertEqual(first["latest_accuracy"], 0.0)
            self.assertEqual(first["mastery_status"], "Weak")

            await TopicProgressModel.record_attempt_topics(
                user_id="user-1",
                document_id="doc-1",
                document_filename="dl.pdf",
                result_id="res-2",
                detailed_results=[
                    {"topic": "Backpropagation", "is_correct": True, "question_type": "memory"},
                    {"topic": "Backpropagation", "is_correct": True, "question_type": "understanding"},
                ],
            )
            second = stored[("user-1", "backpropagation")]
            self.assertEqual(second["previous_accuracy"], 0.0)
            self.assertEqual(second["latest_accuracy"], 100.0)
            self.assertEqual(second["improvement_pct"], 100.0)
            self.assertEqual(second["attempt_count"], 2)


class TestPersonalizedLearningAndRAG(unittest.TestCase):
    def test_learning_pack_mocked_and_fallback_structure(self):
        mock_pack = {
            "concept_explanation": {
                "definition": "Backpropagation computes weight gradients via the chain rule.",
                "basic_concepts": ["Forward pass", "Loss calculation", "Backward gradient flow"],
                "how_it_works": "Errors propagate backward layer by layer.",
                "step_by_step": ["Compute loss", "Apply chain rule", "Update weights"],
                "important_points": ["Uses cached forward activations"],
                "key_terminology": [{"term": "Chain Rule", "definition": "Derivative of composite functions"}],
                "difficulty_level": "Intermediate",
            },
            "study_notes": {
                "introduction": "Core training algorithm for neural nets.",
                "subtopics": [{"title": "Vanishing Gradients", "summary": "Shrinkage in deep nets", "points": ["Sigmoid saturates", "ReLU helps"]}],
                "definitions": ["Gradient: vector of partial derivatives"],
                "key_points": ["Pair with gradient descent"],
                "formulas": ["dL/dw = dL/dy * dy/dw"],
                "advantages_disadvantages": {"advantages": ["Efficient O(W)"], "disadvantages": ["Can vanish/explode"]},
                "summary": "Enables multi-layer network optimization.",
            },
            "practical_examples": {
                "simple_examples": ["Adjusting recipe salt after tasting soup."],
                "solved_examples": [{"problem": "y=2x, loss=(y-4)^2 at x=1", "steps": ["y=2", "dL/dx=-8"], "answer": "Increase x"}],
                "real_world_applications": ["Image recognition"],
                "material_connections": ["Covered in deep learning notes."],
            },
            "visual_learning": {
                "flowchart": [{"step": 1, "title": "Forward", "detail": "Predict"}],
                "concept_map": [{"from_node": "Backpropagation", "relation": "uses", "to_node": "Chain Rule"}],
                "comparison_table": {"headers": ["Activation", "Gradient"], "rows": [["Sigmoid", "Saturates"], ["ReLU", "Stable >0"]]},
            },
        }
        with patch.object(learning_service, "retrieve_context", return_value=SAMPLE_DOC_TEXT), \
             patch.object(learning_service, "_call_groq_json", return_value=mock_pack):
            pack = learning_service.generate_learning_pack("Backpropagation", SAMPLE_DOC_TEXT, document_id="doc-1")
        self.assertIn("concept_explanation", pack)
        self.assertIn("study_notes", pack)
        self.assertIn("practical_examples", pack)
        self.assertIn("visual_learning", pack)

        # Fallback when Groq returns None
        with patch.object(learning_service, "retrieve_context", return_value=SAMPLE_DOC_TEXT), \
             patch.object(learning_service, "_call_groq_json", return_value=None):
            fb = learning_service.generate_learning_pack("Backpropagation", SAMPLE_DOC_TEXT, document_id="doc-1")
        self.assertIn("Backpropagation", fb["concept_explanation"]["definition"])
        self.assertTrue(len(fb["study_notes"]["key_points"]) >= 1)

    def test_flashcards_deduplicate_and_filter_empty(self):
        mock_fc = {
            "flashcards": [
                {"front": "What does Backpropagation use?", "back": "Chain rule of calculus."},
                {"front": "what does backpropagation use?", "back": "Duplicate front."},
                {"front": "", "back": "Empty front should be skipped."},
                {"front": "Why use ReLU over Sigmoid?", "back": "Mitigates vanishing gradients."},
            ]
        }
        with patch.object(learning_service, "retrieve_context", return_value=SAMPLE_DOC_TEXT), \
             patch.object(learning_service, "_call_groq_json", return_value=mock_fc):
            cards = learning_service.generate_flashcards_for_topic("Backpropagation", "doc-1", SAMPLE_DOC_TEXT, count=6)

        self.assertEqual(len(cards), 2)
        self.assertEqual(cards[0]["front"], "What does Backpropagation use?")
        self.assertEqual(cards[1]["front"], "Why use ReLU over Sigmoid?")

    def test_rag_retrieval_and_doubt_solver_grounding(self):
        chunks = [
            "Backpropagation computes loss gradients using the chain rule of calculus.",
            "Binary Search requires a sorted array and runs in O(log n) time complexity.",
        ]
        # Test keyword fallback mode explicitly without requiring HF network calls
        with patch.object(rag_service, "get_model", return_value=None):
            idx = rag_service.RAGIndex(chunks)
            retrieved = idx.retrieve("chain rule backpropagation", top_k=1)
        self.assertEqual(len(retrieved), 1)
        self.assertIn("Backpropagation", retrieved[0])

        # Grounded Groq reply
        with patch.object(learning_service, "retrieve_context", return_value=chunks[0]), \
             patch.object(learning_service, "groq_chat_completion", return_value=("It uses the chain rule.", False)):
            res = learning_service.answer_doubt("How does backpropagation work?", "Backpropagation", "doc-1", SAMPLE_DOC_TEXT)
        self.assertTrue(res["grounded_in_material"])
        self.assertIn("chain rule", res["answer"])

        # Out-of-scope response flagged by [Not in uploaded material]
        with patch.object(learning_service, "retrieve_context", return_value=chunks[0]), \
             patch.object(learning_service, "groq_chat_completion", return_value=("[Not in uploaded material] Quantum computing is absent.", False)):
            res_oob = learning_service.answer_doubt("Explain quantum teleportation", "Backpropagation", "doc-1", SAMPLE_DOC_TEXT)
        self.assertFalse(res_oob["grounded_in_material"])
        self.assertNotIn("[Not in uploaded material]", res_oob["answer"])

        # Deterministic rate-limit fallback for unrelated question must NOT falsely match stopwords ("explain", "what", "with")
        with patch.object(learning_service, "retrieve_context", return_value=chunks[0]), \
             patch.object(learning_service, "groq_chat_completion", return_value=(None, True)):
            res_fb_oob = learning_service.answer_doubt("What does quantum teleportation explain with qubits?", "Backpropagation", "doc-1", SAMPLE_DOC_TEXT)
        self.assertFalse(res_fb_oob["grounded_in_material"])
        self.assertIn("temporarily busy", res_fb_oob["answer"].lower())

        # Empty context -> explicit not grounded message
        res_empty = learning_service.answer_doubt("What is chain rule?", "Unknown", "", "")
        self.assertFalse(res_empty["grounded_in_material"])

    def test_youtube_fallback_and_api_verification(self):
        # Missing API key -> clearly labelled search links, empty verified videos
        with patch.object(learning_service.settings, "YOUTUBE_API_KEY", ""):
            yt_fb = learning_service.fetch_youtube_tutorials("Backpropagation", subtopics=["Chain Rule"])
        self.assertEqual(yt_fb["source"], "search_fallback")
        self.assertFalse(yt_fb["api_configured"])
        self.assertEqual(yt_fb["videos"], [])
        self.assertTrue(all(lnk["is_search_link"] and "youtube.com/results" in lnk["url"] for lnk in yt_fb["search_links"]))

        # Valid API key -> filters only processed & public videos
        search_resp = MagicMock()
        search_resp.raise_for_status = MagicMock()
        search_resp.json.return_value = {"items": [{"id": {"videoId": "vid1"}}, {"id": {"videoId": "vid_priv"}}]}

        details_resp = MagicMock()
        details_resp.raise_for_status = MagicMock()
        details_resp.json.return_value = {
            "items": [
                {
                    "id": "vid1",
                    "status": {"uploadStatus": "processed", "privacyStatus": "public"},
                    "snippet": {"title": "Backprop Explained", "channelTitle": "EduChan", "thumbnails": {"medium": {"url": "https://img.example/1.jpg"}}},
                    "contentDetails": {"duration": "PT12M05S"},
                },
                {
                    "id": "vid_priv",
                    "status": {"uploadStatus": "processed", "privacyStatus": "private"},
                    "snippet": {"title": "Private", "channelTitle": "X", "thumbnails": {}},
                    "contentDetails": {"duration": "PT5M"},
                },
            ]
        }
        with patch.object(learning_service.settings, "YOUTUBE_API_KEY", "fake-yt-key"), \
             patch.object(learning_service.requests, "get", side_effect=[search_resp, details_resp]):
            yt_api = learning_service.fetch_youtube_tutorials("Backpropagation")
        self.assertEqual(yt_api["source"], "youtube_api")
        self.assertEqual(len(yt_api["videos"]), 1)
        self.assertEqual(yt_api["videos"][0]["video_id"], "vid1")
        self.assertEqual(yt_api["videos"][0]["duration"], "12:05")
        self.assertTrue(yt_api["videos"][0]["is_verified_video"])


if __name__ == "__main__":
    unittest.main()
