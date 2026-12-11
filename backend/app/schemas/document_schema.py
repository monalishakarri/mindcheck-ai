from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

class DocumentResponse(BaseModel):
    id: str
    filename: str
    topics: List[str] = []
    uploaded_at: datetime

class PasteDocumentRequest(BaseModel):
    title: str
    text: str
