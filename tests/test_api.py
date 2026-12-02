from datetime import date

from app.places.geo import polygon_area_m2


def test_health_and_login(client, city):
    assert client.get("/api/health").json()["db"] == "ok"
    assert client.get("/api/auth/me", headers=city).json()["org_type"] == "city"
    assert client.post("/api/auth/login", json={"username": "busan", "password": "x"}).status_code == 401


def test_dashboard_and_detail(client, city, judged):
    assert judged["meta"]["judge_day"] == "2026-09-20" and judged["meta"]["demo"] is True
    row = next(p for p in judged["places"] if p["id"] == "bukhang")
    for k in ("intent_posts", "intent_ratio", "missing", "response_level", "d1"):
        assert k in row
    d = client.get("/api/admin/places/bukhang", headers=city).json()
    assert d["bottleneck"]["limit_visitors"] == 111111  # 5*600/(0.09*0.3), peak_share 실측
    assert {"intent", "missing", "checklist", "actual_visitors", "trend"} <= set(d)
    assert client.get("/api/admin/dashboard/rising", headers=city).status_code == 200


def test_dashboard_normal_places(client, city, judged):
    """평상 장소는 places에 안 나오고 normal_places에 따로 나옴 (참고 예측 포함)"""
    d = client.get("/api/admin/dashboard", headers=city).json()
    assert all(p["stage"] != "normal" for p in d["places"])
    assert d["normal_places"] and all(p["stage"] == "normal" for p in d["normal_places"])
    assert d["summary"]["normal"] == len(d["normal_places"])
    assert all(p["d1"] and p["d1"]["stage"] == "normal" for p in d["normal_places"])


def test_runs_recorded(client, city, judged):
    runs = client.get("/api/admin/runs", headers=city).json()
    assert runs[0]["status"] == "ok" and runs[0]["trigger"] == "manual" and runs[0]["places"] >= 5


def test_run_with_admin_token(client, judged):
    assert client.post("/api/admin/run", headers={"X-Admin-Token": "nope"}).status_code == 401


def test_polygon_area():
    # 위도 35도에서 가로·세로 약 100m 정사각형 → 약 1만 ㎡
    dlat = 100 / 111_195
    dlon = 100 / (111_195 * 0.8192)
    sq = [[129.0, 35.0], [129.0 + dlon, 35.0], [129.0 + dlon, 35.0 + dlat], [129.0, 35.0 + dlat]]
    assert abs(polygon_area_m2(sq) - 10_000) < 100


def test_bottleneck_and_place_edit(client, city, donggu, judged):
    poly = [[129.1186, 35.1532], [129.1190, 35.1532], [129.1190, 35.1535], [129.1186, 35.1535]]
    res = client.put("/api/admin/places/gwangalli/bottleneck", headers=city,
                     json={"name": "광안리 해변 진입로", "polygon": poly, "peak_share": 0.12, "bottleneck_share": 0.25})
    assert res.status_code == 200, res.text
    b = res.json()["bottleneck"]
    assert 1000 < b["area_m2"] < 1300 and b["limit_visitors"] > 0
    assert client.put("/api/admin/places/gwangalli/bottleneck", headers=donggu,
                      json={"name": "x", "area_m2": 10}).status_code == 403
    assert client.put("/api/admin/places/gwangalli/bottleneck", headers=city, json={"name": "x"}).status_code == 400
    res = client.patch("/api/admin/places/gwangalli", headers=city, json={"base_rest": 45000, "force_watch": True})
    assert res.json()["base_rest"] == 45000 and res.json()["force_watch"] is True
    res = client.post("/api/admin/places", headers=city,
                      json={"id": "songdo", "name": "송도해수욕장", "district": "서구", "keywords": ["송도해수욕장"]})
    assert res.status_code == 201
    assert client.post("/api/admin/places", headers=city,
                       json={"id": "songdo2", "name": "송도해수욕장"}).status_code == 409


def test_alias(client, city):
    res = client.post("/api/admin/aliases", headers=city, json={"alias": "부캉이", "place_id": "bukhang"})
    assert res.status_code == 201
    assert client.post("/api/admin/aliases", headers=city,
                       json={"alias": "부캉이", "place_id": "bukhang"}).status_code == 409
    hits = client.get("/api/places/search", params={"q": "부캉"}).json()
    assert hits[0]["id"] == "bukhang" and hits[0]["matched_alias"] == "부캉이"


