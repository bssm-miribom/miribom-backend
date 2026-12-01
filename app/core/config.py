"""환경변수 설정. 값은 루트 .env에서 읽음 (docker-compose가 넣어줌)"""
import logging
import secrets
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


DEV_JWT_SECRET = "dev-only-change-me"
DEV_SEED_PASSWORD = "miribom1234"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://miribom:miribom@db:5432/miribom"
    redis_url: str = "redis://redis:6379/0"
    cors_origins: str = "http://localhost:8081,http://localhost:19006"

    # 판정 예약 (한국시간). daily_hour(첫 판정, 지연 표시 기준) + daily_extra_hours(추가 판정, 쉼표로 여러 개, 비우면 하루 1번)
    scheduler_enabled: bool = True
    daily_hour: int = 6
    daily_minute: int = 0
    daily_extra_hours: str = "18"
    # true면 네이버 키·학습 모델 없이 가짜 데이터로 판정 (개발용)
    miribom_demo: bool = True

    # miribom-ai 레포 위치 (모델·자료). 서버는 MIRIBOM_HOME(작업 폴더)에 places.csv를 새로 쓰고 models/data는 여기로 연결함
    miribom_ai_dir: str = "/opt/miribom-ai"
    miribom_home: str = "/srv/runtime"

    # 로그인 토큰
    # 로그인 실패 제한: 같은 아이디·IP로 login_max_fails번 틀리면 login_lock_minutes분 막음
    login_max_fails: int = 10
    login_lock_minutes: int = 10
    jwt_secret: str = DEV_JWT_SECRET
    jwt_hours: int = 12
    # 시연용 계정 비밀번호 (처음 실행 때 계정 생성)
    seed_password: str = DEV_SEED_PASSWORD

    # 경보 알림: dry_run(기록만, 기본) | send(실제 발송, 발송 수단 붙인 뒤)
    notify_mode: str = "dry_run"
    # 06시 판정 전에 어제 Threads 글을 모아 가볼래 글 수를 셈 (THREADS_ACCESS_TOKEN·의도 모델 필요)
    intent_collect: bool = False
    threads_access_token: str = ""
    # 의도 분류 시연 API 한 번에 받는 문장 수
    intent_max_texts: int = 20

    # 수동 실행 API를 로그인 없이 부를 때 쓰는 토큰 (비우면 꺼짐)
    admin_token: str = ""

    # Threads 앱 ID·시크릿 (로그인, 연결 해제·삭제 콜백 서명 확인). 대시보드의 Threads 앱 ID를 씀 (페이스북 앱 ID와 다름)
    threads_app_id: str = ""
    threads_app_secret: str = ""
    public_base_url: str = "http://localhost:8000"

    @property
    def run_hours(self) -> list[int]:
        """판정이 도는 시(0~23) 목록. 예: [6, 18]"""
        extra = {int(h) for h in self.daily_extra_hours.split(",") if h.strip()}
        return sorted({self.daily_hour} | extra)

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()

_log = logging.getLogger("miribom.config")
if not settings.miribom_demo and settings.jwt_secret == DEV_JWT_SECRET:
    # 코드에 공개된 기본 키로는 누구나 부산시 계정 토큰을 만들 수 있음 → 운영에서는 임시 키로 바꿈 (재시작하면 다시 로그인)
    settings.jwt_secret = secrets.token_urlsafe(32)
    _log.warning("JWT_SECRET이 기본값이라 임시 키를 만들어 씀. .env에 JWT_SECRET을 넣을 것")
if not settings.miribom_demo and settings.seed_password == DEV_SEED_PASSWORD:
    _log.warning("SEED_PASSWORD가 기본값임. 공개 서버라면 .env에서 바꾸고 계정 비밀번호도 바꿀 것")

KST = ZoneInfo("Asia/Seoul")
