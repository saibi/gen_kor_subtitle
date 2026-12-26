# [FSI] Finder 메뉴 설치 스크립트 (Finder Service Installer)

## 1. 목표
Finder 우클릭 메뉴(빠른 동작/서비스)의 "한국어 자막 만들기", "외국영화 한국어 자막 만들기"를 `my_vp`처럼 `setup.sh install`, `setup.sh uninstall` 한 줄로 설치하고 제거한다.

- 지금은 저장소를 clone하고, Python 3.10 이상을 직접 골라 `install_quick_action.py`를 실행해야 한다. ffmpeg와 whisper.cpp가 없으면 첫 변환 때 Finder 뒤에서 설치되어 진행 상황이 보이지 않는다.
- 메뉴를 만드는 코드는 이미 있는 `install_quick_action.py`를 그대로 쓴다. 고치지 않는다.
- 범위 밖: 우클릭 메뉴 최상위에 표시하기(`TODO.md`), 메뉴의 이름과 동작 바꾸기, Linux(`setup_linux.sh`가 따로 있음), `llama.cpp`와 에이전트 CLI 설치(메뉴의 기본 번역기는 `claude`이고, 로그인은 사용자가 한다).

## 2. 전체 흐름
```
setup.sh install
  macOS 확인 -> 도구 준비(brew) -> 스크립트 위치 정하기 -> 모델 준비
  -> install_quick_action.py 실행 -> 안내
setup.sh uninstall
  메뉴 2개 삭제 -> 받아 둔 스크립트와 로그 삭제 -> 서비스 목록 갱신 -> 남긴 것 안내
```

전제 확인 (2026-12-26, 임시 HOME에서 실험):

| 확인한 것 | 결과 |
| :--- | :--- |
| 로그인 없이 저장소를 받을 수 있는가 | `https://github.com/saibi/gen_kor_subtitle/archive/refs/heads/main.tar.gz`가 200, 약 129KB, 0.5초. 필요한 파일 4개가 로컬과 같음 |
| 스크립트 4개만 다른 폴더로 복사해도 되는가 | 됨. 공백이 있는 `Library/Application Support/gen_kor_subtitle`에서 설치되고, `plutil -lint` 통과, 메뉴에 기록된 경로가 따옴표로 감싸짐. 두 스크립트의 `--help`도 실행됨 (변환은 확인하지 않음) |
| 시스템 Python | `/usr/bin/python3`는 3.9.6이라 설치에 쓸 수 없음. `/opt/homebrew/bin/python3`는 3.15.3 |
| `curl \| bash -s install` 구분 | stdin으로 실행하면 `BASH_SOURCE[0]`이 비어 있음 (macOS 기본 bash 3.2) |
| `make_subtitle.py`의 함수로 모델만 준비할 수 있는가 | 됨. 다른 폴더에서 `sys.path`에 스크립트 폴더를 넣고 호출하면 이미 있는 모델 2개의 경로를 바로 돌려줌 (새로 받는 것은 확인하지 않음) |
| Homebrew 패키지 이름 | `whisper-cpp`는 `whisper.cpp`로 바뀜 (옛 이름은 경고만 나옴) |

## 3. 단계별 상세
### 1) 설치 (`install`)
1. `uname -s`가 `Darwin`이 아니면 `README_LINUX.md`를 안내하고 종료 코드 1로 끝낸다.
2. 도구: `PATH`를 메뉴가 쓰는 경로(`/opt/homebrew/bin`, `/usr/local/bin`, `~/.local/bin`, 시스템 경로)로 바꾼다. `ffmpeg`(`ffprobe` 포함), `whisper-cli`, Python 3.10 이상 중 없는 것만 모아 `brew install`(`ffmpeg`, `whisper.cpp`, `python`)로 설치한다. stdin은 `/dev/null`로 준다 (`curl | bash`에서는 stdin이 스크립트 자신이다). `brew`가 필요한데 없으면 https://brew.sh 를 안내하고 끝낸다. 설치 뒤 다시 확인한다.
3. 스크립트 위치 (FSI-Q1):
   - clone에서 실행 (`BASH_SOURCE[0]`이 있고 같은 폴더에 필요한 파일 4개가 있음): 그 폴더의 절대 경로를 쓴다. 코드를 고치면 바로 반영된다. 5번까지 성공하면 전에 한 줄로 받아 둔 복사본을 지운다.
   - 한 줄로 실행 (`curl -fsSL https://raw.githubusercontent.com/saibi/gen_kor_subtitle/main/setup.sh | bash -s install`): main의 tar.gz를 `mktemp -d` 폴더에 풀고, `make_subtitle.py`, `make_foreign_subtitle.py`, `mixed_subtitle.py`, `install_quick_action.py`가 모두 일반 파일인지(심볼릭 링크가 아닌지) 확인한다. 4번까지 성공하면 `~/Library/Application Support/gen_kor_subtitle`에 복사한다 (구현하면서 변경: 모델 준비 전 -> 뒤). 그 전에 실패하면 전에 설치한 것을 건드리지 않는다. 교체나 메뉴 등록에 실패하면 전의 복사본을 되돌린다. 복사본에는 표시 파일 `.installed_by_setup`을 두고, 표시가 없는 폴더는 사용자의 것이므로 덮어쓰거나 지우지 않는다 (구현하면서 추가).