def test_response_checklist_police(client, city, donggu, police, judged):
    # 경찰은 요청 받기 전에는 북항을 못 봄
    assert client.get("/api/admin/places/bukhang", headers=police).status_code == 404
    res = client.put("/api/admin/places/bukhang/response", headers=city,
                     json={"judge_day": "2026-09-20", "level": "stage3", "note": "인력 배치",
                           "request_to": ["donggu", "police_dong"]})
    assert res.status_code == 200, res.text
    out = res.json()
    assert {r["org"] for r in out["requests"]} == {"donggu", "police_dong"}
    assert all(r["status"] == "no_contact" for r in out["requests"])
    cl = out["checklist"]
    assert cl["level"] == "stage3" and cl["done"] == 0
    assert client.get("/api/admin/places/bukhang", headers=police).status_code == 200
    res = client.patch(f"/api/admin/checklists/{cl['id']}/items/staff", headers=donggu, json={"done": True})
    item = next(i for i in res.json()["items"] if i["id"] == "staff")
    assert item["done"] and item["by"] == "donggu"
    dash = client.get("/api/admin/dashboard", headers=city).json()
    assert next(p for p in dash["places"] if p["id"] == "bukhang")["response_level"] == "stage3"
    assert client.get("/api/admin/places/bukhang", headers=city).json()["checklist"]["done"] == 1
    assert client.put("/api/admin/places/bukhang/response", headers=city,
                      json={"judge_day": "2026-09-20", "level": "stage2", "request_to": ["busan"]}).status_code == 400


def test_contacts_notifications(client, city):
    assert client.put("/api/admin/contacts/donggu", headers=city,
                      json={"channel": "sms", "to": "010-0000-0000"}).status_code == 200
    assert client.put("/api/admin/contacts/ghost", headers=city,
                      json={"channel": "sms", "to": "010"}).status_code == 404
    ns = client.get("/api/admin/notifications", headers=city).json()
    assert any(n["reason"] == "request" for n in ns)
    assert "[미리봄 3단계] 북항친수공원" in ns[0]["text"]


def test_auto_notify_dedup(client, city, judged):
    from app.core.db import SessionLocal
    from app.judge.models import DailyResult
    from app.response.notify import auto_notify
    with SessionLocal() as s:
        row = s.get(DailyResult, 1)
        # 북항을 3단계로 바꿔 자동 알림을 확인 (가짜 데이터 예측은 1단계)
        payload = dict(row.payload)
        payload["장소"] = [{**p, "단계": "3단계"} if p["장소"] == "북항친수공원" else p for p in payload["장소"]]
        row.payload = payload
        s.commit()
        first = auto_notify(s, row)
        again = auto_notify(s, row)
    assert first >= 1 and again == 0


def test_visitors(client, donggu, city):
    res = client.post("/api/admin/places/bukhang/visitors", headers=donggu,
                      json={"date": "2026-09-19", "visitors": 8800, "source": "동구청 집계"})
    assert res.status_code == 201
    client.post("/api/admin/places/bukhang/visitors", headers=donggu, json={"date": "2026-09-19", "visitors": 9000})
    vs = client.get("/api/admin/places/bukhang/visitors", headers=city).json()
    assert len(vs) == 1 and vs[0]["visitors"] == 9000
    detail = client.get("/api/admin/places/bukhang", headers=city).json()
    assert detail["actual_visitors"][0]["visitors"] == 9000
    assert client.post("/api/admin/places/haeundae/visitors", headers=donggu,
                       json={"date": "2026-09-19", "visitors": 1}).status_code == 404   # 관할 밖
    assert client.post("/api/admin/places/bukhang/visitors", headers=donggu,
                       json={"date": str(date(2099, 1, 1)), "visitors": 1}).status_code == 400


def test_notices_and_sms(client, city):
    res = client.post("/api/admin/notices", headers=city, json={"title": "출입 통제", "body": "…", "place_id": "bukhang"})
    assert res.status_code == 201
    assert client.get("/api/notices").json()[0]["title"] == "출입 통제"
    fc = client.get("/api/places/bukhang/forecast").json()
    assert fc["notices"] and len(fc["days"]) == 3
    sms = client.get("/api/admin/notices/sms-draft", params={"place_id": "bukhang"}, headers=city).json()
    assert sms["text"].startswith("[부산시] 북항친수공원") and len(sms["text"]) <= 90


