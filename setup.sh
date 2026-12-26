#!/bin/bash
#
# Finder 우클릭 메뉴(빠른 동작)와 필요한 도구, 음성 인식 모델을 설치하거나 메뉴를 제거한다 (FSI). macOS 기본 bash 3.2에서 돈다.
# curl | bash로도 실행하므로 받다가 끊겨도 일부만 실행되지 않게 마지막 줄에서만 main을 부른다.
set -euo pipefail

TARBALL=https://github.com/saibi/gen_kor_subtitle/archive/refs/heads/main.tar.gz
FILES="make_subtitle.py make_foreign_subtitle.py mixed_subtitle.py install_quick_action.py"
SERVICES="$HOME/Library/Services"
COPY="$HOME/Library/Application Support/gen_kor_subtitle"  # 한 줄로 설치할 때 스크립트를 두는 곳
MARK=.installed_by_setup  # 이 스크립트가 만든 COPY라는 표시. 없으면 사용자의 폴더이므로 지우지 않는다
LOG="$HOME/Library/Logs/make_subtitle.log"
ROOT="${GKS_TEST_ROOT:-}"  # test_setup.py 전용
SCRIPT="${BASH_SOURCE[0]:-}"  # curl | bash면 비어 있다
SOURCE="" WORK="" PY="" EXPLAINED=""

usage() {
  cat <<'END'
사용법: setup.sh install     도구, 음성 인식 모델(약 1.6GB), Finder 우클릭 메뉴를 설치합니다.
                             다시 실행하면 업데이트합니다
        setup.sh uninstall   Finder 우클릭 메뉴와 로그를 지웁니다. 도구와 모델은 남깁니다
END
}

say() { printf '%s\n' "$@"; }

fail() {
  printf '오류: %s\n' "$*" >&2
  EXPLAINED=1
  exit 1
}

cleanup() {
  local status=$?
  if [ -n "$WORK" ] && [ -d "$WORK/old" ]; then  # 메뉴를 등록하기 전에 멈췄으면 전의 복사본을 되돌린다
    rm -rf "$COPY"
    if ! mv "$WORK/old" "$COPY"; then
      printf '전에 설치한 스크립트가 여기에 있습니다: %s\n' "$WORK/old" >&2
      WORK=""
    fi
  fi
  [ -z "$WORK" ] || rm -rf "$WORK"
  # mkdir, cp 등이 실패해 set -e로 끝난 경우 (128보다 크면 Ctrl+C 등으로 중단한 것)
  if [ "$status" != 0 ] && [ "$status" -le 128 ] && [ -z "$EXPLAINED" ]; then
    fail "파일 작업에 실패했습니다. 위의 메시지를 보고 권한과 디스크 공간을 확인한 뒤 다시 실행하세요."
  fi
}

own_copy() { [ ! -e "$COPY" ] || [ -e "$COPY/$MARK" ]; }

# ---------- 설치 ----------

# /usr/bin/python3는 버전이 낮고, 명령어 도구가 없는 Mac에서는 실행하면 설치 창이 뜬다
find_python() {
  PY=$(command -v python3) && [ "$PY" != /usr/bin/python3 ] &&
    "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null
}

missing_formulas() {
  { command -v ffmpeg && command -v ffprobe; } >/dev/null || echo ffmpeg
  command -v whisper-cli >/dev/null || echo whisper.cpp
  find_python || echo python
}

install_tools() {
  local missing
  # 메뉴가 쓰는 경로(install_quick_action.py)에서만 찾는다. 터미널에서만 보이는 도구는 Finder에서 쓸 수 없다
  export PATH="$ROOT/opt/homebrew/bin:$ROOT/usr/local/bin:$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
  missing=$(missing_formulas)
  if [ -n "$missing" ]; then
    command -v brew >/dev/null || fail "Homebrew가 필요합니다. https://brew.sh 에서 설치한 뒤 다시 실행하세요."
    say "도구 설치 중:" $missing
    brew install $missing || fail "도구를 설치하지 못했습니다. 위의 Homebrew 메시지를 확인하세요."
    missing=$(missing_formulas)
    [ -z "$missing" ] || fail "설치한 뒤에도 필요한 도구가 없거나 버전이 낮습니다:" $missing
  fi
  find_python  # 위에서는 하위 셸에서 불려 PY가 남지 않는다
}

has_files() {
  local name
  for name in $FILES; do
    if [ ! -f "$1/$name" ] || [ -L "$1/$name" ]; then return 1; fi
  done
}

