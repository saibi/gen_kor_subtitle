# [CMN] 자막 프로젝트 3개의 공통 요소 관리 (CoMmoN)

## 1. 목표
`gen_kor_subtitle`, `my_vp`, `my_splayer`가 함께 쓰는 요소마다 원본을 하나로 정하고, 한쪽만 고쳐져 어긋나는 것을 명령 하나로 찾는다. 그동안 `my_vp`에서만 고친 것 3가지(번역 밀림, 메모리별 모델, 모델 손상 확인)도 `gen_kor_subtitle`에 가져온다 (CMN-Q3, CMN-Q6).

- 세 앱은 지금처럼 각자 독립된 저장소로 남고, 다른 저장소 없이도 설치되고 동작한다.
- 앱 동작이 바뀌는 것은 `gen_kor_subtitle`뿐이다. `my_vp`와 `my_splayer`는 문서와 비밀 정보 검사 훅만 고친다 (CMN-Q8).
- 범위 밖: 세 저장소의 엔진을 하나로 다시 쓰기, 4절 1)~4)에 없는 자막 품질 개선.

## 2. 현재 상태 (2026-12-26 확인)

| 프로젝트 | 하는 일 | 처리 방식 | 환경 |
| :--- | :--- | :--- | :--- |
| `gen_kor_subtitle` | 영상 파일의 자막을 한 번에 만듦. opensubtitles 검색, 내장 자막 추출, 번역 | `whisper-cli`를 묶음으로 실행 | macOS, 구형 Intel Linux |
| `my_vp` | IINA로 재생하면서 앞질러 자막을 만듦 | `whisper-server`, `llama-server`를 계속 띄움 | Apple Silicon Mac |
| `my_splayer` | 실시간 방송(HLS)에 자막을 띄움 | `my_vp` 엔진을 상속해서 씀 | Apple Silicon Mac |

공통 요소와 지금의 관리 상태:

| 요소 | 있는 곳 | 상태 |
| :--- | :--- | :--- |
| 작업 방식 (`m_*` 스킬) | `~/.agents/skills` | 이미 하나로 관리함 |
| 인식/번역 엔진 | `my_vp/ras.iinaplugin/engine.py` -> `my_splayer/engine/ras_engine.py` | 932줄이 바이트까지 같음. 복사한 커밋(`8b18e74`)을 `my_splayer/AGENTS.md`에 손으로 적음. 어긋나도 알려 주는 것이 없음 |
| 옮겨 적은 함수 (번역 대상 판정, 음성 구간 묶기 등) | `gen_kor_subtitle/mixed_subtitle.py` -> `my_vp` 엔진 | 단위(샘플/초)와 구조가 달라 파일은 공유할 수 없음. 판정 결과는 같음 (아래) |
| 모델 파일 | `~/.cache/whisper-cpp/models` | 세 프로젝트가 같은 폴더를 씀. 이름, 주소, SHA-256은 `gen_kor_subtitle`과 `my_vp/setup.sh`에 따로 적음. 지금은 겹치는 값이 같음 |
| 비밀 정보 검사 훅 (`.githooks/`) | `my_vp`, `my_splayer` | 네 파일이 모두 같음. **`gen_kor_subtitle`에는 없음** (이 저장소도 public) |
| 커밋 이메일 | 저장소별 git 설정 | `my_vp`, `my_splayer`는 noreply 주소. **`gen_kor_subtitle`은 개인 이메일이었음** (CMN-Q4로 바꿈) |

전제 확인:

