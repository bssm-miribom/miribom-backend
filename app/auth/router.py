from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.service import DUMMY_HASH, account_out, check_password, current_account, make_token
from app.auth.models import Account
from app.core import cache
from app.core.config import settings
from app.core.db import get_session

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str
    password: str


def _client_ip(req: Request) -> str:
    # Cloudflare 터널 뒤라 실제 접속 IP는 CF-Connecting-IP에 있음
    return req.headers.get("cf-connecting-ip") or (req.client.host if req.client else "-")


@router.post("/login")
def login(body: LoginIn, req: Request, s: Session = Depends(get_session)):
    key = f"miribom:login-fail:{body.username}:{_client_ip(req)}"
    fails = int(cache.r.get(key) or 0)
    if fails >= settings.login_max_fails:
        raise HTTPException(429, f"로그인 실패가 많아 {settings.login_lock_minutes}분 동안 막음")
    acc = s.scalars(select(Account).where(Account.username == body.username)).first()
    # 없는 아이디도 같은 시간이 걸리게 비교함 (아이디 존재 여부 추측 방지)
    ok = check_password(body.password, acc.password_hash if acc else DUMMY_HASH) and acc is not None
    if not ok:
        cache.r.incr(key)
        cache.r.expire(key, settings.login_lock_minutes * 60)
        raise HTTPException(401, "아이디 또는 비밀번호가 맞지 않음")
    cache.r.delete(key)
    return {"access_token": make_token(acc), "token_type": "bearer", "account": account_out(acc)}


@router.get("/me")
def me(acc: Account = Depends(current_account)):
    return account_out(acc)
