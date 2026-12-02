"""경보 기준·단계별 대책 (A-03·A-04 화면 안내용)

- 이름·대책 문구는 제출한 포스터와 같게 맞춤 (1단계 관심 급증·지켜보기 / 2단계 혼잡 예상·교통·주차 점검 / 3단계 위험 밀집·안전 인력 배치)
- 판정 기준 문구는 miribom_ai.alert.judge(2·3단계)·surge.detect(1단계) 규칙을 그대로 옮긴 것. 규칙이 바뀌면 같이 고칠 것
- 세부 대책은 대응 점검표 기본 항목(app.response.notify.CHECKLIST)을 그대로 씀
"""
LIMIT = 5.0   # 1㎡당 5명 (views.LIMIT, miribom_ai.alert.judge.LIMIT와 같음)

RULE = "가장 좁은 길목(병목 구간)에 1㎡당 5명 이상 몰리면 위험으로 봄"
DENSITY = "밀집도 = 하루 예상 방문객 × 가장 붐비는 1시간 비중 × 병목 통과 비율 ÷ 병목 면적"

GUIDE = {
    "stage1": {"number": 1, "name": "관심 급증", "action": "지켜보기",
               "criterion": "검색량이 지난 1년 상위 1%를 2일 연속 넘거나 1년 최댓값을 넘음. 예상 밀집도는 1㎡당 5명 아래"},
    "stage2": {"number": 2, "name": "혼잡 예상", "action": "교통·주차 점검",
               "criterion": "1~3일 뒤 예측 범위 상단(또는 검색이 는 만큼 방문도 는다고 본 최악 경우) 병목 밀집도가 1㎡당 5명 넘음"},
    "stage3": {"number": 3, "name": "위험 밀집", "action": "안전 인력 배치",
               "criterion": "1~3일 뒤 예측 중앙값 병목 밀집도가 1㎡당 5명 넘음"},
    "pending": {"number": None, "name": "판정 보류", "action": "병목 구간 정보 입력",
                "criterion": "병목 면적·피크 비중·통과 비율 중 빠진 값이 있어 밀집도를 계산하지 못함 (위험 없음이 아님)"},
    "failed": {"number": None, "name": "수집 실패", "action": "자료 수집 상태 확인",
               "criterion": "검색량·예측 자료를 받지 못해 판정하지 못함"},
    "normal": {"number": None, "name": "평상", "action": "평소대로 운영",
               "criterion": "검색 급증 없음"},
}


def items_of(stage: str) -> list[str]:
    from app.response.notify import CHECKLIST   # notify가 views를 불러서 여기서 늦게 불러옴
    return [label for _, label in CHECKLIST.get(stage, [])]


def guide_of(stage: str) -> dict:
    """한 단계의 이름·대책·기준·세부 대책"""
    return {"stage": stage, **GUIDE.get(stage, GUIDE["failed"]), "items": items_of(stage)}


def criteria() -> dict:
    """경보 기준 전체 (관리자 화면 안내 카드용)"""
    return {"limit_per_m2": LIMIT, "rule": RULE, "density": DENSITY,
            "stages": [guide_of(s) for s in ("stage1", "stage2", "stage3")],
            "other": [guide_of(s) for s in ("pending", "failed")]}