| 확인한 것 | 결과 |
| :--- | :--- |
| `needs_translation()`이 두 저장소에서 같은 판정을 하는가 | 무작위 문장 20만 개에서 다른 결과 0건 |
| 음성 구간 해석과 묶기가 같은가 | 무작위 입력 2만 개에서 1건만 다름. 길이가 25초에 딱 맞는 구간의 소수점 오차이고 실제 영향은 없음 |
| git submodule로 공유할 수 있는가 | `git archive`로 만든 묶음에서 submodule 폴더가 비어 있음. `my_vp/setup.sh`는 GitHub의 `archive/refs/heads/main.tar.gz`를 받아 설치하므로, 엔진을 submodule로 옮기면 설치 방식도 바꿔야 함 |
| `gen_kor_subtitle`에서도 번역이 밀리는가 | **재현됨.** 문장이 여러 줄에 걸친 대사 25줄짜리 3묶음(영어 2, 독일어 1)을 직접 만들어 로컬 번역기로 번역함. 지금 방식은 3묶음 모두 도중부터 번역이 앞줄로 당겨지고, 끝의 몇 줄은 원문에 없는 말로 채워짐. 키에 원문 앞부분을 넣으면 3묶음 모두 끝까지 제자리를 지킴. 프롬프트는 같음. 시간은 묶음당 5.1~6.7초에서 7.5~8.2초로 늘어남 |
| 짧은 외국어 대사가 한글로 적히는가 | 합성 음성에서는 피해가 작음. 프랑스어와 일본어의 짧은 대사 7개 중 1개만 한글이 됐고, 그것도 뜻이 맞음 ("Merci." -> "감사합니다."). 한국어의 짧은 대사 3개 중 2개는 일본어로 잘못 감지됐고, 한국어로 다시 인식하면 바로잡힘. 그래서 다시 인식하는 단계 자체는 필요함 |
| 모델 해시 계산 시간 | Python `hashlib`로 4.6GB에 2.5초 (M1 Max). 다운로드 직후 한 번이면 부담이 없음 |

## 3. 관리 방식
원칙은 **"원본은 하나, 나머지는 고치지 않는 복사본, 어긋남은 스크립트가 확인"** 이다. `my_splayer`가 이미 쓰는 방식을 나머지 요소로 넓히고, 사람이 기억하던 확인을 자동으로 바꾼다.

| 요소 | 원본 | 복사본 | 맞추는 기준 |
| :--- | :--- | :--- | :--- |
| 인식/번역 엔진 | `my_vp` | `my_splayer` | 바이트까지 같음 |
| 비밀 정보 검사 훅 | `my_vp` | `my_splayer`, `gen_kor_subtitle` | 바이트까지 같음 |
| 모델 이름과 SHA-256 | `my_vp/setup.sh` | `gen_kor_subtitle` | 원본의 모든 모델이 복사본에 있고 값이 같음 |
| 번역 대상 판정 | `gen_kor_subtitle` | `my_vp` 엔진 | 같은 예문에 같은 결과 |
| 작업 방식 | `my_skills` | 없음 | 지금 그대로 |

공통 요소를 고치는 순서:
1. 원본 저장소에서 고치고 그 저장소의 자체 검증을 통과시켜 main에 넣는다.
2. `python3 check_common.py`를 실행한다. 뒤처진 복사본과 복사 명령이 나온다.
3. 복사하고, 그 저장소의 `AGENTS.md`에 적힌 원본 커밋을 고치고, 그 저장소의 자체 검증을 돌린 뒤 커밋한다. 앱 동작이 바뀌면 버전도 그 저장소의 규칙대로 올린다.

## 4. 단계별 상세
### 1) 자체 검증 정상화
- `test_mixed_subtitle.py`의 `test_finder_installs_mixed_mode_for_korean_movies`가 main에서 실패한다. `4bb09de`가 Finder 빠른 동작에서 `--lang mixed`를 뺐는데 테스트는 그대로다. 테스트의 이름과 기대값을 지금 동작에 맞춘다. 앱 코드는 고치지 않는다.

### 2) 번역 밀림 (로컬 번역기)
- `translate_batch()`의 `local` 분기에서만 키를 `"<원래 키>: <원문 한 줄>"`로 바꿔 프롬프트와 스키마에 넣고, 응답을 받으면 원래 키로 되돌린다. 원문의 줄바꿈은 공백으로 바꾼다. 부르는 쪽(`translate()`, `translate_selected()`)과 반환 형식은 그대로다.
- claude, codex, agy는 지금 방식을 유지한다. 로컬 모델에서만 재현했고, 명령줄 번역기는 확인하지 않았다.
- 작은 모델은 번역 뒤에 다음 줄의 키를 덧붙이기도 하므로, 응답에서 키로 시작하는 줄을 지운다 (S1에서 추가).
- 이미 저장된 로컬 번역 캐시에는 밀린 번역이 있을 수 있다. `cache_engine()`의 로컬 이름에 형식 번호를 넣어 새로 번역하게 한다. 다른 번역기의 캐시는 그대로 쓴다.

