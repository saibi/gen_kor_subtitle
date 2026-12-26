"""check_common.py 검증 (임시 git 저장소 세 개로 하위 프로세스 실행)."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SRC_SCRIPT = Path(__file__).resolve().parent / "check_common.py"
HOOK_FILES = ("check-secrets", "pre-commit", "pre-push", "test.sh")

LOCAL_MIXED_SUBTITLE = """\
import re


def needs_translation(text: str, language: str) -> bool:
    if re.search(r"[\\u3041-\\u30fa\\u0400-\\u052f\\u0600-\\u06ff\\u0e00-\\u0e7f]|[\\u3400-\\u9fff]{4,}", text):
        return True
    latin = re.findall(r"[^\\W\\d_]+", text)
    words = [word for word in latin if re.search(r"[a-zA-Z]", word)]
    if not re.search(r"[가-힣]", text):
        if language != "ko":
            return any(c.isalpha() for c in text)
        return bool(words) and not (len(words) == 1 and words[0].isupper())
    return sum(word.islower() for word in words) >= 2
"""

VP_ENGINE_V1 = """\
import re


def needs_translation(text: str, language: str) -> bool:
    if re.search(r"[\\u3041-\\u30fa\\u0400-\\u052f\\u0600-\\u06ff\\u0e00-\\u0e7f]|[\\u3400-\\u9fff]{4,}", text):
        return True
    latin = re.findall(r"[^\\W\\d_]+", text)
    words = [word for word in latin if re.search(r"[a-zA-Z]", word)]
    if not re.search(r"[가-힣]", text):
        if language != "korean":
            return any(c.isalpha() for c in text)
        return bool(words) and not (len(words) == 1 and words[0].isupper())
    return sum(word.islower() for word in words) >= 2
"""

VP_ENGINE_V2 = VP_ENGINE_V1 + "\n# updated in origin\n"

VP_ENGINE_MODIFIED_COPY = VP_ENGINE_V1 + "\n# edited in copy\n"

VP_ENGINE_BAD_TRANSLATION = """\
def needs_translation(text: str, language: str) -> bool:
    return False
