# 에이전트 지침

Claude Code, Codex, Antigravity(agy) 공통 지침입니다.

## 프로젝트
- 소개: 영상 파일에서 한국어 자막을 만드는 Python CLI 모음 (한국영화 `make_subtitle.py`, 외국영화 `make_foreign_subtitle.py`, 구형 Intel MacBook Linux `make_subtitle_linux.py`). 사용법은 `README.md`, `README_LINUX.md`.
- 자체 검증 명령 (빌드 없음, 모델과 인터넷 불필요): `for t in test_*.py; do python3 "$t" || exit 1; done`
- 공통 요소: 엔진, 훅, 모델 표, 번역 대상 판정은 `my_vp`, `my_splayer`와 맞춘다. 원본과 고치는 순서는 `COMMON.md`. `.githooks/`, 모델 표(`MODEL_SHA256`), `needs_translation()`을 고쳤으면 `python3 check_common.py`로 확인한다.
- 버전: 관리하지 않는다. 스킬의 버전 단계는 생략한다.

## 소통
- 한국어 존댓말로 답한다.
- 사용자 결정이 필요하면 선택지 2~3개와 추천안(이유 포함)을 주고 **한 번에 하나씩** 묻는다.

## 개발 워크플로
기능마다 영문 대문자 3자 ID(예: `ABC`)를 붙이고 (아이디어 ->) 계획 -> 구현 -> 교차리뷰 -> 병합 순으로 진행한다. 아이디어 단계는 생각이 막연할 때만 쓰는 선택 단계이고, 루트의 main에서 한다. 계획부터 병합 전까지의 작업은 모두 그 계획의 워크트리에서 한다 (아래 "워크트리").

| 단계 | 스킬 | 산출물 |
| :--- | :--- | :--- |
| 아이디어 (선택) | `m_idea <생각 또는 파일>` | main에 커밋된 `idea/<ID>_idea_<에이전트>-<모델>.md`, `plan/README.md`(인덱스) |
| 계획 | `m_plan [--review <claude\|codex\|agy> [모델]] <요청 내용, 파일 또는 아이디어 ID>` (`--review`는 확정한 계획을 교차리뷰) | `plan/<ID>_plan_<에이전트>-<모델>.md`, `plan/README.md`(인덱스) |
| 구현 | `m_impl <ID> [--goal] [--with <에이전트>[,...]] [--review <claude\|codex\|agy> [모델]]` (단계로 나눈 계획이면 한 단계씩, `--goal`은 끝까지, `--with`는 떼어 둔 일감을 외부 에이전트에) | 코드, `impl/<ID>_impl_<에이전트>-<모델>.md` |
| 교차리뷰/개선 | `m_review <ID>[-S<번호>] <claude\|codex\|agy> [모델]` (구현 전이면 계획을 리뷰) | `review/<ID>_review_[S<번호>_]<에이전트>-<모델>.md`(리뷰어, 계획 리뷰는 `S<번호>` 대신 `P`), `review/<ID>_refine_<에이전트>-<모델>.md` |
| 병합/정리 | `m_merge <ID>` | main의 squash 커밋 하나, 워크트리와 브랜치 삭제 |

- 호출: Claude Code/agy는 `/m_plan`, Codex는 `$m_plan` (다른 스킬도 같음). 다음 명령을 안내할 때도 지금 에이전트의 방식으로 쓴다.
- `m_*` 스킬은 이 저장소에 없다. https://github.com/saibi/my_skills 를 `~/.agents/skills`에 설치해서 쓴다 (빌드에는 필요 없음). 스킬은 그 원본을 고쳐 그 저장소에 커밋하고, 이 프로젝트에만 해당하는 내용은 이 파일에 쓴다.
- 아이디어와 병합된 계획의 상태는 main의 `plan/README.md`에서, 병합 전인 계획은 `git worktree list`에서 확인한다.

### 워크트리
계획마다 브랜치 `<ID>`와 워크트리 `.worktree/<ID>`(git 제외)를 하나씩 쓴다. 루트 디렉토리는 main을 체크아웃한 채로 두어 다른 작업에 쓴다. 스킬은 어느 세션, 어느 에이전트에서 실행하든 먼저 아래 방법으로 워크트리를 찾는다.
```
ROOT=$(git worktree list --porcelain | sed -n '1s/^worktree //p')   # 워크트리 안에서 실행해도 루트가 나온다
WT="$ROOT/.worktree/<ID>"
```

| 상태 (위에서부터 확인) | 처리 |
| :--- | :--- |
| `$WT` 폴더가 있음 | 그대로 쓴다 |
| 브랜치 `<ID>`만 있음 (`git branch --list <ID>`) | `git worktree prune && git worktree add "$WT" <ID>` |
| 브랜치도 없고 main에 `plan/<ID>_plan_*.md`가 있음 (병합된 계획의 재작업/재리뷰) | `git worktree add -b <ID> "$WT" main` |
| 아무것도 없음 | `m_plan`을 먼저 하라고 안내하고 멈춘다 |

- 찾거나 만든 뒤 아래가 성공하는지 확인한다. 실패하면 (다른 브랜치로 바뀌었거나, git 연결이 끊겨 명령이 루트의 main에서 실행되는 폴더) 아무것도 고치지 말고 상황을 알린다.
  ```
  [ "$(git -C "$WT" rev-parse --show-toplevel)" = "$WT" ] && [ "$(git -C "$WT" branch --show-current)" = "<ID>" ]
  ```
