#!/usr/bin/env python3
"""gen_kor_subtitle, my_vp, my_splayer의 공통 요소가 어긋나지 않았는지 확인한다."""

from dataclasses import dataclass
import hashlib
import importlib.util
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

SCRIPT_DIR = Path(__file__).resolve().parent
HOOK_FILES = ("check-secrets", "pre-commit", "pre-push", "test.sh")
OK_STATUSES = {"[같음]", "[건너뜀]"}

RECORDED_COMMIT_RE = re.compile(r"커밋\s*`([0-9a-fA-F]{7,40})`")
SETUP_MODEL_RE = re.compile(
    r'["\']?([A-Za-z0-9._-]+)["\']?\s+(\d+)\s+["\']?([0-9a-fA-F]{64})["\']?\s+["\']?([^\s"\']+)["\']?'
)
LOCAL_MODEL_RE = re.compile(  # 줄의 처음부터 맞춰 주석 처리한 항목을 세지 않는다
    r"""(?m)^\s*(['"])([A-Za-z0-9._-]+)\1\s*:\s*(['"])([0-9a-fA-F]{64})\3"""
)

# (문장, gen_kor_subtitle 언어 코드, my_vp 언어 이름)
TRANSLATION_CASES: tuple[tuple[str, str, str], ...] = (
    ("안녕하세요, 반갑습니다.", "ko", "korean"),
    ("안녕하세요, 반갑습니다.", "en", "english"),
    ("Hello, how are you?", "en", "english"),
    ("Hello, how are you?", "ko", "korean"),
    ("오늘 cafe 갔어.", "ko", "korean"),
    ("오늘 cafe and bar 갔어.", "ko", "korean"),
    ("오늘 API 서버 점검", "ko", "korean"),
    ("FBI", "ko", "korean"),
    ("FBI", "en", "english"),
    ("FBI CIA", "ko", "korean"),
    ("こんにちは", "ko", "korean"),
    ("ありがとう", "en", "english"),
    ("你好世界今天", "ko", "korean"),
    ("韓國", "ko", "korean"),
    ("Привет мир", "ko", "korean"),
    ("", "ko", "korean"),
    ("   ", "en", "english"),
    ("12345...", "en", "english"),
)


@dataclass(frozen=True)
class CheckResult:
    status: str
    label: str
    notes: tuple[str, ...] = ()


def run_git(repo: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        check=False,
    )


def find_siblings_dir(script_dir: Path) -> Path | None:
    res = run_git(script_dir, "worktree", "list", "--porcelain")
    if res.returncode == 0:
        for line in res.stdout.decode("utf-8", errors="replace").splitlines():
            if line.startswith("worktree "):
                return Path(line[len("worktree "):]).resolve().parent
    return None


def repo_exists(path: Path) -> bool:
    return path.is_dir() and (path / ".git").exists()


def missing_repos(repos: dict[str, Path]) -> list[str]:
    return [name for name, path in repos.items() if not repo_exists(path)]


def git_show(repo: Path, spec: str) -> bytes | None:
    res = run_git(repo, "show", spec)
    if res.returncode != 0:
        return None
    return res.stdout


def git_ls_tree_mode(repo: Path, ref: str, rel_path: str) -> str | None:
    res = run_git(repo, "ls-tree", ref, "--", rel_path)
    if res.returncode != 0:
        return None
    lines = res.stdout.decode("utf-8", errors="replace").splitlines()
    if not lines:
        return None
    return lines[0].split()[0]


def git_last_commit(repo: Path, ref: str, rel_path: str) -> str | None:
    # 적힌 커밋은 7자 이상이어야 읽는다. 사용자의 core.abbrev 설정을 따르지 않는다
    res = run_git(repo, "log", "-n", "1", "--abbrev=7", "--format=%h", ref, "--", rel_path)
    if res.returncode != 0:
        return None
    commit = res.stdout.decode("utf-8", errors="replace").strip()
    return commit or None


def sha256_short(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]


def exec_label(is_exec: bool) -> str:
    return "실행 가능" if is_exec else "실행 불가"


