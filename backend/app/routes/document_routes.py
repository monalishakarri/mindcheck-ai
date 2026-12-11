import os
import shutil
from bson import ObjectId
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from app.database import results_collection
from app.models.document import DocumentModel
from app.schemas.document_schema import PasteDocumentRequest
from app.services.document_processor import chunk_text, extract_text
from app.services.quiz_generator import extract_topics
from app.services.rag_service import build_index, remove_index
from app.utils.dependencies import get_current_user

router = APIRouter()

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

ALLOWED = {".pdf", ".docx", ".pptx", ".txt"}
MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB limit


def _compute_doc_learning_status(attempts: int, last_score: float | None, avg_score: float | None) -> str:
    """Derive document learning status strictly from real quiz attempts."""
    if attempts == 0 or last_score is None:
        return "Not Started"
    ref_score = avg_score if (attempts >= 2 and avg_score is not None) else last_score
    if last_score >= 80 and (attempts >= 2 or ref_score >= 80):
        return "Mastered"
    if last_score < 60:
        return "Needs Improvement"
    return "In Progress"


@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    allow_duplicate: bool = Query(default=False),
    user=Depends(get_current_user),
):
    """
    Upload a document (PDF, DOCX, PPTX, TXT), check duplicates, extract text,
    chunk and index it, extract topics, and store in MongoDB.
    """
    if not file.filename:
        raise HTTPException(400, "Filename is required.")

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED:
        raise HTTPException(
            400,
            f"Unsupported file type: '{ext}'. Allowed types are: PDF (.pdf), Word (.docx), PowerPoint (.pptx), Text (.txt)",
        )

    unique_filename = f"{ObjectId()}{ext}"
    file_path = os.path.join(UPLOAD_DIR, unique_filename)
    total_bytes = 0
    try:
        with open(file_path, "wb") as f:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_FILE_SIZE_BYTES:
                    raise HTTPException(
                        413,
                        "File exceeds the 20 MB upload limit. Please upload a smaller study document.",
                    )
                f.write(chunk)
    except HTTPException:
        if os.path.exists(file_path):
            os.remove(file_path)
        raise

    if total_bytes == 0:
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(400, "Uploaded file is empty (0 bytes).")

    try:
        text = extract_text(file_path)
        print(f"[Upload] Extracted text length: {len(text)} chars from {file.filename} ({ext}, {total_bytes} bytes)")
    except Exception as e:
        print(f"[Upload] Extraction failed: {str(e)}")
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(400, f"Failed to extract text from {ext} file: {str(e)}")

    if not text or len(text.strip()) < 20:
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(
            400,
            "Insufficient readable text found in document (minimum 20 characters required). Ensure the file is not scanned-only, empty, or password-protected.",
        )

    content_hash = DocumentModel.compute_hash(text)
    if not allow_duplicate:
        dup = await DocumentModel.find_duplicate(user["user_id"], content_hash, file.filename)
        if dup:
            if os.path.exists(file_path):
                os.remove(file_path)
            raise HTTPException(
                status_code=409,
                detail={
                    "message": f"Duplicate study material detected: '{dup.get('filename')}' already exists in your library.",
                    "existing_document_id": str(dup["_id"]),
                    "existing_filename": dup.get("filename"),
                },
            )

    chunks = chunk_text(text)
    print(f"[Upload] Created {len(chunks)} text chunks.")

    topics = extract_topics("pending", text)

    doc = await DocumentModel.create(
        user_id=user["user_id"],
        filename=file.filename,
        text=text,
        chunks=chunks,
        topics=topics,
        file_type=ext.lstrip("."),
        file_path=file_path,
        content_hash=content_hash,
    )

    build_index(str(doc["_id"]), chunks)
    public_doc = DocumentModel.to_public(doc)
    public_doc["chunk_count"] = len(chunks)
    return public_doc