def test_models_and_classify(client, city, donggu):
    st = client.get("/api/admin/models", headers=city).json()
    assert st["scale"]["ready"] and "intent" in st and "threads" in st
    assert client.get("/api/admin/models", headers=donggu).status_code == 403
    res = client.post("/api/admin/intent/classify", headers=city, json={"texts": ["주말에 부캉이 보러 감"]})
    assert res.status_code in (200, 503)   # 의도 모델 가중치가 없으면 503
    assert client.post("/api/admin/intent/classify", headers=city, json={"texts": ["a"] * 21}).status_code == 400


def test_replay(client, city, donggu):
    assert client.post("/api/admin/replay", headers=donggu, json={"judge_day": "2026-09-20"}).status_code == 403
    res = client.post("/api/admin/replay", headers=city, json={"judge_day": "2026-09-20"})
    assert res.status_code == 200 and res.json()["meta"]["replay"] is True
    assert client.post("/api/admin/replay", headers=city, json={"judge_day": "2099-01-01"}).status_code == 400


def test_citizen_coords_and_nearby(client, judged):
    fc = client.get("/api/places/bukhang/forecast").json()
    assert (fc["place"]["lat"], fc["place"]["lon"]) == (35.1144199, 129.0466221)   # TourAPI 좌표
    # 부산역 근처에서 찾으면 북항이 가장 가깝고, 거리순으로 정렬됨
    hits = client.get("/api/places/search", params={"lat": 35.1152, "lon": 129.0422}).json()
    assert hits[0]["id"] == "bukhang" and hits[0]["distance_m"] < 1000
    ds = [h["distance_m"] for h in hits if h["distance_m"] is not None]
    assert ds == sorted(ds)
    assert client.get("/api/places/search").json()[0]["distance_m"] is None


def test_citizen_timeslots(client, judged):
    res = client.get("/api/places/bukhang/forecast/timeslots")
    assert res.status_code == 200, res.text
    t = res.json()
    assert t["available"] and t["method"]["stations"] == ["중앙", "부산역", "초량"]
    day = t["days"][0]
    assert [x["slot"] for x in day["slots"]] == ["morning", "lunch", "afternoon", "evening"]
    assert day["day_type"] in ("rest", "work")
    assert all(0 < x["share"] < 1 for x in day["slots"])
    # 가장 붐비는 시간대(peak_ratio=1)는 날짜별 혼잡과 같음
    daily = {d["date"]: d["crowd"] for d in client.get("/api/places/bukhang/forecast").json()["days"]}
    rank = {"free": 0, "normal": 1, "busy": 2, "very_busy": 3}
    for d in t["days"]:
        assert max(rank[x["crowd"]] for x in d["slots"]) == rank[daily[d["date"]]]
    assert client.get("/api/places/nope/forecast/timeslots").status_code == 404


def test_citizen_replay_day(client, city):
    # 재현 결과가 없는 날짜는 404 (가짜 값을 만들지 않음)
    assert client.get("/api/places/search", params={"replay_day": "2026-09-19"}).status_code == 404
    assert client.post("/api/admin/replay", headers=city, json={"judge_day": "2026-09-19"}).status_code == 200
    hits = client.get("/api/places/search", params={"replay_day": "2026-09-19"}).json()
    assert hits and hits[0]["tomorrow"]["date"] == "2026-09-20"
    fc = client.get("/api/places/bukhang/forecast", params={"replay_day": "2026-09-19"}).json()
    assert fc["meta"]["replay"] is True and fc["meta"]["judge_day"] == "2026-09-19" and fc["notices"] == []
    ts = client.get("/api/places/bukhang/forecast/timeslots", params={"replay_day": "2026-09-19"}).json()
    assert ts["meta"]["replay"] is True


