from datetime import datetime
from bson import ObjectId
from typing import Optional, Dict, Any
from app.database import users_collection


class UserModel:
    """
    User model - MongoDB users collection ki wrapper.
    Database operations (CRUD) ikkada untayi.
    """

    COLLECTION = "users"

    # ---------- Schema / Structure ----------
    @staticmethod
    def schema() -> Dict[str, Any]:
        """
        Reference schema for a user document in MongoDB.
        (MongoDB schema-less, so this is just for documentation.)
        """
        return {
            "_id": "ObjectId",
            "name": "string",
            "email": "string (unique)",
            "password": "string (bcrypt hashed)",
            "created_at": "datetime",
            "updated_at": "datetime",
        }

    # ---------- CRUD Operations ----------
    @staticmethod
    async def create(
        name: str,
        email: str,
        hashed_password: str = "",
        picture: str = "",
        provider: str = "local",
    ) -> Dict[str, Any]:
        """Create a new user and return the inserted document."""
        now = datetime.utcnow()
        doc = {
            "name": name,
            "email": email,
            "password": hashed_password,
            "picture": picture,
            "provider": provider,
            "created_at": now,
            "updated_at": now,
        }
        result = await users_collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    @staticmethod
    async def find_by_email(email: str) -> Optional[Dict[str, Any]]:
        """Find a user by email."""
        return await users_collection.find_one({"email": email})

    @staticmethod
    async def find_by_id(user_id: str) -> Optional[Dict[str, Any]]:
        """Find a user by id (string)."""
        try:
            return await users_collection.find_one({"_id": ObjectId(user_id)})
        except Exception:
            return None

    @staticmethod
    async def exists(email: str) -> bool:
        """Check if a user with given email already exists."""
        user = await users_collection.find_one({"email": email}, {"_id": 1})
        return user is not None

    @staticmethod
    async def update(user_id: str, updates: Dict[str, Any]) -> bool:
        """Update user fields. Returns True if modified."""
        updates["updated_at"] = datetime.utcnow()
        result = await users_collection.update_one(
            {"_id": ObjectId(user_id)},
            {"$set": updates}
        )
        return result.modified_count > 0

    @staticmethod
    async def delete(user_id: str) -> bool:
        """Delete a user by id."""
        result = await users_collection.delete_one({"_id": ObjectId(user_id)})
        return result.deleted_count > 0

    # ---------- Serializer ----------
    @staticmethod
    def to_public(user: Dict[str, Any]) -> Dict[str, Any]:
        """Remove sensitive fields (password) before returning to client."""
        if not user:
            return {}
        return {
            "id": str(user["_id"]),
            "name": user.get("name", ""),
            "email": user.get("email", ""),
            "picture": user.get("picture", ""),
            "provider": user.get("provider", "local"),
            "created_at": user.get("created_at"),
        }