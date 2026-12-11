import os
import uvicorn

if __name__ == "__main__":
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    is_prod = os.getenv("ENV", "development").strip().lower() == "production"
    uvicorn.run("app.main:app", host=host, port=port, reload=not is_prod)
