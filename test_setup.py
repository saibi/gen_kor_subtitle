"""setup.sh 자체 검증 (FSI). 임시 HOME과 가짜 명령으로 돌아 실제 설정, 도구, 모델을 건드리지 않는다."""

import contextlib
import hashlib
import io
import plistlib
import shlex
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import make_subtitle as ms
from install_quick_action import ACTIONS

ROOT = Path(__file__).resolve().parent
SETUP = ROOT / "setup.sh"
FILES = ("make_subtitle.py", "make_foreign_subtitle.py", "mixed_subtitle.py", "install_quick_action.py")
MARK = ".installed_by_setup"
MODELS = (ms.WHISPER_MODELS["large-v3-turbo"]["filename"], ms.VAD_MODEL["filename"])

BREW = r"""#!/bin/sh
echo "brew $*" >> "$FAKE/calls"
[ -z "$(cat)" ] || exit 97
[ ! -e "$FAKE/brew-fails" ] || exit 1
shift
for formula; do
  case $formula in ffmpeg) names="ffmpeg ffprobe" ;; whisper.cpp) names=whisper-cli ;; python) names=python3 ;; *) exit 97 ;; esac
  for name in $names; do
    [ -e "$FAKE/brew-skips-$name" ] || cp "$FAKE/tools/$name" "$(dirname "$0")/$name"
  done
done
"""
CURL = r"""#!/bin/sh
echo "curl $*" >> "$FAKE/calls"
case "$*" in
  *main.tar.gz) cat "$FAKE/tar" 2>/dev/null || exit 22 ;;
  *huggingface.co*) while [ "$1" != -o ]; do shift; done; echo broken > "$2" ;;
  *) exit 97 ;;
esac
"""