@router.post("/paste")
async def paste_document(
    req: PasteDocumentRequest,
    allow_duplicate: bool = Query(default=False),
    user=Depends(get_current_user),
):
    """
    Accept directly pasted text study material, check duplicates, chunk and index it,
    extract topics, and save as a new document in MongoDB.
    """
    title = (req.title or "").strip()
    text = (req.text or "").strip()

    if not title:
        raise HTTPException(400, "Please provide a title for your pasted study material.")
    if not text:
        raise HTTPException(400, "Pasted text content cannot be empty.")
    if len(text) < 20:
        raise HTTPException(400, "Pasted text is too short. Please provide at least 20 characters of study notes.")
    if len(text) > 500_000:
        raise HTTPException(413, "Pasted text exceeds the 500,000 character limit.")

    clean_filename = f"{title}.txt" if not title.lower().endswith(".txt") else title
    content_hash = DocumentModel.compute_hash(text)
    if not allow_duplicate:
        dup = await DocumentModel.find_duplicate(user["user_id"], content_hash, clean_filename)
        if dup:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": f"Duplicate study material detected: '{dup.get('filename')}' already exists in your library.",
                    "existing_document_id": str(dup["_id"]),
                    "existing_filename": dup.get("filename"),
                },
            )

    unique_filename = f"{ObjectId()}.txt"
    file_path = os.path.join(UPLOAD_DIR, unique_filename)

    try:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(text)
    except Exception as e:
        print(f"[Paste] Warning: Could not save text file to disk: {e}")
        file_path = ""

    chunks = chunk_text(text)
    print(f"[Paste] Created {len(chunks)} text chunks for '{title}'.")

    topics = extract_topics("pending", text)

    doc = await DocumentModel.create(
        user_id=user["user_id"],
        filename=clean_filename,
        text=text,
        chunks=chunks,
        topics=topics,
        file_type="txt",
        file_path=file_path,
        content_hash=content_hash,
    )

    build_index(str(doc["_id"]), chunks)
    public_doc = DocumentModel.to_public(doc)
    public_doc["chunk_count"] = len(chunks)
    return public_doc


@router.get("/list")
async def list_documents(user=Depends(get_current_user)):
    """List user documents enriched with real quiz attempt statistics and learning status."""
    docs = await DocumentModel.list_by_user(user["user_id"])

    # Aggregate real attempt stats from results collection (deduplicated by quiz_id)
    doc_stats = {}
    seen_quiz_ids = set()
    cursor = results_collection.find({"user_id": user["user_id"]}).sort("submitted_at", -1)
    async for r in cursor:
        qid = str(r.get("quiz_id", "") or "")
        if qid:
            if qid in seen_quiz_ids:
                continue
            seen_quiz_ids.add(qid)
        did = str(r.get("document_id", ""))
        if not did:
            continue
        score = float(r.get("analysis", {}).get("overall_score", 0))
        submitted = r.get("submitted_at")
        entry = doc_stats.setdefault(did, {"scores": [], "last_score": None, "last_attempted_at": None})
        entry["scores"].append(score)
        if entry["last_score"] is None:
            entry["last_score"] = score
            entry["last_attempted_at"] = submitted

    enriched = []
    for d in docs:
        pub = DocumentModel.to_public(d)
        did = pub["id"]
        st = doc_stats.get(did)
        attempts = len(st["scores"]) if st else 0
        last_score = st["last_score"] if st else None
        avg_score = round(sum(st["scores"]) / attempts, 1) if attempts > 0 else None
        last_dt = st["last_attempted_at"].isoformat() if (st and st.get("last_attempted_at")) else None

        pub["attempts_count"] = attempts
        pub["last_score"] = last_score
        pub["average_score"] = avg_score
        pub["last_attempted_at"] = last_dt
        pub["learning_status"] = _compute_doc_learning_status(attempts, last_score, avg_score)
        enriched.append(pub)

    return enriched


@router.get("/{document_id}")
async def get_document(document_id: str, user=Depends(get_current_user)):
    """Fetch metadata and topics for a single document owned by the current user."""
    doc = await DocumentModel.find_by_id_and_user(document_id, user["user_id"])
    if not doc:
        raise HTTPException(404, "Document not found")
    return DocumentModel.to_public(doc)


@router.delete("/{document_id}")
async def delete_document(document_id: str, user=Depends(get_current_user)):
    """Delete document from MongoDB, uploads/, and FAISS vector store."""
    doc = await DocumentModel.find_by_id_and_user(document_id, user["user_id"])
    if not doc:
        raise HTTPException(404, "Document not found or you do not have permission to delete it")

    file_path = doc.get("file_path")
    if file_path and os.path.exists(file_path):
        try:
            os.remove(file_path)
        except Exception as e:
            print(f"[Delete] Warning: Could not remove file {file_path}: {e}")
    else:
        if os.path.exists(UPLOAD_DIR):
            for fname in os.listdir(UPLOAD_DIR):
                if fname.startswith(str(document_id)):
                    target = os.path.join(UPLOAD_DIR, fname)
                    try:
                        os.remove(target)
                    except Exception:
                        pass

    remove_index(str(document_id))

    success = await DocumentModel.delete(document_id, user["user_id"])
    if not success:
        raise HTTPException(404, "Failed to delete document from database")

    return {"message": "Document deleted successfully"}