def test_scenario_not_saved(client, city, donggu):
    from app.core.db import SessionLocal
    from app.judge.models import DailyResult, DailyRun
    with SessionLocal() as s:
        before = (s.query(DailyResult).count(), s.query(DailyRun).count())
    body = {"judge_day": "2026-09-21", "place_id": "bukhang", "multiplier": 2}
    assert client.post("/api/admin/scenario", headers=donggu, json=body).status_code == 403
    res = client.post("/api/admin/scenario", headers=city, json=body)
    assert res.status_code == 200, res.text
    sc = res.json()["meta"]["scenario"]
    assert sc["label"] == "가상 시나리오 · 실제 데이터 아님" and sc["assumption"] and sc["multiplier"] == 2
    assert sc["start"] == "2026-09-18"
    with SessionLocal() as s:   # 실데이터 판정 이력에 안 섞임
        assert (s.query(DailyResult).count(), s.query(DailyRun).count()) == before
    key = sc["key"]
    d = client.get("/api/admin/dashboard", headers=city, params={"scenario": key}).json()
    assert d["meta"]["scenario"]["key"] == key
    detail = client.get("/api/admin/places/bukhang", headers=city, params={"scenario": key}).json()
    assert detail["meta"]["scenario"] and detail["actual_visitors"] == [] and len(detail["trend"]) == 1
    assert client.get("/api/admin/dashboard", headers=donggu, params={"scenario": key}).status_code == 403
    fc = client.get("/api/places/bukhang/forecast", params={"scenario": key}).json()
    assert fc["meta"]["scenario"]["label"] and fc["notices"] == []
    assert client.get("/api/places/search", params={"scenario": key}).status_code == 200
    assert client.get("/api/places/search", params={"scenario": "nope"}).status_code == 404
    # 평소 조회에는 scenario가 None
    assert client.get("/api/places/search").status_code in (200, 404)


def test_login_lockout(client):
    """같은 아이디·IP로 계속 틀리면 429, 맞는 비밀번호도 잠금 동안은 막힘"""
    from app.core.config import settings
    h = {"cf-connecting-ip": "203.0.113.9"}
    for _ in range(settings.login_max_fails):
        assert client.post("/api/auth/login", headers=h, json={"username": "donggu", "password": "x"}).status_code == 401
    assert client.post("/api/auth/login", headers=h, json={"username": "donggu", "password": "pw"}).status_code == 429
    # 다른 IP는 영향 없음
    assert client.post("/api/auth/login", headers={"cf-connecting-ip": "203.0.113.10"},
                       json={"username": "donggu", "password": "pw"}).status_code == 200
    assert client.post("/api/auth/login", json={"username": "nobody", "password": "x"}).status_code == 401


def test_forecast_day_stage_and_labels(client, city, judged):
    d = client.get("/api/admin/places/bukhang", headers=city).json()
    from app.dashboard.views import STAGE_LABEL, day_stage
    assert len(d["forecasts"]) == 3
    for f in d["forecasts"]:   # 앞선 테스트가 단계를 바꿔도 같은 규칙이어야 함
        assert f["stage"] == day_stage(d["stage"], f["density_mid"], f["density_high"])
    row = next(p for p in client.get("/api/admin/dashboard", headers=city).json()["places"] if p["id"] == "bukhang")
    assert row["d1"]["stage"] == d["forecasts"][0]["stage"]
    assert STAGE_LABEL == {"stage3": "3단계 위험 밀집", "stage2": "2단계 혼잡 예상", "stage1": "1단계 관심 급증"}
    assert day_stage("stage1", 5.1, 9) == "stage3" and day_stage("stage1", 2, 5.1) == "stage2"
    assert day_stage("pending", 9, 9) == "pending" and day_stage("normal", 9, 9) == "normal"


def test_response_targets(client, city, donggu, police, judged):
    res = client.get("/api/admin/places/bukhang/response-targets", headers=city)
    assert res.status_code == 200, res.text
    orgs = {t["org"]: t for t in res.json()}
    assert {"donggu", "police_dong"} <= set(orgs) and "busan" not in orgs
    assert orgs["donggu"]["org_type"] == "district" and orgs["donggu"]["name"]
    assert client.get("/api/admin/places/bukhang/response-targets", headers=donggu).status_code == 403


def test_notice_one_and_citizen_meta(client, city, judged):
    n = client.post("/api/admin/notices", headers=city, json={"title": "단건 조회", "body": "본문"}).json()
    assert client.get(f"/api/notices/{n['id']}").json()["title"] == "단건 조회"
    assert client.get("/api/notices/999999").status_code == 404
    m = client.get("/api/meta").json()
    assert m["meta"]["judge_day"] == "2026-09-20" and m["disclaimer"]


