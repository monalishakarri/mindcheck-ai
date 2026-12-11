from datetime import datetime
import hashlib
from typing import Any, Dict, List, Optional
from bson import ObjectId
from app.database import documents_collection


class DocumentModel:
    """
    Document model - Uploaded or pasted study material.
    """

    COLLECTION = "documents"

    @staticmethod
    def compute_hash(text: str) -> str:
        """Compute deterministic SHA-256 hash of normalized text for duplicate detection."""
        normalized = " ".join((text or "").split()).lower()
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    @staticmethod
    async def create(
        user_id: str,
        filename: str,
        text: str,
        chunks: List[str],
        topics: List[str],
        file_type: str,
        file_path: str = "",
        content_hash: str = "",
    ) -> Dict[str, Any]:
        doc_hash = content_hash or DocumentModel.compute_hash(text)
        doc = {
            "user_id": user_id,
            "filename": filename,
            "file_path": file_path,
            "content_hash": doc_hash,
            "text": text,
            "chunks": chunks,
            "topics": topics,
            "file_type": file_type,
            "char_count": len(text),
            "uploaded_at": datetime.utcnow(),
        }
        result = await documents_collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    @staticmethod
    async def find_by_id(document_id: str) -> Optional[Dict[str, Any]]:
        try:
            return await documents_collection.find_one({"_id": ObjectId(document_id)})
        except Exception:
            return None

    @staticmethod
    async def find_by_id_and_user(
        document_id: str, user_id: str
    ) -> Optional[Dict[str, Any]]:
        """Ensure document belongs to user (user isolation)."""
        try:
            return await documents_collection.find_one({
                "_id": ObjectId(document_id),
                "user_id": user_id,
            })
        except Exception:
            return None

    @staticmethod
    async def find_duplicate(
        user_id: str, content_hash: str, filename: str = ""
    ) -> Optional[Dict[str, Any]]:
        """Detect duplicate study material by content hash or identical filename+hash."""
        query: Dict[str, Any] = {"user_id": user_id, "content_hash": content_hash}
        existing = await documents_collection.find_one(query, {"text": 0, "chunks": 0})
        if existing:
            return existing
        if filename:
            by_name = await documents_collection.find_one(
                {"user_id": user_id, "filename": filename},
                {"text": 0, "chunks": 0},
            )
            if by_name:
                return by_name
        return None

    @staticmethod
    async def list_by_user(
        user_id: str, exclude_fields: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """List all documents for a user (newest first), excluding heavy fields."""
        projection = {field: 0 for field in (exclude_fields or ["text", "chunks"])}
        cursor = documents_collection.find(
            {"user_id": user_id}, projection
        ).sort("uploaded_at", -1)

        docs = []
        async for d in cursor:
            docs.append(d)
        return docs

    @staticmethod
    async def update_topics(document_id: str, topics: List[str]) -> bool:
        result = await documents_collection.update_one(
            {"_id": ObjectId(document_id)},
            {"$set": {"topics": topics}},
        )
        return result.modified_count > 0

    @staticmethod
    async def delete(document_id: str, user_id: str) -> bool:
        result = await documents_collection.delete_one({
            "_id": ObjectId(document_id),
            "user_id": user_id,
        })
        return result.deleted_count > 0

    @staticmethod
    async def count_by_user(user_id: str) -> int:
        return await documents_collection.count_documents({"user_id": user_id})

    @staticmethod
    def to_public(doc: Dict[str, Any], include_text: bool = False) -> Dict[str, Any]:
        if not doc:
            return {}
        public = {
            "id": str(doc["_id"]),
            "filename": doc["filename"],
            "topics": doc.get("topics", []),
            "file_type": doc.get("file_type"),
            "char_count": doc.get("char_count", 0),
            "uploaded_at": doc.get("uploaded_at"),
        }
        if include_text:
            public["text"] = doc.get("text", "")
            public["chunks"] = doc.get("chunks", [])
        return public