- 찾은 뒤에는 모든 명령을 `$WT`에서 실행하고, 파일도 `$WT` 아래의 것만 읽고 고친다 (루트의 같은 이름 파일과 혼동하지 않는다). `m_impl`이 일감용으로 만드는 `.worktree/<ID>-J<번호>`만 예외다. 셸 변수와 현재 디렉토리는 명령 호출 사이에 유지되지 않을 수 있으니 필요하면 다시 정한다.
- 이 프로젝트에서 워크트리로 복사할 개인 파일은 없다. 모델과 번역 캐시는 `~/.cache`를 함께 쓴다. 루트의 `tools/`(Linux 빌드)는 워크트리에 없으므로, Linux에서 실제로 실행해 볼 때만 필요하면 `$WT`에서 `setup_linux.sh`를 실행한다.
- `setup.sh install`과 `install_quick_action.py`는 실행한 폴더의 경로를 Finder 빠른 동작에 기록하므로 **루트에서만** 실행한다 (워크트리는 병합 뒤 지워진다).
- 계획 ID가 없는 작은 수정은 지금처럼 루트의 main에서 바로 한다.

### 문서 작성자 표기
- 파일명의 `<에이전트>-<모델>`은 그 문서를 처음 만든 에이전트다. 에이전트는 `claude` / `codex` / `agy`, 모델은 모델 ID를 그대로 쓴다. 모델 ID가 에이전트 이름으로 시작하면 한 번만 쓴다.
  - 예: `claude-opus-5-5` (claude + claude-opus-5-5), `codex-gpt-6.1-sol`, `agy-gemini-3.8-flash-high`, `agy-claude-opus-5-5`
  - 자기 모델 ID를 모르면 설정에서 확인한다: codex `~/.codex/config.toml`의 `model`, agy `~/.gemini/settings.json`의 `model`(표시 이름이면 `agy models`의 ID로 바꿈).
- ID로 문서를 찾을 때는 `plan/<ID>_plan_*.md`처럼 패턴으로 찾는다. 파일명은 바꾸지 않는다.
- 파일명과 **다른** 에이전트/모델이 문서를 수정하면, 제목 바로 아래 `변경 기록`에 한 줄을 추가한다 (없으면 만든다).
  ```markdown
  > **변경 기록**
  > - 2026-10-25 codex-gpt-6.1-sol: 결정 ABC-Q6 추가
  ```

## 문자 규칙
문서, 코드, 커밋 메시지에서 기호는 ASCII만 쓴다. 터미널 환경과 폰트에 따라 유니코드 기호가 깨져 보이기 때문이다.
- 한글 본문과 인용하는 데이터(파일명, 외부 텍스트, 테스트 입력)의 비ASCII 문자는 허용한다.
- 대체 표기:

  | 쓰지 않음 | 대신 |
  | :--- | :--- |
  | 이모지, 체크 표시(U+2705 등) | `[확정]` `[결정 대기]` `[기각]` `[실패]` |
  | 화살표(U+2192 등) | `->` |
  | em/en 대시(U+2014, U+2013) | `-` |
  | 가운뎃점(U+00B7) | `/` 또는 `,` |
  | 말줄임표(U+2026) | `...` |
  | 둥근 따옴표(U+201C/U+201D 등) | `"` `'` |
  | 박스 그리기 문자(U+2500 등) | `+` `-` `\|` |
- 이 규칙을 정하기 전에 쓴 문서와 코드에는 유니코드 기호가 남아 있다. 일부러 찾아 고치지 않고, 새로 쓰거나 고치는 줄에만 적용한다.
- 커밋 전 검사 (main에서 갈라진 뒤 바뀐 줄과 새 파일만 본다. 출력이 없어야 한다. 위 데이터 예외는 직접 판단):
  ```
  git diff "$(git merge-base main HEAD)" | perl -CSD -ne 'print if /^\+.*[\x{00B7}\x{2000}-\x{2BFF}\x{FE0F}\x{1F000}-\x{1FFFF}]/'
  git ls-files -o --exclude-standard -z | xargs -0 perl -CSD -ne 'print "$ARGV: $_" if /[\x{00B7}\x{2000}-\x{2BFF}\x{FE0F}\x{1F000}-\x{1FFFF}]/'
  ```

## 코드 원칙
- Python 표준 라이브러리만 사용한다. 기존 코드(`make_subtitle.py` 등)의 함수를 먼저 재사용한다.
- 동작을 바꾸면 `test_*.py`의 assert 기반 자체 검증을 함께 남긴다.
- 다운로드한 파일, 파일명, 외부 텍스트는 신뢰하지 않는다.

## 비밀 정보 검사 훅 (public 저장소)
- clone한 뒤 한 번 실행한다: `git config core.hooksPath .githooks`. 커밋 전에 `git config core.hooksPath`가 `.githooks`인지 확인한다.
- 커밋 작성자 이메일은 GitHub noreply 주소를 쓴다. 이 설정도 clone에 따라오지 않으므로 PC마다 `git config user.email`을 확인한다.
- 훅이 차단하면 `--no-verify`나 패턴 수정으로 우회하지 말고 사용자에게 알린다.
- 이미 커밋했거나 push했으면 바로 사용자에게 알린다. push한 키는 지워도 노출된 것이므로 폐기하고 새로 발급해야 한다.
- 훅의 원본은 `my_vp`다. 여기서 고치지 않고 `COMMON.md`의 순서를 따른다. 복사한 뒤 `sh .githooks/test.sh`를 돌린다.

## 커밋
- 토큰, API 키, 비밀번호, 개인키, 인증서를 코드, 문서, 테스트, 커밋 메시지에 넣지 않는다.
- 사용자가 요청하거나 스킬 절차에 커밋 단계가 있을 때만 커밋한다.
- 커밋 메시지 맨 마지막 줄에 `By <에이전트이름>-<모델이름 버전> (<effort level>)`을 넣는다.
  - 예: `By Claude Code-Claude Opus 5.5 (Medium)`, `By Codex-GPT 6.1 Sol (Medium)`
