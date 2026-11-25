"""Sign-in endpoints for the viewer gate (api/auth.py)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import auth

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Login(BaseModel):
    password: str = Field(..., max_length=200)


def _secure(request: Request) -> bool:
    # behind Render (or any proxy) the browser talks HTTPS even though the app sees HTTP
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"


@router.get("/status")
def status(request: Request) -> dict:
    return {"required": auth.required(), "signed_in": auth.valid(request.cookies.get(auth.COOKIE)) or not auth.required()}


@router.post("/login")
def login(body: Login, request: Request, response: Response) -> dict:
    if not auth.required():
        return {"signed_in": True}
    # behind one proxy (Render) the last X-Forwarded-For entry is the address the proxy saw; earlier entries can be forged
    address = request.headers.get("x-forwarded-for", "").split(",")[-1].strip() or (request.client.host if request.client else "?")
    if auth.blocked(address):
        raise HTTPException(status_code=429, detail="Too many wrong passwords. Wait 15 minutes and try again.")
    if not auth.check_password(body.password, address):
        raise HTTPException(status_code=401, detail="That password is not right.")
    # a browser-session cookie (gone when the browser closes), as Streamlit asked once per browser session
    response.set_cookie(auth.COOKIE, auth.make_token(), httponly=True, samesite="strict", secure=_secure(request), path="/")
    return {"signed_in": True}


@router.post("/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(auth.COOKIE, path="/")
    return {"signed_in": False}
