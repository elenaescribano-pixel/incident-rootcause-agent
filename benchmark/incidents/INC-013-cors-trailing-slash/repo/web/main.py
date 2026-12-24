from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from web import settings

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=settings.CORS_ALLOW_METHODS,
    allow_headers=["Content-Type", "Authorization"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