### 3) 짧은 대사의 언어 (혼합 모드) [제외]
- CMN-Q6에 따라 `mixed_subtitle.py`는 고치지 않는다. 짧은 묶음을 한국어로 다시 인식하는 지금 방식을 유지한다. `my_vp`와 일부러 다르게 둔 것이므로 `COMMON.md`에 이유와 함께 적는다.

### 4) 모델 고르기와 손상 확인
- 메모리(`SC_PHYS_PAGES * SC_PAGE_SIZE`)가 16GB보다 작으면 `gemma-4-E2B-it-Q4_0.gguf`(약 2.8GB)를, 아니면 지금의 E4B를 쓴다. 기준은 `my_vp`의 `pick_models()`와 같다. `LTR_MODEL`로 지정한 모델이 늘 먼저다. 캐시 키에 모델 파일명이 들어가므로 두 모델의 번역은 섞이지 않는다.
- E2B는 한 번에 많이 번역하면 밀리므로 5줄씩 번역한다. E4B와 그 밖의 모델은 지금처럼 25줄이다. `LTR_MODEL`로 지정한 모델은 파일명에 `E2B`가 있는지로 정한다 (CMN-Q7).
- Whisper 모델은 바꾸지 않는다. 이 프로젝트는 인식이 끝난 뒤 번역 모델을 띄우므로 둘이 동시에 메모리를 쓰지 않는다.
- `make_subtitle_linux.py`의 `MODEL_SHA256`을 `make_subtitle.py`로 옮기고 Gemma 두 모델을 더한다. Linux용은 그것을 가져다 쓴다.
- `make_subtitle.py`의 `ensure_file_downloaded()`가 Linux용처럼 받을 때마다 따로 만든 임시 폴더에 받고, 해시가 맞을 때만 `os.replace()`로 옮긴다. 지금은 `.part` 경로가 고정이라 두 작업이 같은 모델을 동시에 받으면 서로의 파일을 건드린다. Linux 혼합 모드의 Gemma도 이 함수로 받는다.
- 이미 있는 파일은 macOS에서는 지금처럼 그대로 쓰고, Linux용은 지금처럼 실행할 때마다 해시를 확인한다 (번역 모델도 같다). Linux용의 다운로드와 새 파일 확인은 공통 함수에 맡겨 중복을 없앤다.
- 해시가 다르면 다운로드 실패와 똑같이 오류를 알리고 `SystemExit`로 끝낸다. `local_model_path()`가 이것을 `RuntimeError`로 바꾸므로 혼합 모드는 원문 자막을 저장한다. Linux용이 지금 쓰는 `ValueError`를 그대로 옮기면 인식 결과까지 잃는다 (확인함).
- 받을 수 있는 모델은 모두 해시 표에 있어야 한다. 표에 없는 이름이면 받지 않고 오류로 끝낸다.

### 5) `check_common.py`
- 형제 저장소는 `git worktree list --porcelain` 첫 줄(루트)의 상위 폴더에서 찾는다. 워크트리에서 실행해도 같은 곳을 본다.
- 형제 저장소의 파일은 작업 폴더가 아니라 `git show main:<경로>`로 읽는다. 진행 중인 수정이나 워크트리에 영향받지 않는다. 이 저장소의 파일은 스크립트가 있는 폴더에서 읽어, 병합하기 전에도 워크트리에서 확인할 수 있다. 다른 저장소에는 아무것도 쓰지 않는다.
- 결과는 항목마다 한 줄이다.