4. 모델 (FSI-Q2): `"$PY" -B -c '...' "$SOURCE"`로 `make_subtitle`을 불러와 `resolve_model_dir(None)`과 `ensure_file_downloaded()`로 `WHISPER_MODELS["large-v3-turbo"]`와 `VAD_MODEL`을 준비한다. 받은 파일의 SHA-256 확인은 이 함수가 한다 (`/tmp/subtitle/models`에서 가져오는 모델도 확인하도록 고침). 실패하면 메뉴를 등록하지 않고 끝내고, 다시 실행하라고 알린다 (이어받기는 없다).
5. `"$PY" "$SOURCE/install_quick_action.py"`를 실행한다. 다시 실행하면 덮어쓰므로 업데이트도 같은 명령이다.

### 2) 제거 (`uninstall`)
- `~/Library/Services/`의 메뉴 2개, `~/Library/Application Support/gen_kor_subtitle`, `~/Library/Logs/make_subtitle.log`를 지우고 `/System/Library/CoreServices/pbs -update`를 실행한다.
- Python이나 저장소가 없어도 되도록 bash만 쓴다. 메뉴 이름은 `install_quick_action.py`의 `ACTIONS`와 같은지 테스트로 확인한다.
- 설치된 것이 없어도 성공으로 끝난다. 다른 서비스(`*.workflow`)와 clone한 저장소는 건드리지 않는다.
- 도구, 모델(`my_vp`, `my_splayer`와 공유), 번역 캐시는 남기고 위치와 지우는 명령을 알려 준다.

## 4. 공통 모듈
- `my_vp/setup.sh`의 형식을 따른다: `install`/`uninstall` 인수 하나, 그 밖에는 사용법을 stderr에 쓰고 종료 코드 2, `set -euo pipefail`, 받다가 끊겨도 일부만 실행되지 않게 마지막 줄에서만 `main "$@"` 호출, `say`/`fail` 함수, 임시 폴더는 `trap ... EXIT`로 정리.
- bash 3.2에서 돌아야 한다. 한글 바로 앞의 변수는 `${name}`으로 쓴다.
- 오류는 `오류: <원인과 할 일>` 한 줄로 stderr에 쓰고 종료 코드 1로 끝낸다.

## 5. 구현 구조
| 파일 | 변경 |
| :--- | :--- |
| `setup.sh` | 새 파일, 실행 권한. 약 100줄 |
| `test_setup.py` | 새 파일. 임시 HOME과 가짜 명령(`brew`, `curl`, `uname`)으로 실행해 실제 설정을 건드리지 않는다. 가짜 명령이 쓰이도록 `my_vp`의 `MY_VP_TEST_ROOT`처럼 테스트 전용 환경변수 `GKS_TEST_ROOT`를 `/opt/homebrew`, `/usr/local`, `pbs` 경로 앞에 붙인다. `install_quick_action.py`는 진짜 `pbs -update`를 부르지만 목록을 새로 읽을 뿐이다. macOS가 아니면 건너뛴다 |
| `README.md` | "Finder 우클릭 메뉴로 실행"의 명령을 `setup.sh`로 바꾼다 |
| `AGENTS.md` | 루트에서만 실행하는 명령에 `setup.sh install`을 추가한다 |

`install_quick_action.py`는 그대로 두고, 직접 실행하는 방법도 계속 된다.

## 6. 결정 사항
- **FSI-Q1** clone 없이 한 줄(`curl | bash`)로도 설치하게 할까? - [확정] clone과 한 줄 설치를 모두 지원한다. clone에서 실행하면 그 폴더를, 한 줄로 실행하면 받아 둔 복사본을 메뉴에 등록한다.
- **FSI-Q2** 설치할 때 음성 인식 모델(약 1.6GB)도 미리 받을까? - [확정] 미리 받는다. 이미 있으면 받지 않는다.

## 7. 마일스톤
| # | 내용 | 완료 기준 |
| :--- | :--- | :--- |
| FSI-M1 | `setup.sh`와 `test_setup.py` | `/bin/bash -n setup.sh` 통과. 테스트에서 설치, 재설치, 제거, 두 번 제거, 도구 없음, `brew` 없음, Linux, 잘못된 인수, 다른 서비스 보존, 메뉴 이름 일치를 확인. 한 줄 설치(가짜 tar.gz)에서 메뉴에 복사본 경로가 기록되고, 받기 실패 때 전에 설치한 것이 그대로인지 확인. 모델은 임시 HOME에 가짜 파일을 두어 실제로 받지 않음. `AGENTS.md`의 자체 검증 명령 전체 통과 |
| FSI-M2 | `README.md`(한 줄 설치/제거, clone 설치), `AGENTS.md` | 문서의 명령이 실제 사용법과 같음 |
| FSI-M3 | 실제 설치 확인 (main에 병합하고 push한 뒤, 루트에서) | 한 줄 설치 -> Finder 메뉴에서 짧은 영상 하나 변환 -> 한 줄 제거 -> 메뉴가 사라짐 -> 루트에서 `./setup.sh install`로 되돌림. 사용자 확인이 필요함 |