def test_twice_daily_schedule():
    """기본 06시·18시 두 번. 별칭은 그 시각 뒤 처음 도는 판정의 판정일부터"""
    from datetime import datetime

    from app.core.config import KST, Settings
    from app.places.router import applies_from
    assert Settings().run_hours == [6, 18]
    assert Settings(daily_extra_hours="").run_hours == [6]
    assert applies_from(datetime(2026, 12, 1, 5, tzinfo=KST)) == "2026-12-01"
    assert applies_from(datetime(2026, 12, 1, 12, tzinfo=KST)) == "2026-12-01"   # 18시 판정에 반영
    assert applies_from(datetime(2026, 12, 1, 19, tzinfo=KST)) == "2026-12-02"


def test_same_day_rerun_uses_latest(client, city, judged):
    """같은 판정일을 두 번 돌려도 화면은 최신 결과 하나, 자동 알림은 다시 안 감"""
    from app.core.db import SessionLocal
    from app.response.models import Notification
    from sqlalchemy import func, select
    with SessionLocal() as s:
        before = s.scalar(select(func.count()).select_from(Notification))
    again = client.post("/api/admin/run", headers=city).json()
    assert again["meta"]["judge_day"] == judged["meta"]["judge_day"]
    runs = client.get("/api/admin/runs", headers=city).json()
    latest = client.get("/api/admin/dashboard", headers=city).json()
    assert latest["meta"]["generated_at"] == again["meta"]["generated_at"]
    assert runs[0]["result_id"] > runs[1]["result_id"]
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(Notification)) == before


def test_alert_criteria_and_guide(client, city, judged):
    c = client.get("/api/admin/alert-criteria", headers=city).json()
    assert c["limit_per_m2"] == 5.0
    assert [(g["number"], g["name"], g["action"]) for g in c["stages"]] == [
        (1, "관심 급증", "지켜보기"), (2, "혼잡 예상", "교통·주차 점검"), (3, "위험 밀집", "안전 인력 배치")]
    assert all(g["items"] for g in c["stages"])
    assert client.get("/api/admin/alert-criteria").status_code == 401
    d = client.get("/api/admin/places/bukhang", headers=city).json()
    assert d["guide"]["stage"] == d["stage"] and d["guide"]["action"]
    for p in client.get("/api/admin/dashboard/rising", headers=city).json()["places"]:
        assert p["action"]


def test_keyword_candidate(client, city, donggu):
    """신규 키워드 → 후보 장소 (demo: 받아 둔 데이터랩 파일, 판정일 전날까지만)"""
    assert client.post("/api/admin/keyword-candidates", headers=donggu, json={"keyword": "부캉이"}).status_code == 403
    res = client.post("/api/admin/keyword-candidates", headers=city, json={"keyword": "부캉이", "judge_day": "2026-09-19"})
    assert res.status_code == 201, res.text
    c = res.json()
    assert c["status"] == "pending" and c["suggested_place"] == "북항친수공원" and c["confidence"] == "높음"
    assert c["data_until"] == "2026-09-18" and c["onset_day"] == "2026-09-18"
    assert c["stage_hint"] == "1단계(관심 급증)"
    # 행사 이름은 장소 검색이 같이 안 뛰어서 '낮음' → 관리자가 직접 고름
    weak = client.post("/api/admin/keyword-candidates", headers=city,
                       json={"keyword": "부산불꽃축제", "judge_day": "2025-11-15"}).json()
    assert weak["confidence"] == "낮음" and weak["suggested_place"] is None and weak["stage_hint"] is None
    assert client.post(f"/api/admin/keyword-candidates/{weak['id']}/approve", headers=city).status_code == 400
    assert client.post(f"/api/admin/keyword-candidates/{weak['id']}/reject", headers=city).json()["status"] == "rejected"
    # 승인 = 별칭 등록 (이미 부캉이 별칭이 있으면 409)
    res = client.post(f"/api/admin/keyword-candidates/{c['id']}/approve", headers=city)
    assert res.status_code in (200, 409), res.text
    if res.status_code == 200:
        assert res.json()["status"] == "approved" and res.json()["alias"]["place_id"] == "bukhang"
    assert len(client.get("/api/admin/keyword-candidates?status=rejected", headers=city).json()) >= 1
    assert client.post("/api/admin/keyword-candidates", headers=city, json={"keyword": "없는키워드xyz"}).status_code == 404