| 결과 | 조건 | 안내 |
| :--- | :--- | :--- |
| `[같음]` | 원본과 복사본이 같음 | 없음 |
| `[원본이 앞섬]` | 복사본이 적힌 커밋의 원본과는 같고, 지금 원본과는 다름 | 복사 명령과 새 커밋 번호 |
| `[복사본이 수정됨]` | 복사본이 적힌 커밋의 원본과도 다름 | 고친 내용을 원본으로 옮기라는 안내 |
| `[다름]` | 훅(내용이나 실행 권한), 모델 표, 판정 예문이 어긋남 | 어긋난 이름과 양쪽 값 |
| `[다름]` | 엔진이 지금 원본과는 같은데 적힌 커밋의 원본과는 다름 | 적힌 커밋을 고치라는 안내 |
| `[건너뜀]` | 형제 저장소가 없음 (Linux 노트북 등) | 없는 저장소 이름 |

- 어긋난 것이 있으면 종료 코드 1, 모두 같거나 건너뛰었으면 0이다. 파일이나 적힌 커밋을 읽지 못하면 `[같음]`으로 넘기지 않고 1로 끝낸다.
- 고치는 기능은 넣지 않는다. 복사는 명령 한 줄이고, 버전과 검증은 그 저장소의 규칙을 따라야 하기 때문이다.

### 6) 비밀 정보 검사 훅
- `my_vp`의 `.githooks/` 네 파일을 (CMN-Q8에 따라 원본을 고친 뒤) 실행 권한까지 그대로 복사하고 `git config core.hooksPath .githooks`를 설정한다.
- 넣기 전에 지금의 파일과 전체 이력을 훅의 검사로 한 번 훑는다. 걸리는 것이 있으면 진짜 비밀인지 확인하고 사용자에게 알린다.
- `AGENTS.md`에 `my_splayer`의 "비밀 정보 검사 훅" 절과 같은 내용을 넣고, 커밋 이메일은 noreply 주소를 쓴다고 적는다. git 설정은 clone에 따라가지 않으므로 다른 PC에서도 두 설정이 필요하다.

### 7) 문서
- `COMMON.md` (이 저장소): 3절의 표와 고치는 순서, 그리고 세 프로젝트를 언제 쓰는지.
- `README.md`, `README_LINUX.md`: 메모리에 따른 번역 모델. `README.md`에는 관련 프로젝트 두 개의 링크와 한 줄 설명도.
- `my_vp/AGENTS.md`: 엔진, 훅, 모델 표를 고쳤으면 **main에 병합한 뒤** `python3 "$ROOT/../gen_kor_subtitle/check_common.py"`를 실행하라는 한 줄. `$ROOT`는 그 파일의 "워크트리"에 나온 값이다. 상대 경로만 적으면 워크트리에서 찾지 못하고, 스크립트는 형제 저장소의 main만 읽는다. 지금은 `my_vp`에서 일하는 에이전트가 `my_splayer`에 복사본이 있다는 것을 알 수 없다.
- `my_splayer/AGENTS.md`: 이미 있는 복사 설명 뒤에 같은 한 줄.

## 5. 구현 구조
- 고칠 파일: `make_foreign_subtitle.py`, `make_subtitle.py`, `make_subtitle_linux.py`와 그 테스트, `test_mixed_subtitle.py`(M1만).
- 새 파일: `check_common.py`, `test_check_common.py`, `COMMON.md`. 표준 라이브러리만 쓴다.
- `test_check_common.py`는 임시 git 저장소 세 개로 확인한다. 실제 형제 저장소의 상태에 따라 이 저장소의 자체 검증이 실패하면 안 되기 때문이다.
- 다른 저장소의 변경은 각 저장소의 main에 작은 커밋으로 넣는다. `my_splayer`에는 `AIR` 워크트리가 있으므로 그 폴더와 브랜치는 건드리지 않는다. push는 사용자에게 묻는다.

```
python3 check_common.py
```