@unittest.skipUnless(sys.platform == "darwin", "macOS 전용")
class SetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.home, self.fake, root = base / "home dir", base / "fake", base / "root"
        self.bin = root / "opt/homebrew/bin"
        self.pbs = root / "System/Library/CoreServices/pbs"
        self.services = self.home / "Library/Services"
        self.copy = self.home / "Library/Application Support/gen_kor_subtitle"
        self.log = self.home / "Library/Logs/make_subtitle.log"
        self.models = self.home / ".cache/whisper-cpp/models"
        python = f'#!/bin/sh\nexec {shlex.quote(sys.executable)} "$@"\n'
        for folder in (self.fake / "tools", self.bin):
            for name, text in (("ffmpeg", "#!/bin/sh\n"), ("ffprobe", "#!/bin/sh\n"), ("whisper-cli", "#!/bin/sh\n"), ("python3", python)):
                self.tool(folder / name, text)
        self.tool(self.bin / "brew", BREW)
        self.tool(self.bin / "curl", CURL)
        self.tool(self.pbs, '#!/bin/sh\necho "pbs $*" >> "$FAKE/calls"\n')
        for name in MODELS:
            self.put(self.models / name, "x" * 2000)
        self.other = self.put(self.services / "다른 서비스.workflow/Contents/Info.plist")
        self.env = {"HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin", "LC_ALL": "en_US.UTF-8",
                    "FAKE": str(self.fake), "GKS_TEST_ROOT": str(root)}

    def put(self, path, text="x"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def tool(self, path, text):
        self.put(path, text).chmod(0o755)

    def archive(self, skip="", link="", extra=""):
        """GitHub의 main.tar.gz처럼 폴더 하나에 담는다"""
        with tarfile.open(self.fake / "tar", "w:gz") as tar:
            for name in FILES:
                info = tarfile.TarInfo(f"gen_kor_subtitle-main/{name}")
                data = (ROOT / name).read_bytes() + extra.encode()
                if name == link:
                    info.type, info.linkname, data = tarfile.SYMTYPE, "/etc/hosts", b""
                info.size = len(data)
                if name != skip:
                    tar.addfile(info, io.BytesIO(data))

    def calls(self, start=""):
        path = self.fake / "calls"
        return [c for c in (path.read_text().splitlines() if path.exists() else []) if c.startswith(start)]

    def run_setup(self, *args, code=0, pipe=False, script=SETUP):
        """pipe면 curl | bash -s처럼 스크립트를 stdin으로 넣는다"""
        command = ["/bin/bash", "-s", *args] if pipe else ["/bin/bash", str(script), *args]
        result = subprocess.run(command, env=self.env, cwd=self.home, input=SETUP.read_text("utf-8") if pipe else "",
                                text=True, encoding="utf-8", capture_output=True, timeout=60)
        output = result.stdout + result.stderr
        assert result.returncode == code, output
        assert "unbound variable" not in output, output
        assert not list(self.copy.parent.glob(self.copy.name + ".*")), "임시 폴더가 남음"
        assert self.other.exists()
        return output

    def menu_folder(self):
        """메뉴 2개에 기록된 스크립트 폴더. 메뉴가 없으면 None"""
        folders = set()
        for name, script in ACTIONS.items():
            path = self.services / f"{name}.workflow/Contents/document.wflow"
            if not path.exists():
                folders.add(None)
                continue
            command = plistlib.loads(path.read_bytes())["actions"][0]["action"]["ActionParameters"]["COMMAND_STRING"]
            line = next(line for line in command.splitlines() if script in line)
            folders.add(Path(next(w for w in shlex.split(line.replace(";", " ")) if w.endswith(script))).parent)
        assert len(folders) == 1, folders
        return folders.pop()

    def test_syntax_and_usage(self):
        assert subprocess.run(["/bin/bash", "-n", str(SETUP)]).returncode == 0
        for args in ((), ("remove",), ("install", "now")):
            assert "사용법" in self.run_setup(*args, code=2)
        assert self.menu_folder() is None

    def test_clone_install_and_uninstall(self):
        self.put(self.copy / MARK)  # 전에 한 줄로 설치한 복사본
        for _ in range(2):
            self.run_setup("install")
            assert self.menu_folder() == ROOT
            assert not self.copy.exists()
        assert not self.calls("brew") and not self.calls("curl")

        self.put(self.log)
        for _ in range(2):
            self.run_setup("uninstall")
            assert self.menu_folder() is None  # 이름이 ACTIONS와 다르면 여기서 걸린다
            assert not self.log.exists()
        assert self.calls("pbs") == ["pbs -update"] * 2
        assert all((self.models / name).exists() for name in MODELS)

    def test_uninstall_without_tools(self):
        self.run_setup("install")
        for path in self.bin.iterdir():
            path.unlink()
        self.run_setup("uninstall")
        assert self.menu_folder() is None

    def test_pipe_install_update_and_uninstall(self):
        self.archive()
        self.run_setup("install", pipe=True)
        assert self.menu_folder() == self.copy
        assert sorted(p.name for p in self.copy.iterdir()) == sorted((*FILES, MARK))
        self.archive(extra="# new\n")
        self.run_setup("install", pipe=True)
        assert (self.copy / "make_subtitle.py").read_text("utf-8").endswith("# new\n")
        self.run_setup("uninstall", pipe=True)
        assert self.menu_folder() is None and not self.copy.exists()

    def test_failed_download_keeps_previous_install(self):
        self.archive()
        self.run_setup("install", pipe=True)
        before = {p.name: p.read_bytes() for p in self.copy.iterdir()}
        broken = ({"skip": "mixed_subtitle.py"}, {"link": "make_subtitle.py"}, None)
        for options in broken:
            if options is None:
                (self.fake / "tar").unlink()
            else:
                self.archive(extra="# new\n", **options)
            assert "오류: " in self.run_setup("install", pipe=True, code=1)
            assert {p.name: p.read_bytes() for p in self.copy.iterdir()} == before
            assert self.menu_folder() == self.copy

    def test_failed_model_does_not_register(self):
        self.archive()
        (self.models / MODELS[0]).unlink()
        output = self.run_setup("install", pipe=True, code=1)
        assert "SHA-256" in output and "다시 실행" in output
        assert self.menu_folder() is None and not self.copy.exists()
        assert sorted(p.name for p in self.models.iterdir()) == [MODELS[1]]

    def test_shared_tmp_model_is_verified(self):
        """누구나 쓸 수 있는 /tmp의 모델은 SHA-256이 맞을 때만 가져온다"""
        name, shared = MODELS[1], self.home / "tmp models"
        self.put(shared / name, "y" * 2000)
        with patch.object(ms, "TMP_MODELS", shared), patch.object(Path, "home", return_value=self.home), \
             contextlib.redirect_stdout(io.StringIO()):
            (self.models / name).unlink()
            assert ms.resolve_model_dir(None) == self.models
            assert [p.name for p in self.models.iterdir()] == [MODELS[0]]
            with patch.dict(ms.MODEL_SHA256, {name: hashlib.sha256(b"y" * 2000).hexdigest()}):
                ms.resolve_model_dir(None)
            assert (self.models / name).read_text() == "y" * 2000

    def test_setup_alone_downloads(self):
        """setup.sh 파일 하나만 받아 실행하면 옆에 스크립트가 없으므로 한 줄 설치와 같다"""
        self.archive()
        alone = self.put(self.home / "Downloads/setup.sh", SETUP.read_text("utf-8"))
        self.run_setup("install", script=alone)
        assert self.menu_folder() == self.copy

    def test_users_own_folder_is_kept(self):
        """복사본 자리에 사용자가 직접 둔 폴더는 (setup.sh가 없던 때의 clone도) 지우지 않는다"""
        mine = self.put(self.copy / "make_subtitle.py")
        assert "만들지 않은 폴더" in self.run_setup("install", pipe=True, code=1)
        self.run_setup("install")
        assert "남겨 두었습니다: " in self.run_setup("uninstall")
        assert mine.read_text() == "x"
        for name in (*FILES, "setup.sh"):
            self.put(self.copy / name, (ROOT / name).read_text("utf-8"))
        self.run_setup("install", script=self.copy / "setup.sh")
        assert self.menu_folder() == self.copy
        self.run_setup("uninstall")
        assert (self.copy / "setup.sh").exists() and self.menu_folder() is None

    def test_failed_swap_restores_previous_install(self):
        self.archive()
        self.run_setup("install", pipe=True)
        before = {p.name: p.read_bytes() for p in self.copy.iterdir()}
        self.archive(extra="# new\n")
        # 새 복사본을 옮기다 실패, 메뉴를 등록하다 실패
        self.tool(self.bin / "mv", '#!/bin/sh\ncase "$1" in */new) exit 7 ;; esac\nexec /bin/mv "$@"\n')
        output = self.run_setup("install", pipe=True, code=1)
        assert "오류: 파일 작업에 실패했습니다" in output, output
        assert {p.name: p.read_bytes() for p in self.copy.iterdir()} == before
        (self.bin / "mv").unlink()
        self.services.chmod(0o500)
        self.addCleanup(self.services.chmod, 0o700)
        output = self.run_setup("install", pipe=True, code=1)
        assert "메뉴를 등록하지 못했습니다" in output and "파일 작업" not in output, output
        assert {p.name: p.read_bytes() for p in self.copy.iterdir()} == before

    def test_current_folder_is_not_imported(self):
        """실행한 폴더의 json.py 같은 파일을 모듈로 읽지 않는다"""
        self.put(self.home / "json.py", "raise SystemExit('planted')")
        self.run_setup("install")

    def test_missing_tools(self):
        for name in ("ffmpeg", "whisper-cli", "python3"):
            (self.bin / name).unlink()
        self.run_setup("install")
        assert self.calls("brew") == ["brew install ffmpeg whisper.cpp python"]
        assert self.menu_folder() == ROOT
        (self.bin / "ffprobe").unlink()  # 외국영화 메뉴가 쓴다
        self.run_setup("install")
        assert self.calls("brew")[1:] == ["brew install ffmpeg"]

    def test_terminal_only_tool_is_missing(self):
        """터미널의 PATH에만 있는 도구는 Finder에서 찾지 못하므로 없는 것으로 본다"""
        (self.bin / "whisper-cli").rename(self.fake / "whisper-cli")
        self.env["PATH"] = f"{self.fake}:{self.env['PATH']}"
        self.run_setup("install")
        assert self.calls("brew") == ["brew install whisper.cpp"]

    def test_old_python(self):
        self.tool(self.bin / "python3", "#!/bin/sh\nexit 1\n")
        self.run_setup("install")
        assert self.calls("brew") == ["brew install python"]

    def test_tool_failures(self):
        (self.bin / "ffmpeg").unlink()
        self.put(self.fake / "brew-skips-ffmpeg")
        assert "없거나 버전이 낮습니다: ffmpeg" in self.run_setup("install", code=1)
        self.put(self.fake / "brew-fails")
        assert "도구를 설치하지 못했습니다" in self.run_setup("install", code=1)
        (self.bin / "brew").unlink()
        assert "https://brew.sh" in self.run_setup("install", code=1)
        assert self.menu_folder() is None

    def test_linux(self):
        self.tool(self.bin / "uname", "#!/bin/sh\necho Linux\n")
        assert "README_LINUX.md" in self.run_setup("install", code=1)
        assert self.menu_folder() is None


if __name__ == "__main__":
    unittest.main()
