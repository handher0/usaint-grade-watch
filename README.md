# usaint-grade-watch
<img width="362" height="213" alt="image" src="https://github.com/user-attachments/assets/f0dd0bca-45be-45eb-945f-10efc643a132" />

숭실대학교 유세인트에 성적이 입력되거나 바뀌면 Mac 알림을 띄우는 스크립트입니다.

[rusaint](https://github.com/EATSTEAK/rusaint)를 사용합니다.

## 동작 방식

1. macOS `launchd`가 10분마다 `watch.py check`를 실행합니다.
2. 키체인에 저장된 비밀번호로 로그인해 과목별 성적을 조회합니다.
3. 지난 조회 결과와 비교해 달라진 과목만 알림으로 보여줍니다. (예: `알고리즘: B+ → A0`)

로그인이 3번 연속 실패하면 계정 잠금을 막기 위해 감시를 멈춥니다.

## 설치

macOS, Python 3.12, [uv](https://docs.astral.sh/uv/)가 필요합니다.

```bash
git clone https://github.com/handher0/usaint-grade-watch.git
cd usaint-grade-watch
uv venv venv --python 3.12
uv pip install --python venv/bin/python -r requirements.txt
venv/bin/python watch.py setup
```

`setup`에서 학번과 비밀번호를 입력하면 로그인을 확인한 뒤 감시를 시작합니다.
설치 후 폴더를 옮겼다면 `setup`을 다시 실행하세요.

## 설정

`watch.py` 위쪽의 값을 바꾼 뒤 `setup`을 다시 실행합니다.

| 값 | 뜻 |
|---|---|
| `YEAR`, `TERM` | 감시할 학기 (`ONE`, `SUMMER`, `TWO`, `WINTER`) |
| `END` | 이 날짜가 지나면 조회하지 않음 |
| `INTERVAL` | 확인 간격(초) |

학부(학사과정) 성적만 조회합니다.

## 중지

```bash
venv/bin/python watch.py stop
```

자동 실행, 저장된 비밀번호, 성적 기록을 삭제합니다.

## 개인정보

- 비밀번호는 macOS 키체인에만 저장됩니다.
- 학번과 성적은 `state.json`에 저장되며 `.gitignore`로 제외되어 있습니다.
- Mac이 꺼져 있거나 잠자기 상태이면 확인하지 못합니다.