## 6. 결정 사항
- **CMN-Q1** 공통 요소를 어떤 방식으로 관리할까? - [확정] A. 파일째 공유하는 코드는 엔진 하나이고 쓰는 곳도 두 곳이라, 설치 방식을 바꾸면서까지 분리할 이유가 없다. 같은 엔진을 쓰는 앱이 늘면 B를 다시 검토한다.
  - A. 저장소 3개 유지 + 원본 지정 + 복사 + 확인 스크립트
  - B. 공통 엔진을 새 저장소로 분리하고 세 곳에서 가져다 씀
  - C. 저장소 하나로 통합
- **CMN-Q2** 엔진의 원본을 어디에 둘까? - [확정] A. 엔진을 실행하고 시험하는 곳이 `my_vp`이고, `gen_kor_subtitle`은 이 엔진을 쓰지 않아 고친 결과를 확인할 수 없다. 관리 문서와 확인 스크립트는 `gen_kor_subtitle`에 둔다.
  - A. 지금처럼 `my_vp` / B. 원조인 `gen_kor_subtitle`로 옮김
- **CMN-Q3** `my_vp`에서만 고친 것(번역 밀림, 짧은 대사의 언어, 메모리별 모델, 모델 손상 확인)을 어떻게 할까? - [확정] B. 이 계획에 모두 넣는다 (4절 2)~4)). 짧은 대사의 언어는 CMN-Q6에서 뺐다.
  - A. `COMMON.md`에 적어 두고 별도 계획으로 하나씩 / B. 이 계획에 넣음 / C. 하지 않음
- **CMN-Q4** `gen_kor_subtitle`에도 비밀 정보 검사 훅과 noreply 커밋 이메일을 적용할까? - [확정] A. 이메일은 계획을 커밋하기 전에 바꿨고 (2026-12-26, 이 저장소의 git 설정), 훅은 CMN-M6에서 넣는다. 이미 공개된 커밋 22개의 이메일은 그대로 둔다. 이력을 다시 써도 복제된 사본에는 효과가 없다.
  - A. 둘 다 적용하고 기존 이력은 그대로 둠 / B. 훅만 / C. 적용하지 않음
- **CMN-Q5** 단계를 나눌까? - [확정] A. 자막 결과를 실제 영상으로 확인하고 넘어갈 수 있다. 다른 에이전트와의 병렬 작업도 고려해, 자막 코드와 파일이 겹치지 않는 확인 스크립트(CMN-M5)를 S1의 일감으로 떼었다 (9절).
  - A. 두 단계 (S1 자막 개선 -> S2 관리 체계) / B. 나누지 않고 한 번에
- **CMN-Q6** 짧은 대사의 언어(4절 3))를 어떻게 할까? (CMN-P-R3) - [확정] A. 이 처리는 한국어 영상용인 `--lang mixed`에만 있고 외국영화용 `make_foreign_subtitle.py`는 쓰지 않아 얻는 것이 거의 없다. 반대로 긴 외국어 대사가 많은 한국 영화에서는 맞게 인식한 짧은 한국어 대사까지 외국어로 다시 인식하게 된다.
  - A. 이 계획에서 뺌 / B. 한국어로 감지된 대사는 유지하고 조건을 좁혀 넣음 / C. 처음 계획대로 주 언어로 다시 인식
- **CMN-Q7** E2B에서 번역이 밀리는데 어떻게 할까? (S1의 실제 확인) - [확정] D. 처음에는 A로 정했으나 혼합 모드에서 두 모델 모두 묶음 5가 밀려 (CMN-S1-R7) D로 바꿨다. D는 두 모델, 두 모드의 6묶음에서 모두 밀리지 않았고, 섞여 나온 키는 지운다. 시간은 묶음당 0.5초쯤 늘어난다.
  - A. E2B만 10줄씩 번역 / B. E2B만 키에 원문 한 줄을 모두 넣음 / C. E2B를 넣지 않음 / D. 모든 로컬 모델의 키에 원문 한 줄을 넣고 E2B는 5줄씩 번역
