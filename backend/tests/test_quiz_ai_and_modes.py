import asyncio
import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import HTTPException

from app.schemas.quiz_schema import AnswerSubmit, QuizGenerateRequest, QuizSubmitRequest
from app.services import evaluation_service, quiz_generator
from app.routes import quiz_routes


OS_DOCUMENT_TEXT = (
    "Virtual Memory Management in Operating Systems allows processes to execute without fitting "
    "entirely in physical RAM. Paging divides logical memory into fixed-size blocks called pages "
    "and physical memory into frames of the same size. A page table maps logical page numbers to "
    "physical frame numbers, while the Translation Lookaside Buffer (TLB) caches recent page-table "
    "translations to reduce memory access latency. Page faults occur when a referenced page is not "
    "currently resident in physical memory, triggering the OS to load the page from backing store. "
    "Thrashing occurs when a process spends more time paging than executing instructions due to "
    "insufficient physical frames for its working set."
)


class _DummyDoc:
    def __init__(self, doc_id: str, user_id: str, text: str, topics=None, filename="os_notes.pdf"):
        self._data = {
            "_id": doc_id,
            "user_id": user_id,
            "filename": filename,
            "text": text,
            "topics": topics or ["Virtual Memory", "Paging"],
            "chunks": [text],
        }

    def get(self, k, default=None):
        return self._data.get(k, default)

    def __getitem__(self, k):
        return self._data[k]


class TestQuizGeneration(unittest.TestCase):
    def test_extract_topics_from_mocked_groq_and_fallback(self):
        mock_json = json.dumps({"topics": ["Virtual Memory", "Paging", "TLB Caching", "Thrashing"]})
        with patch.object(quiz_generator, "call_groq", return_value=mock_json):
            topics = quiz_generator.extract_topics("doc-1", OS_DOCUMENT_TEXT)
        self.assertEqual(topics, ["Virtual Memory", "Paging", "TLB Caching", "Thrashing"])

        with patch.object(quiz_generator, "call_groq", return_value=None):
            fallback_topics = quiz_generator.extract_topics("doc-2", OS_DOCUMENT_TEXT)
        self.assertTrue(len(fallback_topics) >= 1)
        self.assertTrue(all(isinstance(t, str) and t.strip() for t in fallback_topics))

    def test_generate_quiz_structure_relevance_and_normalization(self):
        mock_payload = {
            "questions": [
                {
                    "id": "q1",
                    "question": "Which hardware cache speeds up virtual-to-physical address translation?",
                    "options": [
                        "Translation Lookaside Buffer",
                        "Arithmetic Logic Unit",
                        "Interrupt Vector Table",
                        "DMA Controller",
                    ],
                    "correct_answer": "A",  # Letter normalization test
                    "question_type": "memory",
                    "topic": "Virtual Memory",
                    "subtopic": "TLB",
                    "explanation": "The TLB caches recent page-table translations to minimize access latency.",
                    "wrong_option_explanations": {
                        "Arithmetic Logic Unit": "ALU performs arithmetic/logic operations, not address caching.",
                    },
                },
                {
                    "id": "q2",
                    "question": "Why does thrashing severely degrade CPU utilization?",
                    "options": [
                        "Processes spend more time swapping pages than executing instructions",
                        "Pages are compressed indefinitely inside registers",
                        "The TLB permanently locks all frames",
                        "Context switches are completely disabled",
                    ],
                    "correct_answer": "Processes spend more time swapping pages than executing instructions",
                    "question_type": "understanding",
                    "topic": "Virtual Memory",
                    "subtopic": "Thrashing",
                    "explanation": "Insufficient frames cause repeated page faults and continuous disk paging.",
                },
            ]
        }

        with patch.object(quiz_generator, "retrieve_context", return_value=OS_DOCUMENT_TEXT), \
             patch.object(quiz_generator, "call_groq", return_value=json.dumps(mock_payload)):
            questions = quiz_generator.generate_quiz(
                document_id="doc-1",
                full_text=OS_DOCUMENT_TEXT,
                num_questions=2,
                difficulty="medium",
                topics=["Virtual Memory"],
                question_types=["memory", "understanding"],
            )

        self.assertEqual(len(questions), 2)
        for q in questions:
            self.assertEqual(len(q["options"]), 4)
            self.assertEqual(len(set(o.lower() for o in q["options"])), 4)
            self.assertIn(q["correct_answer"], q["options"])
            self.assertEqual(q["difficulty"], "medium")
            self.assertEqual(q["topic"], "Virtual Memory")
            self.assertTrue(q["explanation"])
            wrong_opts = [o for o in q["options"] if o != q["correct_answer"]]
            for wo in wrong_opts:
                self.assertIn(wo, q["wrong_option_explanations"])
                self.assertTrue(q["wrong_option_explanations"][wo].strip())

        self.assertEqual(questions[0]["correct_answer"], "Translation Lookaside Buffer")

    def test_generate_quiz_excludes_repeated_questions_and_tops_up(self):
        repeated = "Which hardware cache speeds up virtual-to-physical address translation?"
        mock_payload = {
            "questions": [
                {
                    "question": repeated,
                    "options": ["TLB", "ALU", "Cache", "ROM"],
                    "correct_answer": "TLB",
                    "topic": "Virtual Memory",
                },
                {
                    "question": "What event occurs when a referenced page is absent from physical memory?",
                    "options": ["Page fault", "Cache hit", "Bus lock", "Fork"],
                    "correct_answer": "Page fault",
                    "topic": "Virtual Memory",
                },
            ]
        }
        with patch.object(quiz_generator, "retrieve_context", return_value=OS_DOCUMENT_TEXT), \
             patch.object(quiz_generator, "call_groq", return_value=json.dumps(mock_payload)):
            questions = quiz_generator.generate_quiz(
                document_id="doc-1",
                full_text=OS_DOCUMENT_TEXT,
                num_questions=3,
                difficulty="hard",
                topics=["Virtual Memory"],
                question_types=["memory", "understanding", "application"],
                exclude_questions=[repeated],
            )

        self.assertEqual(len(questions), 3)
        q_texts = [q["question"] for q in questions]
        self.assertNotIn(repeated, q_texts)
        self.assertEqual(len(set(q_texts)), 3)

    def test_fallback_quiz_single_paragraph_produces_distinct_questions(self):
        with patch.object(quiz_generator, "retrieve_context", return_value=OS_DOCUMENT_TEXT), \
             patch.object(quiz_generator, "call_groq", return_value=None):
            questions = quiz_generator.generate_quiz(
                document_id="doc-1",
                full_text=OS_DOCUMENT_TEXT,
                num_questions=4,
                difficulty="easy",
                topics=["Virtual Memory", "Paging"],
                question_types=["memory", "understanding"],
            )

        self.assertEqual(len(questions), 4)
        self.assertEqual(len(set(q["question"] for q in questions)), 4)
        for q in questions:
            self.assertEqual(len(q["options"]), 4)
            self.assertIn(q["correct_answer"], q["options"])
            self.assertEqual(q["difficulty"], "easy")


