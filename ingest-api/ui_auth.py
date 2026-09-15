"""Session-based login for human browser users of the web UI.

This is a separate, parallel auth system from the `x-api-key`/`AuthContext`
machinery in `main.py`: a single shared password gates a signed browser
session cookie, with no notion of sites, keys, or per-key permissions.
"""

import hmac
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

router = APIRouter(prefix="/ui", tags=["ui-auth"])


class LoginRequest(BaseModel):
    password: str


def _password_matches(candidate: str) -> bool:
    expected = os.environ["UI_PASSWORD"]
    return hmac.compare_digest(candidate.encode(), expected.encode())


@router.post("/login")
def login(body: LoginRequest, request: Request):
    if not _password_matches(body.password):
        raise HTTPException(status_code=401, detail="incorrect password")
    request.session["authenticated"] = True
    return {"status": "ok"}


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return {"status": "ok"}


def require_ui_session(request: Request) -> None:
    if request.session.get("authenticated") is not True:
        raise HTTPException(status_code=401, detail="not logged in")


@router.get("/session")
def session_status(_: None = Depends(require_ui_session)):
    return {"authenticated": True}