- **CMN-Q8** 비밀 정보 검사 훅의 문제(CMN-S2-R1~R5)를 어떻게 할까? (S2의 교차리뷰) - [확정] A. 세 저장소가 모두 public이고 문제가 모두 재현됐다.
  - A. 이 계획에서 `my_vp`의 원본을 고치고 두 저장소에 복사 / B. 그대로 병합하고 `my_vp`의 별도 작업으로 고침 / C. gitleaks로 바꿈

## 7. 마일스톤
| # | 내용 | 완료 기준 |
| :--- | :--- | :--- |
| CMN-M1 | 자체 검증 정상화 | `for t in test_*.py; do python3 "$t" \|\| exit 1; done`이 끝까지 통과 |
| CMN-M2 | 번역 밀림 | 테스트: 로컬 요청의 키 순서가 입력과 같고 원문이 들어 있으며, 반환 키는 원래대로임. 옛 로컬 캐시를 쓰지 않고 다른 번역기의 캐시는 그대로 씀. 실제 모델(E4B): 외국영화와 혼합 모드 모두 10절의 25줄 6묶음에서 밀림이 없음 |
| CMN-M4 | 모델 고르기와 손상 확인 | 테스트: 16GB 경계의 양쪽에서 맞는 모델, `LTR_MODEL` 우선, 받을 수 있는 모델이 모두 해시 표에 있음. 해시가 다르거나 받기에 실패하면 새 파일을 남기지 않고, 이미 있던 정상 파일은 그대로임. 두 작업이 같은 모델을 동시에 받아도 정상 파일이 남음. 혼합 모드에서 Gemma의 해시가 다르면 원문 자막을 저장하고 오류로 끝남. 실제로 E2B를 받아 해시 확인을 통과하고, 외국영화와 혼합 모드 모두 10절의 6묶음에서 밀림이 없음 |
| CMN-M5 | `check_common.py`와 테스트 | 임시 저장소에서 9절 J1의 테스트 항목이 각각 맞는 문구와 종료 코드로 나옴. 실제 세 저장소에서 실행하면 엔진이 `[같음]` |
| CMN-M6 | 비밀 정보 검사 훅 | `sh .githooks/test.sh` 통과, 확인 스크립트에서 훅이 `[같음]`, 이 저장소의 `git config core.hooksPath`가 `.githooks`, `git config user.email`이 noreply 주소 |
| CMN-M7 | 문서와 두 저장소의 안내 줄 | `COMMON.md`가 있고, `my_vp`와 `my_splayer`의 `AGENTS.md`에 확인 명령이 있고, 그 명령이 루트와 워크트리에서 모두 스크립트를 찾음. 두 저장소의 `python3 -m unittest` 통과 |

CMN-M3(짧은 대사의 언어)은 CMN-Q6에 따라 뺐다. 다른 번호는 그대로 둔다.

## 8. 단계
| 단계 | 내용 | 마일스톤 | 끝났을 때의 상태 (완료 기준) | 다음 단계가 쓰는 것 |
| :--- | :--- | :--- | :--- | :--- |
| CMN-S1 | 자막 개선, 확인 스크립트(일감 J1) | M1, M2, M4, M5 | 자체 검증이 모두 통과하고, E4B와 E2B 모두 10절의 대사에서 밀림이 없음. 실제 저장소에서 확인 스크립트를 실행하면 아직 없는 훅만 어긋난 것으로 나옴 | `check_common.py`, `make_subtitle.py`의 `MODEL_SHA256` 표 |
| CMN-S2 | 훅 적용, 문서, 두 저장소의 안내 줄 | M6, M7 | 실제 저장소에서 `check_common.py`가 종료 코드 0 | 없음 |

## 9. 일감
| 일감 | 마일스톤 | 고칠 파일 | 완료 기준 (명령) | 받는 시점 |
| :--- | :--- | :--- | :--- | :--- |
| CMN-J1 | M5 | `check_common.py`, `test_check_common.py` | `python3 test_check_common.py` | M4 뒤, S1의 마무리 검증 전 |

