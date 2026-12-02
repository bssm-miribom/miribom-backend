"""신규 키워드 → 장소 연결 (부캉이처럼 장소 이름이 없는 새 단어)

흐름: 관리자가 키워드 입력(또는 이후 기사 수집으로 자동 후보) → AI가 후보 장소·신뢰도·근거 계산 →
      관리자가 승인하면 그 시각부터 별칭으로 등록(A-06과 같음), 거절하면 기록만 남김. 자동 확정 없음
"""
import logging
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import Account
from app.auth.service import city_account
from app.core.config import KST, settings
from app.core.db import get_session
from app.keywords.models import KeywordCandidate
from app.places.models import Alias, Place
from app.places.router import _alias_out, _name_taken

log = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["신규 키워드"])


def _out(c: KeywordCandidate) -> dict:
    r = c.result or {}
    return {"id": c.id, "keyword": c.keyword, "judge_day": c.judge_day, "status": c.status,
            "suggested_place": c.suggested_place, "suggested_place_id": c.suggested_place_id,
            "confidence": c.confidence, "reason": r.get("근거"), "onset_day": r.get("뜬 날"),
            "data_until": r.get("자료 기준일"), "source": r.get("자료 출처"),
            "stage_hint": r.get("경보"),
            "candidates": [{"place": x["장소"], "search_ratio": x["검색 배수"], "prev_day_ratio": x.get("전날 배수"),
                            "corr": x.get("상관")} for x in r.get("후보", [])],
            "created_by": c.created_by, "created_at": c.created_at.isoformat() if c.created_at else None,
            "decided_by": c.decided_by, "decided_at": c.decided_at.isoformat() if c.decided_at else None,
            "alias_id": c.alias_id}


class CheckIn(BaseModel):
    keyword: str = Field(min_length=2, max_length=60)
    judge_day: date | None = None     # 비우면 오늘. 과거 날짜를 주면 그 전날까지 자료만 씀 (재현)


@router.post("/keyword-candidates", status_code=201)
async def check(body: CheckIn, acc: Account = Depends(city_account), s: Session = Depends(get_session)):
    """키워드 → 후보 장소 3곳 + 신뢰도(높음·보통·낮음) + 근거. 결과는 '확인 대기'로 저장"""
    import miribom_ai
    kw = body.keyword.strip()
    # 비교 후보 = DB 추적 장소(기본 검색어만, 별칭 제외) + miribom-ai link_pool (live.check 안에서 합침)
    places = [{"place": p.name, "keywords": [k for k in (p.keywords or "").split("|") if k]} for p in s.scalars(select(Place))]
    try:
        r = await run_in_threadpool(miribom_ai.link_keyword, kw, body.judge_day, settings.miribom_demo, places)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except Exception:
        log.exception("키워드 연결 실패")
        raise HTTPException(502, "검색 지수를 받지 못함. 서버 기록을 볼 것")
    place = s.scalars(select(Place).where(Place.name == r["추천"])).first() if r["추천"] else None
    c = KeywordCandidate(keyword=kw, judge_day=r["판정일"], suggested_place=r["추천"],
                         suggested_place_id=place.id if place else None, confidence=r["신뢰도"],
                         result=r, created_by=acc.username)
    s.add(c)
    s.commit()
    s.refresh(c)
    return _out(c)


@router.get("/keyword-candidates")
def list_candidates(status: str | None = None, acc: Account = Depends(city_account),
                    s: Session = Depends(get_session)):
    q = select(KeywordCandidate).order_by(KeywordCandidate.created_at.desc(), KeywordCandidate.id.desc())
    if status:
        q = q.where(KeywordCandidate.status == status)
    return [_out(c) for c in s.scalars(q)]


class ApproveIn(BaseModel):
    place_id: str | None = None       # 비우면 AI 추천 장소. 관리자가 다른 장소를 고를 수 있음


def _pending(s: Session, cid: int) -> KeywordCandidate:
    c = s.get(KeywordCandidate, cid)
    if not c:
        raise HTTPException(404, "없는 후보")
    if c.status != "pending":
        raise HTTPException(409, "이미 처리한 후보")
    return c


@router.post("/keyword-candidates/{cid}/approve")
def approve(cid: int, body: ApproveIn | None = None, acc: Account = Depends(city_account),
            s: Session = Depends(get_session)):
    """승인 = 별칭 등록. 등록 시각부터 판정에 반영 (과거 재현에는 안 섞임)"""
    c = _pending(s, cid)
    pid = (body.place_id if body else None) or c.suggested_place_id
    if not pid:
        raise HTTPException(400, "연결할 장소를 골라야 함 (추천 장소가 없거나 추적 장소가 아님)")
    if not s.get(Place, pid):
        raise HTTPException(404, "없는 장소")
    if _name_taken(s, c.keyword):
        raise HTTPException(409, "이미 등록된 별칭")
    a = Alias(alias=c.keyword, place_id=pid, created_by=acc.username)
    s.add(a)
    s.flush()
    c.status, c.decided_by, c.decided_at, c.alias_id = "approved", acc.username, datetime.now(KST), a.id
    s.commit()
    s.refresh(a)
    return {**_out(c), "alias": _alias_out(a)}


@router.post("/keyword-candidates/{cid}/reject")
def reject(cid: int, acc: Account = Depends(city_account), s: Session = Depends(get_session)):
    c = _pending(s, cid)
    c.status, c.decided_by, c.decided_at = "rejected", acc.username, datetime.now(KST)
    s.commit()
    return _out(c)