def check_engine(my_vp: Path, my_splayer: Path) -> CheckResult:
    label = "엔진 (my_vp -> my_splayer)"
    missing = missing_repos({"my_vp": my_vp, "my_splayer": my_splayer})
    if missing:
        return CheckResult("[건너뜀]", label, (f"없는 저장소: {', '.join(missing)}",))

    origin = git_show(my_vp, "main:ras.iinaplugin/engine.py")
    if origin is None:
        return CheckResult("[읽기 실패]", label, ("my_vp의 main:ras.iinaplugin/engine.py를 읽을 수 없습니다.",))

    copy = git_show(my_splayer, "main:engine/ras_engine.py")
    if copy is None:
        return CheckResult("[읽기 실패]", label, ("my_splayer의 main:engine/ras_engine.py를 읽을 수 없습니다.",))

    agents_raw = git_show(my_splayer, "main:AGENTS.md")
    if agents_raw is None:
        return CheckResult("[읽기 실패]", label, ("my_splayer의 main:AGENTS.md를 읽을 수 없습니다.",))

    try:
        agents_text = agents_raw.decode("utf-8")
    except UnicodeDecodeError:
        return CheckResult("[읽기 실패]", label, ("my_splayer의 main:AGENTS.md를 UTF-8로 해석할 수 없습니다.",))

    commits = RECORDED_COMMIT_RE.findall(agents_text)
    if len(commits) != 1:
        return CheckResult(
            "[읽기 실패]",
            label,
            (f"my_splayer/AGENTS.md에서 적힌 커밋을 하나로 찾을 수 없습니다 (발견: {len(commits)}개).",),
        )
    recorded_commit = commits[0]

    recorded = git_show(my_vp, f"{recorded_commit}:ras.iinaplugin/engine.py")
    if recorded is None:
        return CheckResult(
            "[읽기 실패]",
            label,
            (f"my_vp의 커밋 {recorded_commit}에서 ras.iinaplugin/engine.py를 읽을 수 없습니다.",),
        )

    latest_commit = git_last_commit(my_vp, "main", "ras.iinaplugin/engine.py")
    if latest_commit is None:
        return CheckResult("[읽기 실패]", label, ("my_vp의 엔진 마지막 커밋을 확인할 수 없습니다.",))

    if copy == origin and copy == recorded:
        return CheckResult("[같음]", label)

    if copy == origin and copy != recorded:
        return CheckResult(
            "[다름]",
            label,
            (
                f"엔진은 지금 원본과 같지만 my_splayer/AGENTS.md의 적힌 커밋({recorded_commit})과 다릅니다.",
                f"적힌 커밋을 {latest_commit}(으)로 고치세요.",
            ),
        )

    if copy != origin and copy == recorded:
        return CheckResult(
            "[원본이 앞섬]",
            label,
            (
                f"새 커밋: {latest_commit} (적힌 커밋: {recorded_commit})",
                # 작업 폴더에는 병합하지 않은 수정이 있을 수 있어 비교한 main의 파일을 꺼낸다
                # 복사본에 커밋하지 않은 수정이 있으면 덮어쓰지 않고 멈춘다
                f"복사 명령: git -C {shlex.quote(str(my_splayer))} diff --quiet HEAD -- engine/ras_engine.py"
                f" && git -C {shlex.quote(str(my_vp))} show main:ras.iinaplugin/engine.py"
                f" > {shlex.quote(str(my_splayer / 'engine' / 'ras_engine.py'))}",
            ),
        )

    return CheckResult(
        "[복사본이 수정됨]",
        label,
        (
            f"my_splayer/engine/ras_engine.py가 적힌 커밋({recorded_commit})의 원본과도 다릅니다.",
            "고친 내용을 my_vp/ras.iinaplugin/engine.py로 옮긴 뒤 다시 복사하세요.",
        ),
    )


def read_origin_hooks(my_vp: Path) -> tuple[dict[str, tuple[bytes, bool]] | None, str | None]:
    origin: dict[str, tuple[bytes, bool]] = {}
    for name in HOOK_FILES:
        rel = f".githooks/{name}"
        mode = git_ls_tree_mode(my_vp, "main", rel)
        content = git_show(my_vp, f"main:{rel}")
        if mode is None or content is None:
            return None, f"my_vp의 main:{rel}을(를) 읽을 수 없습니다."
        origin[name] = (content, mode == "100755")
    return origin, None


