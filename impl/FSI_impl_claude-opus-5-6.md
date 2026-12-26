# [FSI] 구현 노트

- 계획: plan/FSI_plan_claude-opus-5-6.md
- 구현 커밋: d3509a3

## 아키텍처
| 파일 | 역할 |
| :--- | :--- |
| `setup.sh` | `install`: `install_tools` -> `prepare_source` -> `prepare_models` -> `register_menu`. `uninstall`: 메뉴 2개, 복사본, 로그 삭제 |
| `install_quick_action.py` | 고치지 않음. `setup.sh`가 불러 메뉴를 만든다 |
| `make_subtitle.py` | `setup.sh`가 모델 준비 함수를 불러 쓴다. `/tmp/subtitle/models`의 모델은 SHA-256이 맞을 때만 가져온다 |
| `test_setup.py` | 임시 HOME과 가짜 `brew`, `curl`, `pbs`, `uname`으로 `setup.sh`를 실행한다 |

```
clone에서 실행:  SOURCE = 저장소 폴더                      -> 모델 -> 메뉴 등록 -> 전의 복사본 삭제
한 줄로 실행:    SOURCE = 임시 폴더 (tar.gz를 풀고 확인)   -> 모델 -> 복사본 교체 -> 메뉴 등록
```

## 핵심 설계 결정
- `install`과 `uninstall` 전체의 stdin을 `/dev/null`로 준다 - `curl | bash`의 stdin은 스크립트 자신이라 `brew`나 Python이 읽으면 안 된다. 명령마다 붙이면 빠뜨리기 쉽다.
- 복사본은 같은 폴더의 임시 폴더에 다 만든 뒤 이름만 바꾸고, 메뉴 등록까지 끝나야 옛것을 지운다 - 도중에 실패하면 옛것을 되돌린다.
- 도구는 터미널의 `PATH`가 아니라 메뉴가 쓰는 경로에서만 찾는다 - 터미널에서만 보이는 도구는 Finder에서 쓸 수 없다.
- 모델 준비는 `python -I -B`로 실행한다 - `-c`는 현재 폴더를 모듈 경로에 넣으므로, 다운로드 폴더 같은 곳에서 실행하면 그곳의 `json.py`를 읽을 수 있다. `-B`는 clone한 폴더에 `__pycache__`를 만들지 않는다.
- `/usr/bin/python3`는 실행해 보지 않고 제외한다 - 명령어 도구가 없는 Mac에서는 실행만 해도 설치 창이 뜬다.

## 진행 기록
- FSI-M1: `setup.sh`와 `test_setup.py` 작성. `/bin/bash -n`과 테스트 통과. 임시 HOME에서 실제 실행으로도 확인함 (아래 검증 결과).
- codex 리뷰 반영 (`review/FSI_refine_claude-opus-5-6.md`): 6건을 고치고 1건을 기각함. 테스트 16개.
- FSI-M2: `README.md`에 한 줄 설치/제거와 clone 설치를, `AGENTS.md`의 루트 전용 명령에 `setup.sh install`을 추가함.

## 계획 대비 변경
| 항목 | 계획 | 최종 구현 | 상황과 근본 이유 |
| :--- | :--- | :--- | :--- |
| 복사본을 두는 때 | 모델 준비 전 | 모델 준비 뒤, 메뉴 등록 직전 | 모델을 받지 못하면 메뉴 없이 복사본만 남거나, 전에 설치한 스크립트만 새것으로 바뀐다. 모두 준비된 뒤에 바꾸면 실패했을 때 아무것도 달라지지 않는다 |
| 복사본 자리에 있는 저장소 | 언급 없음 | 이 스크립트가 만든 표시 파일(`.installed_by_setup`)이 없으면 지우거나 덮어쓰지 않음 | 사용자가 그 폴더에 직접 clone했으면 `rm -rf`가 저장소를 지운다 |
| 도구 확인 | 터미널의 `PATH`에서 `ffmpeg`, `whisper-cli`, Python | 메뉴가 쓰는 경로에서 찾고 `ffprobe`도 확인 | 메뉴가 실제로 쓰는 것과 다르게 확인하면 설치는 성공하고 첫 변환에서 실패한다 (리뷰 R4, R5) |
| `make_subtitle.py` | 함수를 그대로 사용 | `resolve_model_dir()`가 `/tmp`의 모델을 확인한 뒤 가져옴 | 계획은 이 함수가 해시를 확인한다고 봤지만, `/tmp/subtitle/models`에서 복사하는 경우는 확인하지 않고 있었다 (리뷰 R2) |

## 검증 결과
- 자체 검증(`test_*.py`) 모두 통과.
- 실제 실행 (2026-12-26, 임시 HOME, `cat setup.sh | bash -s install`): 실제 GitHub의 tar.gz를 받아 설치, VAD 모델을 실제로 받아 SHA-256 확인, `plutil -lint` 통과. 메뉴에 기록된 명령을 `zsh`로 실행해 음성 합성으로 만든 짧은 영상의 자막을 만듦. `uninstall` 뒤 메뉴, 복사본, 로그가 없고 자막과 모델은 남음.
- 확인하지 못한 것: Finder에서 메뉴를 눌러 변환하기 (FSI-M3), 실제 `brew install`, 1.6GB 모델을 실제로 받기.

## 남은 한계
- FSI-M3은 `raw.githubusercontent.com`의 main에 `setup.sh`가 있어야 하므로 병합하고 push한 뒤에 한다.
- 모델 받기가 끊기면 처음부터 다시 받는다 (`make_subtitle.py`에 이어받기가 없음).