### CMN-J1 할 일
- 인터페이스: `python3 check_common.py` (인수 없음). 결과는 항목마다 한 줄로 표준 출력에 `[같음] <항목>`처럼 쓰고, 안내는 그 아래 줄에 두 칸 들여 쓴다. 종료 코드와 결과의 조건은 4절 5)의 표를 따른다.
- 위치: 이 저장소(`gen_kor_subtitle`)의 파일은 스크립트가 있는 폴더에서 바로 읽는다. 형제 저장소 `my_vp`, `my_splayer`는 `git worktree list --porcelain` 첫 줄에 나온 루트의 상위 폴더에서 찾고, 파일은 `git -C <저장소> show main:<경로>`로 읽는다. 엔진의 적힌 커밋만 `show <커밋>:<경로>`로 읽는다.
- 항목 네 가지:
  1. 엔진: 원본 `my_vp`의 `ras.iinaplugin/engine.py`, 복사본 `my_splayer`의 `engine/ras_engine.py`. 복사한 커밋은 `my_splayer`의 `AGENTS.md`에서 `` 커밋 `8b18e74` ``처럼 "커밋" 뒤의 백틱 안에 있는 16진수 7~40자다. 정확히 하나가 아니거나 그 커밋을 읽을 수 없으면 읽기 실패다. 바이트로 비교하고, 새 커밋 번호는 `my_vp`의 main에서 엔진을 마지막으로 고친 커밋이다.
  2. 훅: `.githooks/`의 `check-secrets`, `pre-commit`, `pre-push`, `test.sh`. 원본 `my_vp`, 복사본 `my_splayer`와 이 저장소. 복사본마다 한 줄이고, 파일이 없는 것도 `[다름]`이다. 실행 권한도 비교한다 (형제 저장소는 `git ls-tree main`의 모드, 이 저장소는 파일의 실행 권한). 실행 권한이 없으면 git이 훅을 건너뛴다.
  3. 모델: `my_vp`의 `setup.sh`에서 `<이름> <바이트> <SHA-256> <저장소>` 형식의 줄을, 이 저장소의 `make_subtitle.py`와 `make_subtitle_linux.py`에서 `'<이름>': '<SHA-256>'` 형식을 정규식으로 찾는다. `setup.sh`에 있는 이름(지금 5개)이 모두 이 저장소에도 있고 해시가 같아야 한다. 이름이 바뀌거나 빠진 것도 `[다름]`이고, 이 저장소에만 있는 모델은 허용한다. `setup.sh`에서 한 줄도 찾지 못하면 읽기 실패다.
  4. 번역 대상 판정: 이 저장소의 `mixed_subtitle.needs_translation(글, "ko" 또는 "en")`과 `my_vp` 엔진의 `needs_translation(글, "korean" 또는 "english")`가 스크립트에 적은 예문 15개 안팎에서 같은 결과를 내야 한다. 엔진은 임시 폴더에 쓴 뒤 `importlib`로 불러온다. 예문에는 한국어, 영어, 한영 혼용, 대문자 약어, 일본어, 중국어, 키릴 문자, 빈 글을 넣는다.
- 테스트: 임시 폴더에 작은 git 저장소 세 개를 만들고 스크립트를 복사해 넣어 하위 프로세스로 실행한다. 표의 여섯 조건, 읽기 실패(적힌 커밋이 없거나 읽을 수 없음), 훅의 내용은 같고 실행 권한만 다를 때, 모델 하나의 이름이 바뀌거나 빠졌을 때, 형제 저장소가 없을 때(종료 코드 0), 워크트리 안에서 실행할 때를 확인한다. 실제 형제 저장소, 네트워크, 사용자의 git 설정에 의존하지 않는다 (커밋할 때 이름과 이메일을 `git -c`로 준다).
- 참고: `test_local_translator.py` (임시 폴더와 하위 프로세스를 쓰는 unittest 방식).
- 하지 않을 것: 복사나 수정 기능, 다른 저장소에 쓰기, 다른 파일 고치기. `make_subtitle.py`의 해시 표는 메인이 같은 단계에서 옮기는 중이므로 그 파일을 고치지 않는다.