def compare_hooks(
    label: str,
    origin: dict[str, tuple[bytes, bool]],
    copy_map: dict[str, tuple[bytes, bool] | None],
) -> CheckResult:
    diffs: list[str] = []
    for name in HOOK_FILES:
        orig_bytes, orig_exec = origin[name]
        copy_entry = copy_map[name]
        if copy_entry is None:
            diffs.append(f".githooks/{name}: 원본 있음, 복사본 없음")
            continue
        copy_bytes, copy_exec = copy_entry
        if copy_bytes != orig_bytes:
            diffs.append(
                f".githooks/{name}: 내용 다름 (원본 {sha256_short(orig_bytes)}, 복사본 {sha256_short(copy_bytes)})"
            )
        if copy_exec != orig_exec:
            diffs.append(
                f".githooks/{name}: 실행 권한 다름 (원본 {exec_label(orig_exec)}, 복사본 {exec_label(copy_exec)})"
            )
    if not diffs:
        return CheckResult("[같음]", label)
    return CheckResult("[다름]", label, tuple(diffs))


def check_hooks_sibling(my_vp: Path, my_splayer: Path) -> CheckResult:
    label = "훅 (my_vp -> my_splayer)"
    missing = missing_repos({"my_vp": my_vp, "my_splayer": my_splayer})
    if missing:
        return CheckResult("[건너뜀]", label, (f"없는 저장소: {', '.join(missing)}",))

    origin, err = read_origin_hooks(my_vp)
    if err is not None or origin is None:
        return CheckResult("[읽기 실패]", label, (err or "my_vp 훅을 읽을 수 없습니다.",))

    copy_map: dict[str, tuple[bytes, bool] | None] = {}
    for name in HOOK_FILES:
        rel = f".githooks/{name}"
        mode = git_ls_tree_mode(my_splayer, "main", rel)
        content = git_show(my_splayer, f"main:{rel}")
        if mode is None or content is None:
            copy_map[name] = None
        else:
            copy_map[name] = (content, mode == "100755")

    return compare_hooks(label, origin, copy_map)


def check_hooks_local(my_vp: Path, script_dir: Path) -> CheckResult:
    label = "훅 (my_vp -> gen_kor_subtitle)"
    missing = missing_repos({"my_vp": my_vp})
    if missing:
        return CheckResult("[건너뜀]", label, (f"없는 저장소: {', '.join(missing)}",))

    origin, err = read_origin_hooks(my_vp)
    if err is not None or origin is None:
        return CheckResult("[읽기 실패]", label, (err or "my_vp 훅을 읽을 수 없습니다.",))

    copy_map: dict[str, tuple[bytes, bool] | None] = {}
    for name in HOOK_FILES:
        path = script_dir / ".githooks" / name
        if not path.is_file():
            copy_map[name] = None
            continue
        try:
            content = path.read_bytes()
            is_exec = bool(path.stat().st_mode & 0o100)
        except OSError as exc:
            return CheckResult("[읽기 실패]", label, (f"{path}을(를) 읽을 수 없습니다: {exc}",))
        copy_map[name] = (content, is_exec)

    return compare_hooks(label, origin, copy_map)


def parse_setup_models(text: str) -> dict[str, str]:
    models: dict[str, str] = {}
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        match = SETUP_MODEL_RE.search(line)
        if match:
            name, _, digest, _ = match.groups()
            models[name] = digest.lower()
    return models


def parse_local_models(script_dir: Path) -> tuple[dict[str, str], list[str], str | None]:
    models: dict[str, str] = {}
    conflicts: list[str] = []
    read_any = False
    for filename in ("make_subtitle.py", "make_subtitle_linux.py"):
        path = script_dir / filename
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            return {}, [], f"{filename}을(를) 읽을 수 없습니다: {exc}"
        read_any = True
        for match in LOCAL_MODEL_RE.finditer(text):
            name = match.group(2)
            digest = match.group(4).lower()
            if name in models and models[name] != digest:
                conflicts.append(
                    f"{name}: 이 저장소 내 해시 불일치 ({models[name]} vs {digest})"
                )
            models[name] = digest
    if not read_any:
        return {}, [], "make_subtitle.py와 make_subtitle_linux.py를 찾을 수 없습니다."
    return models, conflicts, None


