from fastapi import FastAPI, Header
from fastapi.middleware.cors import CORSMiddleware

ALLOWED_ORIGINS = ["https://dashboard.example.com"]

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Request-Id"],
)


@app.get("/me")
def me(authorization: str | None = Header(default=None)) -> dict:
    return {"authenticated": authorization is not None}