"""

MODELS = {
    "ggml-large-v3-turbo.bin": "1" * 64,
    "ggml-small.bin": "2" * 64,
    "ggml-silero-v6.2.0.bin": "3" * 64,
    "gemma-4-E4B-it-Q4_0.gguf": "4" * 64,
    "gemma-4-E2B-it-Q4_0.gguf": "5" * 64,
}


def setup_sh_content(models: dict[str, str]) -> str:
    lines = ["#!/usr/bin/env bash", "set -euo pipefail", "# model table"]
    for idx, (name, sha) in enumerate(models.items(), start=1):
        lines.append(f"{name} {idx * 1000} {sha} org/repo")
    return "\n".join(lines) + "\n"


def local_model_table_content(models: dict[str, str]) -> str:
    entries = ",\n".join(f"    '{name}': '{sha}'" for name, sha in models.items())
    return f"MODEL_SHA256 = {{\n{entries},\n}}\n"


def git(repo: Path, *args: str) -> str:
    res = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "core.hooksPath=/dev/null",
            *args,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def init_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-b", "main")


def write_file(path: Path, content: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755 if executable else 0o644)


def commit_all(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-m", message)
    return git(repo, "rev-parse", "--short=7", "HEAD")


class CheckCommonTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.vp = self.base / "my_vp"
        self.splayer = self.base / "my_splayer"
        self.gen = self.base / "gen_kor_subtitle"

        init_repo(self.vp)
        init_repo(self.splayer)
        init_repo(self.gen)

        # my_vp
        write_file(self.vp / "ras.iinaplugin" / "engine.py", VP_ENGINE_V1)
        for name in HOOK_FILES:
            write_file(self.vp / ".githooks" / name, f"#!/bin/sh\necho {name}\n", executable=True)
        write_file(self.vp / "setup.sh", setup_sh_content(MODELS), executable=True)
        self.vp_commit_v1 = commit_all(self.vp, "init my_vp")

        # my_splayer
        write_file(self.splayer / "engine" / "ras_engine.py", VP_ENGINE_V1)
        write_file(
            self.splayer / "AGENTS.md",
            f"# AGENTS\n엔진은 my_vp 커밋 `{self.vp_commit_v1}`에서 복사했습니다.\n",
        )
        for name in HOOK_FILES:
            write_file(self.splayer / ".githooks" / name, f"#!/bin/sh\necho {name}\n", executable=True)
        commit_all(self.splayer, "init my_splayer")

        # gen_kor_subtitle (이 저장소에만 있는 추가 모델 포함)
        local_models = {**MODELS, "ggml-base.bin": "6" * 64}
        shutil.copy2(SRC_SCRIPT, self.gen / "check_common.py")
        write_file(self.gen / "mixed_subtitle.py", LOCAL_MIXED_SUBTITLE)
        write_file(self.gen / "make_subtitle.py", local_model_table_content(local_models))
        write_file(self.gen / "make_subtitle_linux.py", "# linux script\n")
        for name in HOOK_FILES:
            write_file(self.gen / ".githooks" / name, f"#!/bin/sh\necho {name}\n", executable=True)
        commit_all(self.gen, "init gen_kor_subtitle")

    def tearDown(self):
        self.tmp.cleanup()

    def run_check(self, script_dir: Path | None = None) -> subprocess.CompletedProcess[str]:
        target = (script_dir or self.gen) / "check_common.py"
        return subprocess.run(
            [sys.executable, str(target)],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_all_match_and_ignores_sibling_working_tree(self):
        # 형제 저장소의 워킹 트리 수정은 커밋 전이므로 결과에 영향을 주지 않는다.
        write_file(self.vp / "ras.iinaplugin" / "engine.py", VP_ENGINE_V2)
        write_file(self.vp / "setup.sh", "# broken working tree\n")

        res = self.run_check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        lines = res.stdout.splitlines()
        self.assertEqual(len(lines), 5)
        self.assertTrue(all(line.startswith("[같음] ") for line in lines), res.stdout)

    def test_engine_origin_ahead(self):
        write_file(self.vp / "ras.iinaplugin" / "engine.py", VP_ENGINE_V2)
        new_commit = commit_all(self.vp, "update engine")

        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[원본이 앞섬] 엔진", res.stdout)
        self.assertIn(new_commit, res.stdout)
        # 안내한 명령을 그대로 실행하면 작업 폴더의 수정이 아니라 main의 엔진이 복사된다
        write_file(self.vp / "ras.iinaplugin" / "engine.py", "# work in progress\n")
        command = next(line for line in res.stdout.splitlines() if line.startswith("  복사 명령: "))
        command = command.split(": ", 1)[1]
        copy = self.splayer / "engine" / "ras_engine.py"
        write_file(copy, "# uncommitted\n")  # 커밋하지 않은 수정은 덮어쓰지 않는다
        self.assertNotEqual(subprocess.run(command, shell=True).returncode, 0)
        self.assertEqual(copy.read_text(encoding="utf-8"), "# uncommitted\n")
        write_file(copy, VP_ENGINE_V1)
        subprocess.run(command, shell=True, check=True)
        self.assertEqual(copy.read_text(encoding="utf-8"), VP_ENGINE_V2)

    def test_engine_copy_modified(self):
        write_file(self.splayer / "engine" / "ras_engine.py", VP_ENGINE_MODIFIED_COPY)
        commit_all(self.splayer, "edit copy")

        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[복사본이 수정됨] 엔진", res.stdout)
        self.assertIn("원본", res.stdout)

    def test_engine_same_as_origin_but_stale_recorded_commit(self):
        write_file(self.vp / "ras.iinaplugin" / "engine.py", VP_ENGINE_V2)
        new_commit = commit_all(self.vp, "update engine")
        write_file(self.splayer / "engine" / "ras_engine.py", VP_ENGINE_V2)
        commit_all(self.splayer, "copy engine without updating AGENTS.md")

        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[다름] 엔진", res.stdout)
        self.assertIn(new_commit, res.stdout)
        self.assertIn("적힌 커밋", res.stdout)

    def test_engine_read_failures(self):
        # 1) 적힌 커밋이 없음
        write_file(self.splayer / "AGENTS.md", "# AGENTS\n커밋 정보 없음\n")
        commit_all(self.splayer, "remove commit")
        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[읽기 실패] 엔진", res.stdout)

        # 2) 적힌 커밋이 두 개
        write_file(
            self.splayer / "AGENTS.md",
            f"커밋 `{self.vp_commit_v1}` 그리고 커밋 `abcdef1`\n",
        )
        commit_all(self.splayer, "two commits")
        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[읽기 실패] 엔진", res.stdout)

        # 3) 존재하지 않는 커밋
        write_file(self.splayer / "AGENTS.md", "커밋 `deadbeef1234`\n")
        commit_all(self.splayer, "unknown commit")
        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[읽기 실패] 엔진", res.stdout)

    def test_hooks_permission_content_and_missing(self):
        # 1) 로컬 훅: 내용은 같고 실행 권한만 다름
        (self.gen / ".githooks" / "pre-commit").chmod(0o644)
        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[다름] 훅 (my_vp -> gen_kor_subtitle)", res.stdout)
        self.assertIn("pre-commit", res.stdout)
        self.assertIn("실행 권한", res.stdout)
        (self.gen / ".githooks" / "pre-commit").chmod(0o755)

        # 2) 형제 저장소 훅: 내용은 같고 git 모드만 100644로 다름
        (self.splayer / ".githooks" / "pre-push").chmod(0o644)
        commit_all(self.splayer, "drop exec bit on pre-push")
        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[다름] 훅 (my_vp -> my_splayer)", res.stdout)
        self.assertIn("pre-push", res.stdout)
        self.assertIn("실행 권한", res.stdout)
        (self.splayer / ".githooks" / "pre-push").chmod(0o755)
        commit_all(self.splayer, "restore exec bit on pre-push")

        # 3) 로컬 훅 파일이 없음
        (self.gen / ".githooks" / "test.sh").unlink()
        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[다름] 훅 (my_vp -> gen_kor_subtitle)", res.stdout)
        self.assertIn("test.sh", res.stdout)
        self.assertIn("복사본 없음", res.stdout)

    def test_models_renamed_missing_mismatch_and_read_failure(self):
        # 1) 모델 하나 이름이 바뀜 (원본 이름이 로컬에 없음)
        renamed = {k: v for k, v in MODELS.items() if k != "ggml-small.bin"}
        renamed["ggml-small-renamed.bin"] = MODELS["ggml-small.bin"]
        write_file(self.gen / "make_subtitle.py", local_model_table_content(renamed))
        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[다름] 모델", res.stdout)
        self.assertIn("ggml-small.bin", res.stdout)
        self.assertIn("복사본 없음", res.stdout)

        # 2) 모델 해시 값이 다름
        changed = {**MODELS, "ggml-small.bin": "9" * 64}
        write_file(self.gen / "make_subtitle.py", local_model_table_content(changed))
        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[다름] 모델", res.stdout)
        self.assertIn("ggml-small.bin", res.stdout)
        self.assertIn("9" * 64, res.stdout)

        # 주석 처리한 모델은 없는 것으로 본다
        table = local_model_table_content(MODELS).replace("    'ggml-small.bin'", "    # 'ggml-small.bin'")
        write_file(self.gen / "make_subtitle.py", table)
        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("ggml-small.bin: 원본", res.stdout)

        # 3) setup.sh에서 한 줄도 찾지 못하면 읽기 실패
        write_file(self.gen / "make_subtitle.py", local_model_table_content(MODELS))
        write_file(self.vp / "setup.sh", "#!/usr/bin/env bash\necho no models\n", executable=True)
        commit_all(self.vp, "empty setup.sh")
        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[읽기 실패] 모델", res.stdout)

    def test_needs_translation_mismatch(self):
        write_file(self.vp / "ras.iinaplugin" / "engine.py", VP_ENGINE_BAD_TRANSLATION)
        new_commit = commit_all(self.vp, "break needs_translation")
        write_file(self.splayer / "engine" / "ras_engine.py", VP_ENGINE_BAD_TRANSLATION)
        write_file(self.splayer / "AGENTS.md", f"커밋 `{new_commit}`\n")
        commit_all(self.splayer, "sync broken engine")

        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[다름] 번역 대상 판정", res.stdout)
        self.assertIn("gen_kor_subtitle=True, my_vp=False", res.stdout)

    def test_missing_sibling_repos_skip_with_exit_zero(self):
        shutil.rmtree(self.vp)
        shutil.rmtree(self.splayer)

        res = self.run_check()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        lines = res.stdout.splitlines()
        status_lines = [line for line in lines if not line.startswith("  ")]
        self.assertEqual(len(status_lines), 5)
        self.assertTrue(all(line.startswith("[건너뜀] ") for line in status_lines), res.stdout)
        self.assertIn("my_vp", res.stdout)
        self.assertIn("my_splayer", res.stdout)

    def test_broken_git_is_not_a_missing_sibling(self):
        shutil.rmtree(self.gen / ".git")
        res = self.run_check()
        self.assertEqual(res.returncode, 1)
        self.assertIn("[읽기 실패] 저장소 위치", res.stdout)

    def test_new_commit_is_readable_with_short_abbrev(self):
        write_file(self.vp / "ras.iinaplugin" / "engine.py", VP_ENGINE_V2)
        new_commit = commit_all(self.vp, "update engine")
        git(self.vp, "config", "core.abbrev", "4")
        self.assertIn(f"새 커밋: {new_commit} ", self.run_check().stdout)

    def test_run_inside_worktree(self):
        wt = self.gen / ".worktree" / "WT1"
        git(self.gen, "worktree", "add", "-b", "WT1", str(wt), "main")

        # 워크트리 안에서도 루트 상위 폴더의 형제 저장소를 찾아 모두 [같음]
        res = self.run_check(wt)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertTrue(
            all(line.startswith("[같음] ") for line in res.stdout.splitlines()),
            res.stdout,
        )

        # 워크트리의 로컬 파일을 바꾸면 메인과 무관하게 워크트리 기준으로 감지한다.
        (wt / ".githooks" / "check-secrets").write_text("#!/bin/sh\necho changed\n", encoding="utf-8")
        res = self.run_check(wt)
        self.assertEqual(res.returncode, 1)
        self.assertIn("[다름] 훅 (my_vp -> gen_kor_subtitle)", res.stdout)
        self.assertIn("check-secrets", res.stdout)

        # 메인 루트에서 실행하면 여전히 [같음]
        res_main = self.run_check(self.gen)
        self.assertEqual(res_main.returncode, 0, res_main.stdout + res_main.stderr)


if __name__ == "__main__":
    unittest.main()
