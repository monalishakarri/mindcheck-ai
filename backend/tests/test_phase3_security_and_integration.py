import io
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import docx
import fitz
import httpx
from fastapi import HTTPException
from jose import jwt
from pptx import Presentation

from app.config import settings
from app.main import app
from app.models.document import DocumentModel
from app.routes import analysis_routes, auth_routes, document_routes, learning_routes, quiz_routes
from app.schemas.document_schema import PasteDocumentRequest
from app.schemas.learning_schema import FlashcardStatusRequest
from app.schemas.quiz_schema import QuizGenerateRequest, QuizRetakeRequest
from app.schemas.user_schema import GoogleAuthRequest, UserLogin, UserRegister
from app.services import document_processor
from app.utils.security import create_access_token, decode_token, hash_password


class TestAuthSecurityAndValidation(unittest.IsolatedAsyncioTestCase):
    async def test_register_validation_and_case_insensitive_login(self):
        with self.assertRaises(HTTPException) as short_pw:
            await auth_routes.register(
                UserRegister(name="Alice", email="Alice@Example.com", password="123")
            )
        self.assertEqual(short_pw.exception.status_code, 400)

        with self.assertRaises(HTTPException) as short_name:
            await auth_routes.register(
                UserRegister(name=" ", email="Alice@Example.com", password="password123")
            )
        self.assertEqual(short_name.exception.status_code, 400)

        stored_users = {}

        async def fake_exists(email):
            return email in stored_users

        async def fake_create(name, email, hashed_password="", picture="", provider="local"):
            user_doc = {
                "_id": "507f1f77bcf86cd799439011",
                "name": name,
                "email": email,
                "password": hashed_password,
                "picture": picture,
                "provider": provider,
            }
            stored_users[email] = user_doc
            return user_doc

        async def fake_find_by_email(email):
            return stored_users.get(email)

        with patch.object(auth_routes.UserModel, "exists", new=AsyncMock(side_effect=fake_exists)), \
             patch.object(auth_routes.UserModel, "create", new=AsyncMock(side_effect=fake_create)), \
             patch.object(auth_routes.UserModel, "find_by_email", new=AsyncMock(side_effect=fake_find_by_email)):
            reg = await auth_routes.register(
                UserRegister(name="Alice Student", email="Alice@Example.com", password="password123")
            )
            self.assertEqual(reg["user"]["email"], "alice@example.com")
            self.assertIn("access_token", reg)

            # Duplicate email with different case must be rejected with 400
            with self.assertRaises(HTTPException) as dup:
                await auth_routes.register(
                    UserRegister(name="Alice Two", email="ALICE@example.com", password="password123")
                )
            self.assertEqual(dup.exception.status_code, 400)

            # Login succeeds regardless of casing
            logged = await auth_routes.login(UserLogin(email="ALICE@EXAMPLE.COM", password="password123"))
            self.assertEqual(logged["user"]["email"], "alice@example.com")

            # Wrong password rejected with 401
            with self.assertRaises(HTTPException) as bad_pw:
                await auth_routes.login(UserLogin(email="alice@example.com", password="wrongpassword"))
            self.assertEqual(bad_pw.exception.status_code, 401)

    async def test_google_auth_error_is_sanitized(self):
        with patch.object(
            auth_routes.id_token,
            "verify_oauth2_token",
            side_effect=ValueError("Wrong recipient 12345 internal client detail"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                await auth_routes.google_auth(GoogleAuthRequest(credential="bad-token"))
        self.assertEqual(ctx.exception.status_code, 401)
        self.assertNotIn("12345", str(ctx.exception.detail))

    def test_expired_and_tampered_jwt_rejected(self):
        valid = create_access_token({"user_id": "u1", "email": "u1@test.com"})
        self.assertEqual(decode_token(valid)["user_id"], "u1")

        expired_token = jwt.encode(
            {"user_id": "u1", "exp": datetime.utcnow() - timedelta(minutes=5)},
            settings.SECRET_KEY,
            algorithm=settings.ALGORITHM,
        )
        self.assertIsNone(decode_token(expired_token))
        self.assertIsNone(decode_token(valid + "tamper"))

    async def test_protected_routes_and_health_error_hygiene(self):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # Missing Bearer token -> 403/401
            r_unauth = await client.get("/api/documents/list")
            self.assertIn(r_unauth.status_code, (401, 403))

            # Invalid Bearer token -> 401
            r_bad = await client.get("/api/documents/list", headers={"Authorization": "Bearer invalid.jwt.token"})
            self.assertEqual(r_bad.status_code, 401)

            # Invalid request schema -> 422
            with patch("app.utils.dependencies.decode_token", return_value={"user_id": "u1", "email": "a@b.com"}):
                r_422 = await client.post(
                    "/api/quizzes/generate",
                    json={"document_id": "d1", "num_questions": 999},
                    headers={"Authorization": "Bearer faketok"},
                )
                self.assertEqual(r_422.status_code, 422)

            # Health endpoint masks raw Mongo exceptions
            fake_client = MagicMock()
            fake_client.admin.command = AsyncMock(side_effect=RuntimeError("mongodb://secret-uri:27017 failed"))
            with patch("app.main.client", fake_client):
                r_health = await client.get("/api/health")
            self.assertEqual(r_health.status_code, 200)
            self.assertEqual(r_health.json(), {"status": "degraded", "database": "unavailable"})


class TestDocumentExtractionAndUploadValidation(unittest.TestCase):
    def test_extract_pdf_docx_pptx_txt_and_corrupted_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # 1. PDF via PyMuPDF
            pdf_path = os.path.join(tmpdir, "sample.pdf")
            pdf_doc = fitz.open()
            page = pdf_doc.new_page()
            page.insert_text((50, 72), "Binary Search divides a sorted array in half recursively.")
            pdf_doc.save(pdf_path)
            pdf_doc.close()
            self.assertIn("Binary Search divides", document_processor.extract_text(pdf_path))

            # 2. DOCX via python-docx
            docx_path = os.path.join(tmpdir, "sample.docx")
            wdoc = docx.Document()
            wdoc.add_paragraph("Neural networks optimize weights through gradient descent.")
            wdoc.save(docx_path)
            self.assertIn("Neural networks optimize weights", document_processor.extract_text(docx_path))

            # 3. PPTX via python-pptx
            pptx_path = os.path.join(tmpdir, "sample.pptx")
            prs = Presentation()
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = "Virtual Memory"
            slide.placeholders[1].text = "Pages map to frames via the page table."
            prs.save(pptx_path)
            extracted_ppt = document_processor.extract_text(pptx_path)
            self.assertIn("Virtual Memory", extracted_ppt)
            self.assertIn("page table", extracted_ppt)

            # 4. TXT
            txt_path = os.path.join(tmpdir, "sample.txt")
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write("ACID stands for Atomicity, Consistency, Isolation, Durability.")
            self.assertIn("Atomicity", document_processor.extract_text(txt_path))

            # 5. Corrupted DOCX fails cleanly with exception (caught as HTTP 400 by upload route)
            bad_docx = os.path.join(tmpdir, "bad.docx")
            with open(bad_docx, "wb") as f:
                f.write(b"not-a-valid-zip-docx")
            with self.assertRaises(Exception):
                document_processor.extract_text(bad_docx)

            # 6. Unsupported extension
            bad_ext = os.path.join(tmpdir, "script.exe")
            with open(bad_ext, "wb") as f:
                f.write(b"MZ")
            with self.assertRaises(ValueError):
                document_processor.extract_text(bad_ext)

    def test_document_to_public_omits_internal_file_path(self):
        pub = DocumentModel.to_public({
            "_id": "507f1f77bcf86cd799439011",
            "filename": "notes.pdf",
            "file_path": "uploads/secret_internal_id.pdf",
            "file_type": "pdf",
            "topics": ["Algorithms"],
            "char_count": 500,
        })
        self.assertNotIn("file_path", pub)
        self.assertEqual(pub["filename"], "notes.pdf")


class TestCrossUserIsolationAndAnalyticsEmptyState(unittest.IsolatedAsyncioTestCase):
    async def test_cross_user_access_blocked_across_documents_quizzes_retake_flashcards(self):
        with patch.object(document_routes.DocumentModel, "find_by_id_and_user", new=AsyncMock(return_value=None)):
            with self.assertRaises(HTTPException) as d_get:
                await document_routes.get_document("doc-of-a", user={"user_id": "user-b"})
            self.assertEqual(d_get.exception.status_code, 404)

            with self.assertRaises(HTTPException) as d_del:
                await document_routes.delete_document("doc-of-a", user={"user_id": "user-b"})
            self.assertEqual(d_del.exception.status_code, 404)

            with self.assertRaises(HTTPException) as q_gen:
                await quiz_routes.generate(
                    QuizGenerateRequest(document_id="doc-of-a", num_questions=3),
                    user={"user_id": "user-b"},
                )
            self.assertEqual(q_gen.exception.status_code, 404)

        with patch.object(quiz_routes.ResultModel, "find_by_id_and_user", new=AsyncMock(return_value=None)):
            with self.assertRaises(HTTPException) as r_retake:
                await quiz_routes.retake_quiz(
                    QuizRetakeRequest(result_id="res-of-a"),
                    user={"user_id": "user-b"},
                )
            self.assertEqual(r_retake.exception.status_code, 404)

        with patch.object(learning_routes.FlashcardModel, "update_status", new=AsyncMock(return_value=False)):
            with self.assertRaises(HTTPException) as fc_patch:
                await learning_routes.update_flashcard_status(
                    "fc-of-a",
                    FlashcardStatusRequest(status="known"),
                    user={"user_id": "user-b"},
                )
            self.assertEqual(fc_patch.exception.status_code, 404)

    async def test_paste_validation_limits(self):
        with self.assertRaises(HTTPException) as too_short:
            await document_routes.paste_document(
                PasteDocumentRequest(title="Note", text="Too short"),
                user={"user_id": "u1"},
            )
        self.assertEqual(too_short.exception.status_code, 400)

        with self.assertRaises(HTTPException) as too_large:
            await document_routes.paste_document(
                PasteDocumentRequest(title="Huge Note", text="A" * 500_001),
                user={"user_id": "u1"},
            )
        self.assertEqual(too_large.exception.status_code, 413)

    async def test_analytics_empty_state_for_new_user_and_utc_streak(self):
        with patch.object(analysis_routes.ResultModel, "list_by_user", new=AsyncMock(return_value=[])), \
             patch.object(analysis_routes.DocumentModel, "list_by_user", new=AsyncMock(return_value=[])), \
             patch.object(analysis_routes.TopicProgressModel, "list_by_user", new=AsyncMock(return_value=[])):
            dash = await analysis_routes.dashboard(user={"user_id": "new-user"})

        self.assertEqual(dash["quiz_count"], 0)
        self.assertEqual(dash["average_score"], 0.0)
        self.assertEqual(dash["best_score"], 0.0)
        self.assertEqual(dash["learning_streak"], 0)
        self.assertEqual(dash["history"], [])
        self.assertEqual(dash["weak_topics"], [])
        self.assertIsNone(dash["category_averages"]["memory"])

        today_utc = datetime.utcnow().date()
        self.assertEqual(
            analysis_routes._compute_streak([today_utc, today_utc - timedelta(days=1), today_utc - timedelta(days=3)]),
            2,
        )


if __name__ == "__main__":
    unittest.main()