## 10. 부록: 번역 밀림 확인용 대사
전제 확인에 쓴 대사다 (직접 지은 글). 묶음 4~6은 S1에서 CMN-Q7을 확인하려고 더했다. 한 묶음이 25줄이고, 묶음마다 문맥 없이 한 번에 번역해 줄마다 원문과 뜻이 맞는지 읽어서 확인한다. 저장된 번역을 쓰지 않도록 `CACHE_DIR`을 빈 임시 폴더로 바꾸고 실행한다.

묶음 1 (영어):
```
I told you yesterday that if you ever
came back to this house without calling first,
I would lock the door and pretend
nobody was home.
That was before I knew
my own brother had sold the boat
to a man he met at the harbor.
Which man?
The one with the red scarf who said
he was looking for his daughter.
You believed him?
I believed the money
he put on the table.
How much are we talking about?
Enough to pay the hospital
and the rest of what we owe
to the bank before Friday.
And you didn't think to ask me?
You were asleep.
I was in the next room, Tom.
With the door closed and the radio on
so loud that the neighbors
called the police twice.
Fine.
Where is the boat now?
```

묶음 2 (영어):
```
The committee has decided, after a great deal
of discussion that went on until
three in the morning,
to postpone the vote.
Until when?
Until the engineers from the northern plant
can explain why the bridge,
which was inspected in March,
collapsed in April.
My father built that bridge.
Nobody is blaming
your father, Miss Keller.
Then why is his name
on the first page
of every newspaper in this city?
Because he signed the papers.
He signed what you
put in front of him.
Careful.
Or what?
Or someone who has been very patient
with you and your family
might stop
being patient.
Is that a threat?
```

묶음 3 (독일어):
```
Wenn du morgen früh um sechs
nicht am Bahnhof stehst,
fahre ich ohne dich
nach Hamburg.
Das würdest du nicht tun.
Ich habe schon einmal
eine Frau, die ich liebte,
auf einem Bahnsteig
stehen lassen.
Wer war sie?
Das spielt
keine Rolle mehr.
Für mich schon.
Sie hieß Clara und spielte
jeden Abend Klavier
im Hotel meines Onkels.
Und dann?
Dann kam der Krieg,
und das Hotel
wurde ein Lazarett.
Es tut mir leid.
Muss es nicht.
Nimm nur
den kleinen Koffer mit.
Versprochen.
```

묶음 4 (영어):
```
If the storm doesn't pass
before the ferry leaves tonight,
we'll have to sleep
in the car again.
I'm not sleeping in that car.
You said the same thing
last winter in Oslo.
And I was right.
The heater broke
at two in the morning
and you spent the rest of the night
complaining about your feet.
They were blue!
Nobody's feet
are blue, Martin.
Ask the woman who found us.
She said she had never seen
anyone so cold
who could still
talk that much.
She was being polite.
Give me the map.
Which one?
The one your mother drew
on the back of the menu.
```

묶음 5 (영어):
```
Every morning before the shop opened,
my grandfather would sit
by the window
and write one letter
to a woman in Lisbon.
Did she ever answer?
Not once
in thirty-one years.
Then how did he know
she was still alive?
He didn't.
He said that a letter
you never send
is only a diary,
but a letter nobody answers
is still a letter.
That's sad.
Is it?
When he died,
we found a box under the stairs
with every stamp
he had ever bought.
He never mailed them.
No.
He never mailed a single one.
```

묶음 6 (프랑스어):
```
Si tu crois que je vais
rester ici à t'attendre
pendant que tu cours
après cet homme,
tu te trompes.
Je ne cours après personne.
Alors explique-moi
pourquoi ta valise
est déjà dans la voiture.
C'est la valise
de ma sœur.
Ta sœur est partie
il y a trois semaines.
Elle a oublié
ce qu'elle avait
de plus précieux.
Quoi donc ?
Les lettres que papa
lui écrivait de prison.
Tu les as lues ?
Toutes.
Et maintenant je sais
qui a vraiment
mis le feu au moulin.
Ne le dis à personne.
```
