"""Run with python3 -m unittest -v. No models or internet needed."""
import contextlib
import io
import json
import os
import shutil
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

import make_subtitle_linux as app


@contextlib.contextmanager
def fake_curl(tmp):
    """curl 대신 <tmp>/source를 -o 경로로 복사한다. 원본이 없으면 다운로드 실패가 된다."""
    curl = Path(tmp) / 'bin/curl'
    curl.parent.mkdir()
    curl.write_text(f'#!/bin/sh\nwhile [ "$1" != -o ]; do shift; done\ncp "{tmp}/source" "$2" 2>/dev/null\n')
    curl.chmod(0o755)
    with patch.dict(os.environ, {'PATH': f"{curl.parent}{os.pathsep}{os.environ['PATH']}"}):
        yield Path(tmp) / 'source'


class SubtitleTests(unittest.TestCase):
    def args(self, *options):
        with patch.object(sys, 'argv', ['make_subtitle_linux.py', 'input.wav', *options]):
            args = app.parse_args()
        args.formats = args.formats.split(',')
        return args

    def test_platform_defaults_and_shared_functions(self):
        import make_subtitle as mac
        args = self.args()
        assert args.model == 'small-q5_1'
        assert args.threads == min(2, os.cpu_count() or 2)
        assert app.postprocess_and_convert is mac.postprocess_and_convert
        assert 'small-q5_1' not in mac.WHISPER_MODELS
        with patch.object(sys, 'argv', ['make_subtitle.py', 'input.mp4']):
            assert mac.parse_args().model == 'large-v3-turbo'

    def test_cpu_and_output_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefix = root / '한글 파일'
            vad = root / 'vad.bin'
            vad.touch()
            def run(cmd, **kwargs):
                assert '-ng' in cmd
                assert cmd[cmd.index('-t') + 1] == '2'
                assert cmd[cmd.index('-of') + 1] == str(prefix)
                assert '--vad' in cmd and '-ovtt' in cmd
                Path(str(prefix) + '.srt').write_text('')
            with patch.object(app.subprocess, 'run', side_effect=run):
                app.run_whisper(root / 'audio.wav', prefix, root / 'model.bin', vad,
                                'ko', 2, ['srt', 'vtt'])

    def test_verified_download_and_corrupt_cache(self):
        with tempfile.TemporaryDirectory() as tmp, fake_curl(tmp) as source:
            path = Path(tmp) / 'model.bin'
            source.write_bytes(b'verified-model')
            with patch.dict(app.MODEL_SHA256, {path.name: hashlib.sha256(b'verified-model').hexdigest()}):
                path.write_bytes(b'corrupted cache')
                app.ensure_file_downloaded(path, 'unused', 'model')
                assert path.read_bytes() == b'verified-model'
                # 받기에 실패하거나 받은 파일이 다르면 있던 파일을 바꾸지 않는다
                path.write_bytes(b'original-corrupt')
                for bad in (None, b'corrupt download'):
                    source.unlink() if bad is None else source.write_bytes(bad)
                    with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                        app.ensure_file_downloaded(path, 'unused', 'model')
                    assert path.read_bytes() == b'original-corrupt'
                assert not list(Path(tmp).glob('model-download-*'))

    def test_shared_download_checks_new_files_only(self):
        import make_subtitle as mac
        with tempfile.TemporaryDirectory() as tmp, fake_curl(tmp) as source, \
             contextlib.redirect_stderr(io.StringIO()) as errors:
            path = Path(tmp) / 'model.bin'
            source.write_bytes(b'good' * 1000)
            with patch.dict(mac.MODEL_SHA256, {path.name: '0' * 64}):
                with self.assertRaises(SystemExit):
                    mac.ensure_file_downloaded(path, 'unused', 'model')
                assert not path.exists() and 'SHA-256' in errors.getvalue()
                path.write_bytes(b'x' * 2000)  # macOS는 이미 있는 파일을 그대로 쓴다
                assert mac.ensure_file_downloaded(path, 'unused', 'model').read_bytes() == b'x' * 2000
            with self.assertRaises(SystemExit):  # 표에 없는 모델은 받지 않는다
                mac.ensure_file_downloaded(Path(tmp) / 'unknown.bin', 'unused', 'model')
            assert sorted(p.name for p in Path(tmp).iterdir()) == ['bin', 'model.bin', 'source']

    def test_concurrent_downloads_do_not_collide(self):
        # 첫 실행이 일부를 받은 상태에서 두 번째 실행이 같은 모델을 끝까지 받는다.
        # 첫 실행이 성공하든 실패하든 정상 파일이 남아야 한다
        import make_subtitle as mac
        with tempfile.TemporaryDirectory() as tmp, fake_curl(tmp) as source:
            path = Path(tmp) / 'model.bin'
            source.write_bytes(b'model' * 1000)
            real_run = subprocess.run
            def run(cmd, **kwargs):
                target = Path(cmd[cmd.index('-o') + 1])
                targets.append(target)
                if len(targets) > 1:
                    return real_run(cmd, **kwargs)
                target.write_bytes(b'partial')
                mac.download_model(path, 'unused', 'model')
                assert target.read_bytes() == b'partial' and targets[1] != target
                return real_run(cmd, **kwargs) if first_succeeds else subprocess.CompletedProcess(cmd, 1)
            with patch.dict(mac.MODEL_SHA256, {path.name: hashlib.sha256(b'model' * 1000).hexdigest()}), \
                 patch.object(mac.subprocess, 'run', side_effect=run), \
                 contextlib.redirect_stderr(io.StringIO()):
                for first_succeeds in (True, False):
                    path.unlink(missing_ok=True)
                    targets = []
                    with contextlib.nullcontext() if first_succeeds else self.assertRaises(SystemExit):
                        mac.download_model(path, 'unused', 'model')
                    assert path.read_bytes() == b'model' * 1000
            assert not list(Path(tmp).glob('model-download-*'))

    def test_every_downloadable_model_has_a_hash(self):
        import make_foreign_subtitle as foreign
        models = [*app.WHISPER_MODELS.values(), app.VAD_MODEL,
                  foreign.pick_local_model(0), foreign.pick_local_model(1 << 40)]
        for model in models:
            assert len(app.MODEL_SHA256[model['filename']]) == 64
            assert model['url'].endswith('/' + model['filename'])

    def test_batch_continues_after_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            videos = [Path(tmp) / f'{name}.mp4' for name in ('first', 'second')]
            for video in videos:
                video.touch()
            argv = ['make_subtitle_linux.py', *map(str, videos), '--no-vad']
            with patch.object(sys, 'argv', argv), patch.object(app, 'ensure_dependencies'), \
                 patch.object(app, 'resolve_model_dir', return_value=Path(tmp)), \
                 patch.object(app, 'ensure_file_downloaded', return_value=Path(tmp)/'model'), \
                 patch.object(app, 'process_video', side_effect=[ValueError('bad audio'), None]) as process:
                with self.assertRaises(SystemExit) as result:
                    app.main()
                assert result.exception.code == 1
                assert process.call_count == 2

    def test_rejects_batch_output_collision_before_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            videos = [root / folder / 'same.mp4' for folder in ('a', 'b')]
            for video in videos:
                video.parent.mkdir()
                video.touch()
            argv = ['make_subtitle_linux.py', *map(str, videos), '-o', str(root/'out')]
            with patch.object(sys, 'argv', argv), patch.object(app, 'ensure_dependencies') as deps:
                with self.assertRaises(SystemExit) as result:
                    app.main()
                assert result.exception.code == 1
                deps.assert_not_called()

    def test_invalid_arguments(self):
        for options in [('--duration', '0'), ('--start', 'nan'), ('-t', '0'), ('-f', 'foo')]:
            with self.subTest(options=options), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    self.args(*options)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is required for audio integration test")
    def test_extract_segment_and_preserve_source(self):
        # Real ffmpeg extraction verifies seeking, duration, and original WAV safety.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'input.wav'
            with wave.open(str(source), 'wb') as audio:
                audio.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
                audio.writeframes(b'\0\0' * 16000 * 3)
            original = source.read_bytes()
            args = self.args('--start', '1', '--duration', '5', '-o', tmp)

            def fake_whisper(**kwargs):
                output = Path(str(kwargs['output_prefix']) + '.srt')
                output.write_text('1\n00:00:00,000 --> 00:00:01,000\n안녕하세요.\n', encoding='utf-8')
                return output

            with patch.object(app, 'run_whisper', side_effect=fake_whisper):
                app.process_video(source, args, root / 'model.bin', None)
            self.assertEqual(source.read_bytes(), original)
            metrics = json.loads(next(root.glob('*.benchmark.json')).read_text())
            self.assertAlmostEqual(metrics['audio_seconds'], 2, places=1)
            self.assertIn('안녕하세요.', next(root.glob('*.smi')).read_text())
            self.assertEqual(list(root.glob('subtitle-*')), [])

    def test_failure_cleans_temporary_audio_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'input.wav'
            source.write_bytes(b'original audio')
            args = self.args('-o', tmp)
            def fail_extract(video, wav, **kwargs):
                wav.write_bytes(b'partial data')
                raise subprocess.CalledProcessError(1, 'ffmpeg')
            with patch.object(app, 'extract_audio', side_effect=fail_extract):
                with self.assertRaises(subprocess.CalledProcessError):
                    app.process_video(source, args, root / 'model.bin', None)
            self.assertEqual(source.read_bytes(), b'original audio')
            self.assertEqual(list(root.glob('subtitle-*')), [])


if __name__ == '__main__':
    unittest.main()
