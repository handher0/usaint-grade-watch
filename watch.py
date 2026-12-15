"""유세인트 성적 입력 감시.
  watch.py setup   로그인 정보 저장 + 테스트 + 10분 간격 감시 시작
  watch.py check   1회 확인 (launchd가 실행)
  watch.py stop    감시 중지 + 저장된 로그인 정보 삭제
"""
import asyncio, datetime as dt, json, os, plistlib, subprocess, sys, urllib.request
from pathlib import Path

YEAR, TERM = 2026, "TWO"            # 감시할 학기: ONE / SUMMER / TWO / WINTER
END = dt.date(2027, 1, 31)          # 이 날짜 이후에는 조회하지 않음
INTERVAL = 600
MAX_LOGIN_FAILS = 3                 # 계정 잠금 방지: 연속 실패 시 일시중지
MAX_QUERY_FAILS = 6

DIR = Path(__file__).resolve().parent
STATE = DIR / "state.json"
LABEL = "com.usaint.grades"
PLIST = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
DOMAIN = f"gui/{os.getuid()}"


class LoginError(Exception):
    pass


def log(msg):
    print(f"{dt.datetime.now():%F %T} {msg}", flush=True)


def notify(title, body):
    script = ('on run argv\n display notification (item 2 of argv) '
              'with title (item 1 of argv) sound name "Glass"\nend run')
    subprocess.run(["osascript", "-e", script, title, body], check=False)


def load():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(state):
    tmp = STATE.with_suffix(".tmp")
    tmp.touch(mode=0o600)
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    tmp.replace(STATE)


def password(user):
    r = subprocess.run(["security", "find-generic-password", "-s", LABEL, "-a", user, "-w"],
                       capture_output=True, text=True)
    if r.returncode:
        raise LoginError("키체인에서 비밀번호를 읽지 못함")
    return r.stdout.rstrip("\n")


def grade_of(c):
    """입력된 성적 문자열, 아직이면 빈 문자열."""
    rank = c.rank.strip()
    if "미입력" in rank:             # 유세인트는 빈칸 대신 "성적 미입력"을 보냄
        return ""
    if rank:
        return rank
    if c.score.is_PASS():
        return "P"
    if c.score.is_FAILED():
        return "F"
    if c.score.is_SCORE():
        return f"{c.score[0]}점"
    return ""


async def fetch(user):
    import rusaint as r
    pw = password(user)
    try:
        session = await r.USaintSessionBuilder().with_password(user, pw)
    except Exception as e:
        raise LoginError(str(e)) from e
    app = await r.CourseGradesApplicationBuilder().build(session)
    rows = await app.classes(r.CourseType.BACHELOR, YEAR, r.SemesterType[TERM], False)
    return {c.code: {"name": c.class_name, "grade": grade_of(c)} for c in rows}


def changes(old, new):
    out = []
    for code, c in new.items():
        before = old.get(code, {}).get("grade", "")
        if c["grade"] and c["grade"] != before:
            out.append(f"{c['name']}: {before + ' → ' if before else ''}{c['grade']}")
    return out


def online():
    try:
        urllib.request.urlopen("https://smartid.ssu.ac.kr/", timeout=15).close()
        return True
    except Exception as e:
        log(f"연결 안 됨: {e}")
        return False


def check():
    st = load()
    if not st.get("user") or st.get("paused") or dt.date.today() > END:
        return
    if not online():
        return
    try:
        new = asyncio.run(asyncio.wait_for(fetch(st["user"]), 120))
    except LoginError as e:
        st["login_fails"] = st.get("login_fails", 0) + 1
        log(f"로그인 실패 {st['login_fails']}회: {e}")
        if st["login_fails"] >= MAX_LOGIN_FAILS:
            st["paused"] = True
            notify("유세인트 감시 중지됨", "로그인이 계속 실패합니다. setup을 다시 실행하세요.")
        save(st)
        return
    except Exception as e:
        st["login_fails"] = 0
        st["query_fails"] = st.get("query_fails", 0) + 1
        log(f"조회 실패 {st['query_fails']}회: {type(e).__name__}: {e}")
        if st["query_fails"] == MAX_QUERY_FAILS:
            notify("유세인트 성적 조회 실패", "조회가 계속 실패합니다. watch.log를 확인하세요.")
        save(st)
        return
    diff = changes(st.get("courses", {}), new)
    # 일시적으로 빠진 과목이 다시 나타날 때 중복 알림이 가지 않도록 병합
    st["courses"] = {**st.get("courses", {}), **new}
    st["login_fails"] = st["query_fails"] = 0
    save(st)
    log(f"확인 완료: {sum(bool(c['grade']) for c in new.values())}/{len(new)} 과목 입력됨")
    for line in diff:
        notify("유세인트 성적 입력", line)


def unload():
    subprocess.run(["launchctl", "bootout", f"{DOMAIN}/{LABEL}"], capture_output=True)


def forget(user):
    subprocess.run(["security", "delete-generic-password", "-s", LABEL, "-a", user],
                   capture_output=True)


def setup():
    if not online():
        sys.exit("유세인트 로그인 서버에 연결할 수 없습니다.")
    user = input("학번: ").strip()
    if not user:
        sys.exit("학번이 비어 있습니다.")
    print("유세인트 비밀번호를 두 번 입력하세요 (화면에 표시되지 않음).")
    # -w를 마지막에 두면 security가 직접 입력받아 비밀번호가 프로세스 인자에 남지 않음
    subprocess.run(["security", "add-generic-password", "-U", "-s", LABEL, "-a", user, "-w"],
                   check=True)
    print("로그인 확인 중...")
    courses = {}
    try:
        courses = asyncio.run(asyncio.wait_for(fetch(user), 120))
    except LoginError as e:
        forget(user)
        sys.exit(f"로그인 실패, 저장한 비밀번호를 삭제했습니다: {e}")
    except Exception as e:
        print(f"성적 조회를 끝내지 못했습니다: {type(e).__name__}: {e}")
        print("감시는 시작합니다. 아직 학기 성적이 열리지 않은 경우일 수 있습니다.")
    save({"user": user, "courses": courses})
    for c in courses.values():
        print(f"  {c['name']}: {c['grade'] or '미입력'}")
    PLIST.write_bytes(plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": [str(DIR / "venv/bin/python"), str(DIR / "watch.py"), "check"],
        "StartInterval": INTERVAL,
        "StandardOutPath": str(DIR / "watch.log"),
        "StandardErrorPath": str(DIR / "watch.log"),
    }))
    unload()
    subprocess.run(["launchctl", "bootstrap", DOMAIN, str(PLIST)], check=True)
    notify("유세인트 감시 시작", "이 알림이 보이면 정상입니다.")
    print("감시를 시작했습니다. 방금 테스트 알림이 떴는지 확인하세요.")


def stop():
    unload()
    PLIST.unlink(missing_ok=True)
    if user := load().get("user"):
        forget(user)
    STATE.unlink(missing_ok=True)
    print("감시를 중지하고 로그인 정보를 삭제했습니다.")


if __name__ == "__main__":
    cmd = {"setup": setup, "check": check, "stop": stop}.get(sys.argv[1] if len(sys.argv) > 1 else "")
    cmd() if cmd else sys.exit(__doc__)
