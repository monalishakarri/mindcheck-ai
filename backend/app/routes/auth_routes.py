from fastapi import APIRouter, Depends, HTTPException
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from app.config import settings
from app.models.user import UserModel
from app.schemas.user_schema import GoogleAuthRequest, UserLogin, UserRegister
from app.utils.dependencies import get_current_user
from app.utils.security import create_access_token, hash_password, verify_password

router = APIRouter()


@router.post("/register")
async def register(user: UserRegister):
    clean_name = (user.name or "").strip()
    clean_email = user.email.lower().strip()
    if len(clean_name) < 2:
        raise HTTPException(status_code=400, detail="Name must be at least 2 characters long")
    if len(user.password or "") < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters long")

    if await UserModel.exists(clean_email) or await UserModel.exists(user.email.strip()):
        raise HTTPException(status_code=400, detail="Email already registered")

    db_user = await UserModel.create(
        name=clean_name,
        email=clean_email,
        hashed_password=hash_password(user.password),
        picture="",
        provider="local",
    )

    token = create_access_token({
        "user_id": str(db_user["_id"]),
        "email": db_user["email"],
    })

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": UserModel.to_public(db_user),
    }


@router.post("/login")
async def login(user: UserLogin):
    clean_email = user.email.lower().strip()
    db_user = await UserModel.find_by_email(clean_email)
    if not db_user and clean_email != user.email.strip():
        db_user = await UserModel.find_by_email(user.email.strip())
    if not db_user:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if not db_user.get("password") and db_user.get("provider") == "google":
        raise HTTPException(
            status_code=400,
            detail="This account was registered with Google. Please click 'Sign In with Google'.",
        )

    if not verify_password(user.password, db_user.get("password", "")):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token({
        "user_id": str(db_user["_id"]),
        "email": db_user["email"],
    })

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": UserModel.to_public(db_user),
    }


@router.post("/google")
async def google_auth(req: GoogleAuthRequest):
    """
    Verify Google OAuth credential token against settings.GOOGLE_CLIENT_ID,
    find or create user in MongoDB, and return standard JWT access token.
    """
    credential = req.credential or req.token or req.access_token
    if not credential:
        raise HTTPException(status_code=400, detail="Google credential token is required")

    try:
        audience = settings.GOOGLE_CLIENT_ID or None
        idinfo = id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            audience,
        )
    except Exception as e:
        print(f"[Auth] Google OAuth verification error: {type(e).__name__}")
        raise HTTPException(
            status_code=401,
            detail="Google authentication failed. Please sign in again with a valid Google account.",
        )

    if not idinfo or "email" not in idinfo:
        raise HTTPException(status_code=401, detail="Invalid Google token payload")

    email = idinfo["email"].lower().strip()
    name = idinfo.get("name") or email.split("@")[0]
    picture = idinfo.get("picture", "")

    db_user = await UserModel.find_by_email(email)
    if not db_user:
        dummy_hash = hash_password("google_oauth_dummy_secret")
        db_user = await UserModel.create(
            name=name,
            email=email,
            hashed_password=dummy_hash,
            picture=picture,
            provider="google",
        )
    else:
        if picture and not db_user.get("picture"):
            await UserModel.update(str(db_user["_id"]), {"picture": picture})
            db_user["picture"] = picture

    access_token = create_access_token({
        "user_id": str(db_user["_id"]),
        "email": db_user["email"],
    })

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": UserModel.to_public(db_user),
    }


@router.get("/me")
async def get_me(user=Depends(get_current_user)):
    """Return current authenticated user profile."""
    db_user = await UserModel.find_by_id(user["user_id"])
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    return UserModel.to_public(db_user)