def check_models(my_vp: Path, script_dir: Path) -> CheckResult:
    label = "모델 (my_vp -> gen_kor_subtitle)"
    missing = missing_repos({"my_vp": my_vp})
    if missing:
        return CheckResult("[건너뜀]", label, (f"없는 저장소: {', '.join(missing)}",))

    setup_raw = git_show(my_vp, "main:setup.sh")
    if setup_raw is None:
        return CheckResult("[읽기 실패]", label, ("my_vp의 main:setup.sh를 읽을 수 없습니다.",))

    try:
        setup_text = setup_raw.decode("utf-8")
    except UnicodeDecodeError:
        return CheckResult("[읽기 실패]", label, ("my_vp의 main:setup.sh를 UTF-8로 해석할 수 없습니다.",))

    origin_models = parse_setup_models(setup_text)
    if not origin_models:
        return CheckResult("[읽기 실패]", label, ("my_vp/setup.sh에서 모델 해시 항목을 찾지 못했습니다.",))

    local_models, conflicts, err = parse_local_models(script_dir)
    if err is not None:
        return CheckResult("[읽기 실패]", label, (err,))

    diffs: list[str] = list(conflicts)
    for name, origin_sha in origin_models.items():
        local_sha = local_models.get(name)
        if local_sha is None:
            diffs.append(f"{name}: 원본 {origin_sha}, 복사본 없음")
        elif local_sha != origin_sha:
            diffs.append(f"{name}: 원본 {origin_sha}, 복사본 {local_sha}")

    if not diffs:
        return CheckResult("[같음]", label)
    return CheckResult("[다름]", label, tuple(diffs))


def check_needs_translation(my_vp: Path, script_dir: Path) -> CheckResult:
    label = "번역 대상 판정 (gen_kor_subtitle -> my_vp)"
    missing = missing_repos({"my_vp": my_vp})
    if missing:
        return CheckResult("[건너뜀]", label, (f"없는 저장소: {', '.join(missing)}",))

    engine_bytes = git_show(my_vp, "main:ras.iinaplugin/engine.py")
    if engine_bytes is None:
        return CheckResult("[읽기 실패]", label, ("my_vp의 main:ras.iinaplugin/engine.py를 읽을 수 없습니다.",))

    if str(script_dir) not in sys.path:
        sys.path.insert(0, str(script_dir))
    try:
        import mixed_subtitle  # type: ignore[import-not-found]
    except Exception as exc:
        return CheckResult("[읽기 실패]", label, (f"mixed_subtitle.py를 불러올 수 없습니다: {exc}",))

    local_fn = getattr(mixed_subtitle, "needs_translation", None)
    if not callable(local_fn):
        return CheckResult("[읽기 실패]", label, ("mixed_subtitle.needs_translation 함수를 찾을 수 없습니다.",))

    with tempfile.TemporaryDirectory(prefix="check-common-") as tmp:
        engine_path = Path(tmp) / "my_vp_engine.py"
        engine_path.write_bytes(engine_bytes)
        spec = importlib.util.spec_from_file_location("check_common_my_vp_engine", engine_path)
        if spec is None or spec.loader is None:
            return CheckResult("[읽기 실패]", label, ("my_vp 엔진 모듈을 불러올 수 없습니다.",))
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except Exception as exc:
            return CheckResult("[읽기 실패]", label, (f"my_vp 엔진 모듈을 불러오는 중 오류: {exc}",))

    vp_fn = getattr(module, "needs_translation", None)
    if not callable(vp_fn):
        return CheckResult("[읽기 실패]", label, ("my_vp 엔진에서 needs_translation 함수를 찾을 수 없습니다.",))

    diffs: list[str] = []
    for text, local_lang, vp_lang in TRANSLATION_CASES:
        local_res = bool(local_fn(text, local_lang))
        vp_res = bool(vp_fn(text, vp_lang))
        if local_res != vp_res:
            diffs.append(
                f"{text!r} ({local_lang}/{vp_lang}): gen_kor_subtitle={local_res}, my_vp={vp_res}"
            )

    if not diffs:
        return CheckResult("[같음]", label)
    return CheckResult("[다름]", label, tuple(diffs))


def main() -> int:
    siblings_dir = find_siblings_dir(SCRIPT_DIR)
    if siblings_dir is None:
        print(f"[읽기 실패] 저장소 위치\n  git worktree list를 실행할 수 없습니다: {SCRIPT_DIR}")
        return 1
    my_vp = siblings_dir / "my_vp"
    my_splayer = siblings_dir / "my_splayer"

    results = [
        check_engine(my_vp, my_splayer),
        check_hooks_sibling(my_vp, my_splayer),
        check_hooks_local(my_vp, SCRIPT_DIR),
        check_models(my_vp, SCRIPT_DIR),
        check_needs_translation(my_vp, SCRIPT_DIR),
    ]

    for res in results:
        print(f"{res.status} {res.label}")
        for note in res.notes:
            print(f"  {note}")

    return 0 if all(res.status in OK_STATUSES for res in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