prepare_source() {
  if [ -n "$SCRIPT" ]; then
    SOURCE=$(CDPATH='' cd "$(dirname "$SCRIPT")" && pwd -P)
    if has_files "$SOURCE"; then return; fi
  fi
  own_copy || fail "이 스크립트가 만들지 않은 폴더가 있습니다. 옮기거나, clone한 저장소면 그 안의 setup.sh를 실행하세요: $COPY"
  say "스크립트 받는 중"
  mkdir -p "${COPY%/*}"
  WORK=$(mktemp -d "$COPY.XXXXXX")  # 바꿀 때 이름만 바뀌게 같은 폴더에 만든다
  SOURCE="$WORK/repo"
  mkdir "$SOURCE"
  curl -fsSL "$TARBALL" | tar -xzf - -C "$SOURCE" --strip-components 1 || fail "스크립트를 받지 못했습니다: $TARBALL"
  has_files "$SOURCE" || fail "받은 스크립트에 필요한 파일이 없습니다: $TARBALL"
}

# 받기와 SHA-256 확인은 make_subtitle.py가 한다. -I는 현재 폴더의 파일을 모듈로 읽지 않게 한다
prepare_models() {
  say "음성 인식 모델 확인 중 (없으면 약 1.6GB를 받습니다)"
  "$PY" -I -B -c '
import sys
sys.path.insert(0, sys.argv[1])
import make_subtitle as ms
folder = ms.resolve_model_dir(None)
for model in (ms.VAD_MODEL, ms.WHISPER_MODELS["large-v3-turbo"]):
    ms.ensure_file_downloaded(folder / model["filename"], model["url"], model["filename"])
' "$SOURCE" || fail "모델을 준비하지 못해 메뉴를 등록하지 않았습니다. 다시 실행해 보세요."
}

register_menu() {
  local name
  if [ -n "$WORK" ]; then
    mkdir "$WORK/new"
    for name in $FILES; do cp "$SOURCE/$name" "$WORK/new/"; done
    touch "$WORK/new/$MARK"
    if [ -e "$COPY" ]; then mv "$COPY" "$WORK/old"; fi  # 여기부터 실패하면 cleanup이 되돌린다
    mv "$WORK/new" "$COPY"
    SOURCE="$COPY"
  fi
  "$PY" "$SOURCE/install_quick_action.py" || fail "Finder 메뉴를 등록하지 못했습니다."
  if [ -n "$WORK" ]; then
    rm -rf "$WORK/old"
  elif own_copy; then
    rm -rf "$COPY"  # 이제 메뉴가 clone한 폴더를 쓴다
  fi
}

install() {
  [ "$(uname -s)" = Darwin ] || fail "macOS에서만 쓸 수 있습니다. Linux는 README_LINUX.md를 보세요."
  install_tools
  prepare_source
  prepare_models
  register_menu
  say "" "설치했습니다. 외국영화 메뉴는 로그인된 claude CLI로 번역합니다."
}

# ---------- 제거 ----------

uninstall() {
  # 이름은 install_quick_action.py의 ACTIONS와 같아야 한다
  rm -rf "$SERVICES/한국어 자막 만들기.workflow" "$SERVICES/외국영화 한국어 자막 만들기.workflow"
  if own_copy; then rm -rf "$COPY"; else say "이 스크립트가 만들지 않은 폴더라 남겨 두었습니다: $COPY"; fi
  rm -f "$LOG"
  "$ROOT/System/Library/CoreServices/pbs" -update || true
  say "Finder 메뉴와 로그를 지웠습니다. 만든 자막은 그대로 있습니다." \
    "" "아래는 다른 프로그램도 쓸 수 있어 남겨 두었습니다. 필요 없으면 직접 지우세요:" \
    "  brew uninstall ffmpeg whisper.cpp python" \
    "  rm -r ~/.cache/whisper-cpp/models   # 모델. my_vp와 my_splayer도 씁니다" \
    "  rm -r ~/.cache/gen_kor_subtitle     # 번역 캐시"
}

main() {
  if [ $# != 1 ] || { [ "$1" != install ] && [ "$1" != uninstall ]; }; then
    usage >&2
    exit 2
  fi
  trap cleanup EXIT
  "$1" </dev/null  # curl | bash일 때 stdin은 이 스크립트 자신이라 brew 등이 읽으면 안 된다
}

main "$@"
