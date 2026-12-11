from motor.motor_asyncio import AsyncIOMotorClient
from app.config import settings

client = AsyncIOMotorClient(settings.MONGODB_URL)
database = client[settings.DATABASE_NAME]

# Core Collections (existing)
users_collection = database["users"]
documents_collection = database["documents"]
quizzes_collection = database["quizzes"]
results_collection = database["results"]

# Personalized Learning Collections (extensions)
topic_progress_collection = database["topic_progress"]
learning_resources_collection = database["learning_resources"]
doubt_conversations_collection = database["doubt_conversations"]
flashcards_collection = database["flashcards"]
study_plans_collection = database["study_plans"]
