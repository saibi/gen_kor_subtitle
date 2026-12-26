# 자막 프로젝트 3개의 공통 요소

`gen_kor_subtitle`, `my_vp`, `my_splayer`가 함께 쓰는 것의 원본이 어디인지, 고치면 어떻게 맞추는지 적는다. 배경과 결정은 `plan/CMN_plan_*.md`에 있다.

## 언제 무엇을 쓰나
| 프로젝트 | 이럴 때 | 환경 |
| :--- | :--- | :--- |
| [gen_kor_subtitle](https://github.com/saibi/gen_kor_subtitle) | 영상 파일의 자막을 미리 만들어 둘 때. 내장 자막과 온라인 자막도 찾는다 | macOS, 구형 Intel MacBook의 Linux |
| [my_vp](https://github.com/saibi/my_vp) | 영상 파일을 IINA로 바로 보면서 자막을 띄울 때 | Apple Silicon Mac |
| [my_splayer](https://github.com/saibi/my_splayer) | 실시간 방송(HLS)을 자막과 함께 볼 때 | Apple Silicon Mac |

세 저장소는 서로 없어도 설치되고 동작한다.

## 원본과 복사본
원본은 하나이고, 복사본은 고치지 않는다.

| 요소 | 원본 | 복사본 | 맞추는 기준 |
| :--- | :--- | :--- | :--- |
| 인식/번역 엔진 | `my_vp`의 `ras.iinaplugin/engine.py` | `my_splayer`의 `engine/ras_engine.py` | 바이트까지 같음 |
| 비밀 정보 검사 훅 | `my_vp`의 `.githooks/` | `my_splayer`, `gen_kor_subtitle`의 `.githooks/` | 내용과 실행 권한이 같음 |
| 모델 이름과 SHA-256 | `my_vp`의 `setup.sh` | `gen_kor_subtitle`의 `make_subtitle.py`, `make_subtitle_linux.py` | 원본의 모든 모델이 복사본에 있고 값이 같음 |
| 번역 대상 판정 | `gen_kor_subtitle`의 `mixed_subtitle.py` | `my_vp` 엔진 | `check_common.py`의 예문에서 결과가 같음 |
| 작업 방식 (`m_*` 스킬) | [my_skills](https://github.com/saibi/my_skills) | 없음 | - |

## 고치는 순서
1. 원본 저장소에서 고치고, 그 저장소의 자체 검증을 통과시켜 main에 넣는다.
2. `gen_kor_subtitle`에서 `python3 check_common.py`를 실행한다. 세 저장소가 같은 폴더에 나란히 있어야 한다. 없는 저장소는 건너뛴다.
3. 안내대로 복사본을 맞추고, 그 저장소의 자체 검증을 돌린 뒤 커밋한다. 엔진이면 `my_splayer/AGENTS.md`에 적힌 원본 커밋도 고친다. 앱 동작이 바뀌면 버전도 그 저장소의 규칙대로 올린다.
4. 다시 실행해 모두 `[같음]`인지 확인한다.

`check_common.py`는 다른 저장소의 **main에 커밋된 것**만 읽고, 아무것도 고치지 않는다. 어긋난 것이나 읽지 못한 것이 있으면 종료 코드가 1이다.

## 일부러 다르게 둔 것
| 항목 | `gen_kor_subtitle` | `my_vp` 엔진 | 이유 |
| :--- | :--- | :--- | :--- |
| 짧은 외국어 대사 (혼합 모드) | 3초보다 짧으면 한국어로 다시 인식 | 영상의 주 언어를 따름 | 이 모드는 한국 영화용이다. 주 언어를 따르면 맞게 인식한 짧은 한국어 대사까지 외국어가 될 수 있다 (CMN-Q6) |
| 로컬 번역의 키 | 원문 한 줄 전체. E2B는 5줄, 그 밖에는 25줄씩 | 원문 앞 네 단어 | 한 번에 번역하는 줄이 많으면 앞 네 단어로는 번역이 앞뒤 줄로 밀린다 (CMN-Q7) |
| 16GB 미만의 Whisper 모델 | 바꾸지 않음 | 압축한 모델 | 인식이 끝난 뒤 번역 모델을 띄우므로 둘이 동시에 메모리를 쓰지 않는다 |
