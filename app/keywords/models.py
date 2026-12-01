"""신규 키워드 연결 후보 (관리자가 확인하기 전까지는 판정에 안 씀)"""
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, JSONType


class KeywordCandidate(Base):
    __tablename__ = "keyword_candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    keyword: Mapped[str] = mapped_column(String(60), index=True)
    judge_day: Mapped[str] = mapped_column(String(10))                 # 판정일 D (자료는 D-1까지)
    suggested_place: Mapped[str | None] = mapped_column(String(60))    # AI 추천 장소 이름 (추적 장소가 아닐 수도 있음)
    suggested_place_id: Mapped[str | None] = mapped_column(String(40))  # 추적 장소면 places.id
    confidence: Mapped[str] = mapped_column(String(4))                 # 높음·보통·낮음
    result: Mapped[dict] = mapped_column(JSONType)                     # miribom_ai.link_keyword 결과 전체 (후보 3곳, 근거)
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending·approved·rejected
    created_by: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_by: Mapped[str | None] = mapped_column(String(40))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    alias_id: Mapped[int | None] = mapped_column(Integer)