class TestPracticeAndAssessmentModes(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.questions = [
            {
                "id": "q1",
                "question": "What does TLB stand for?",
                "options": [
                    "Translation Lookaside Buffer",
                    "Transfer Load Block",
                    "Table Lookup Byte",
                    "Thread Lock Base",
                ],
                "correct_answer": "Translation Lookaside Buffer",
                "question_type": "memory",
                "cognitive_level": "memory",
                "difficulty": "medium",
                "topic": "Virtual Memory",
                "subtopic": "TLB",
                "explanation": "TLB is a hardware cache of recent virtual-to-physical page translations.",
                "wrong_option_explanations": {
                    "Transfer Load Block": "Transfer Load Block is not an address-translation cache.",
                },
            },
            {
                "id": "q2",
                "question": "What triggers a page fault?",
                "options": [
                    "Accessing a page not currently in physical RAM",
                    "CPU temperature spike",
                    "Arithmetic overflow",
                    "Exceeding stack frame limit",
                ],
                "correct_answer": "Accessing a page not currently in physical RAM",
                "question_type": "understanding",
                "cognitive_level": "understanding",
                "difficulty": "medium",
                "topic": "Paging",
                "subtopic": "Page Faults",
                "explanation": "A page fault occurs when a mapped page resides on disk rather than RAM.",
                "wrong_option_explanations": {
                    "Arithmetic overflow": "Arithmetic overflow triggers a math exception, not a page fault.",
                },
            },
        ]

    def test_evaluate_answers_practice_feedback_and_cognitive_metrics(self):
        analysis = evaluation_service.evaluate_answers(
            self.questions,
            {"q1": "Translation Lookaside Buffer", "q2": "Arithmetic overflow"},
            quiz_id="quiz-123",
            default_difficulty="medium",
        )
        self.assertEqual(analysis["overall_score"], 50.0)
        self.assertEqual(analysis["correct_count"], 1)
        self.assertEqual(analysis["total_questions"], 2)
        # Untested 'application' cognitive category must be omitted instead of reporting artificial 0%
        self.assertEqual(analysis["category_scores"]["memory"], 100.0)
        self.assertEqual(analysis["category_scores"]["understanding"], 0.0)
        self.assertNotIn("application", analysis["category_scores"])

        r1, r2 = analysis["detailed_results"]
        self.assertTrue(r1["is_correct"])
        self.assertEqual(r1["wrong_option_explanation"], "")
        self.assertFalse(r2["is_correct"])
        self.assertEqual(
            r2["wrong_option_explanation"],
            "Arithmetic overflow triggers a math exception, not a page fault.",
        )
        self.assertEqual(r2["correct_answer"], "Accessing a page not currently in physical RAM")
        self.assertEqual(r2["quiz_attempt_id"], "quiz-123")

    def test_check_match_supports_letter_and_semantic_equivalent(self):
        opts = ["CPU Scheduling", "Deadlock Avoidance", "Paging", "Spooling"]
        matched_letter, score_letter = evaluation_service._check_match("C", "Paging", opts)
        self.assertTrue(matched_letter)
        self.assertEqual(score_letter, 1.0)

        with patch.object(evaluation_service, "get_sim_model", return_value=None):
            mismatch, _ = evaluation_service._check_match("Spooling", "Paging", opts)
            self.assertFalse(mismatch)

    async def test_assessment_hides_answers_while_practice_includes_them(self):
        fake_doc = _DummyDoc("doc-1", "user-a", OS_DOCUMENT_TEXT)
        fake_quizzes_col = MagicMock()
        fake_quizzes_col.insert_one = AsyncMock(return_value=SimpleNamespace(inserted_id="quiz-xyz"))

        with patch.object(quiz_routes.DocumentModel, "find_by_id_and_user", new=AsyncMock(return_value=fake_doc)), \
             patch.object(quiz_routes, "generate_quiz", return_value=self.questions), \
             patch.object(quiz_routes, "quizzes_collection", fake_quizzes_col):
            assess_resp = await quiz_routes.generate(
                QuizGenerateRequest(document_id="doc-1", num_questions=2, difficulty="medium", mode="assessment"),
                user={"user_id": "user-a"},
            )
            practice_resp = await quiz_routes.generate(
                QuizGenerateRequest(document_id="doc-1", num_questions=2, difficulty="medium", mode="practice"),
                user={"user_id": "user-a"},
            )

        self.assertEqual(assess_resp["mode"], "assessment")
        for q in assess_resp["questions"]:
            self.assertNotIn("correct_answer", q)
            self.assertNotIn("explanation", q)
            self.assertNotIn("wrong_option_explanations", q)

        self.assertEqual(practice_resp["mode"], "practice")
        for q in practice_resp["questions"]:
            self.assertIn("correct_answer", q)
            self.assertIn("explanation", q)
            self.assertIn("wrong_option_explanations", q)

        # GET /{quiz_id} also strips answers for assessment quizzes
        with patch.object(
            quiz_routes.QuizModel,
            "find_by_id_and_user",
            new=AsyncMock(return_value={"_id": "quiz-xyz", "document_id": "doc-1", "mode": "assessment", "questions": self.questions}),
        ):
            fetched = await quiz_routes.get_quiz("quiz-xyz", user={"user_id": "user-a"})
        for q in fetched["questions"]:
            self.assertNotIn("correct_answer", q)
            self.assertNotIn("explanation", q)

    async def test_concurrent_submit_does_not_create_duplicate_results(self):
        quiz_obj = {
            "_id": "quiz-concurrent",
            "user_id": "user-a",
            "document_id": "doc-1",
            "difficulty": "medium",
            "mode": "assessment",
            "questions": self.questions,
        }
        stored_results = []

        async def fake_find_one(query):
            for r in stored_results:
                if r["user_id"] == query["user_id"] and r["quiz_id"] == query["quiz_id"]:
                    return r
            return None

        async def fake_insert_one(doc):
            copied = dict(doc)
            copied["_id"] = f"res-{len(stored_results) + 1}"
            stored_results.append(copied)
            return SimpleNamespace(inserted_id=copied["_id"])

        fake_results_col = MagicMock()
        fake_results_col.find_one = AsyncMock(side_effect=fake_find_one)
        fake_results_col.insert_one = AsyncMock(side_effect=fake_insert_one)

        req = QuizSubmitRequest(
            quiz_id="quiz-concurrent",
            mode="assessment",
            answers=[
                AnswerSubmit(question_id="q1", answer="Translation Lookaside Buffer"),
                AnswerSubmit(question_id="q2", answer="Accessing a page not currently in physical RAM"),
            ],
        )

        with patch.object(quiz_routes.QuizModel, "find_by_id_and_user", new=AsyncMock(return_value=quiz_obj)), \
             patch.object(quiz_routes.DocumentModel, "find_by_id_and_user", new=AsyncMock(return_value=_DummyDoc("doc-1", "user-a", OS_DOCUMENT_TEXT))), \
             patch.object(quiz_routes, "results_collection", fake_results_col), \
             patch.object(quiz_routes, "generate_ai_feedback_with_status", return_value={"feedback": "Great job!", "ai_feedback_available": True, "ai_feedback_notice": "", "rate_limited": False}), \
             patch.object(quiz_routes.TopicProgressModel, "record_attempt_topics", new=AsyncMock()), \
             patch.object(quiz_routes.StudyPlanModel, "log_activity", new=AsyncMock()):
            res1, res2 = await asyncio.gather(
                quiz_routes.submit(req, user={"user_id": "user-a"}),
                quiz_routes.submit(req, user={"user_id": "user-a"}),
            )

        self.assertEqual(len(stored_results), 1)
        self.assertEqual(res1["result_id"], res2["result_id"])
        self.assertTrue(res1.get("already_submitted") or res2.get("already_submitted"))


if __name__ == "__main__":
    unittest.main()
