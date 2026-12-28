"""Run via python3 -B -m unittest discover -s tools/deploy (no local runtime needed)."""

import errno
import io
import os
from pathlib import Path
import shutil
import stat
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

import bundle
import panel
import portable_runtime


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / '.tools').mkdir()

    def test_filter(self):
        for name in [bundle.IMAGE, bundle.DATA / 'lib/x86_64/libg.so', bundle.ART / 'report.json',
                     bundle.PORTABLE / 'bridge-build']:
            self.assertTrue(bundle.allowed(name))
        for name in [Path('.env'), Path('.tools/docker-local/config/config.json'),
                     bundle.DATA / 'lib/arm64-v8a/libg.so', bundle.ART / '.DS_Store',
                     bundle.ART.parent / 'compositions-190032019/user.json', bundle.PORTABLE / 'other']:
            self.assertFalse(bundle.allowed(name))

    def test_reject_unexpected_archive_entries(self):
        link = zipfile.ZipInfo(str(bundle.ART / 'link.json'))
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for path in ['../override', '/tmp/file', 'bad\\name', '.tools/docker-local/bin/docker',
                     str(bundle.ART / '../other.json'), link]:
            with self.subTest(path=path), io.BytesIO() as data:
                with zipfile.ZipFile(data, 'w') as z:
                    z.writestr(path, b'not a game file')
                with zipfile.ZipFile(data) as z, self.assertRaisesRegex(ValueError, 'Invalid entry'):
                    bundle.unpack(z, self.root, lambda x: None)

    def test_invalid_zip_never_published(self):
        with zipfile.ZipFile(self.root / bundle.NAME, 'w') as z:
            z.writestr(str(bundle.DATA / 'inputs.json'), b'{}')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            bundle.restore(self.root, lambda x: None, lambda x: None)
        self.assertFalse((self.root / bundle.DATA).exists())
        self.assertFalse(list((self.root / '.tools').iterdir()))
        with self.assertRaisesRegex(ValueError, 'already exists'):
            bundle.export_zip(self.root, lambda x: None, lambda x: None)

    def test_skip_existing_tree(self):
        (self.root / bundle.DATA).mkdir(parents=True)
        current = self.root / bundle.DATA / 'inputs.json'
        current.write_text('original')
        with zipfile.ZipFile(self.root / bundle.NAME, 'w') as z:
            for name in (bundle.DATA / 'inputs.json', bundle.ART / 'report.json', bundle.IMAGE,
                         bundle.PORTABLE / 'bridge-build'):
                z.writestr(str(name), b'new')
        with patch.object(bundle, 'validate'), patch.object(bundle, 'verify_portable'):
            bundle.restore(self.root, lambda x: None, lambda x: None)
        self.assertEqual(current.read_text(), 'original')
        self.assertEqual((self.root / bundle.IMAGE).read_text(), 'new')
        self.assertTrue(os.access(self.root / bundle.PORTABLE / 'bridge-build', os.X_OK))

    def test_finder_cleanup(self):
        cleanup = shutil.rmtree
        calls = []

        def race(path):
            calls.append(path)
            if len(calls) == 1:
                (path / '.DS_Store').touch()
                raise OSError(errno.ENOTEMPTY, 'Folder changed')
            cleanup(path)

        with patch.object(shutil, 'rmtree', race), bundle.staging(self.root) as tmp:
            self.assertTrue(tmp.exists())
        self.assertFalse(tmp.exists())

    def test_running_job_excludes_second_job(self):
        job = panel.Deployment()
        with patch.object(panel.threading.Thread, 'start'):
            self.assertTrue(job.start('deploy'))
            self.assertFalse(job.start('export'))
        self.assertEqual(job.mode, 'deploy')

    def test_error_then_retry(self):
        job = panel.Deployment()
        with patch.object(panel, 'LOGS', self.root), patch.object(panel.threading.Thread, 'start'), \
                patch.object(panel, 'PLANS', {'deploy': ['system']}), \
                patch.object(job, 'system', side_effect=[ValueError('test reason'), None]):
            job.start('deploy')
            job.run()
            failure = job.path
            self.assertEqual(job.status, 'failed')
            self.assertIn('test reason', failure.read_text())
            job.start('deploy')
            job.run()
            self.assertEqual(job.status, 'done')
            self.assertNotEqual(job.path, failure)
            self.assertTrue(failure.is_file())

    def test_portable_worker_and_library_must_match(self):
        folder = self.root / bundle.PORTABLE
        folder.mkdir(parents=True)
        for name in bundle.BINARIES:
            (folder / name).write_bytes(b'test')
        hashes = dict(bundle.BINARIES)
        with patch.object(portable_runtime, 'digest', side_effect=lambda path: hashes[path.name]):
            bundle.verify_portable(folder)
            for filename in ('libclash_sim.so', 'replay-worker'):
                hashes[filename] = portable_runtime.LEGACY_BINARIES[filename]
                with self.assertRaises(ValueError):
                    bundle.verify_portable(folder)
                hashes.update(bundle.BINARIES)
            hashes.update(portable_runtime.LEGACY_BINARIES)
            bundle.verify_portable(folder)

    def test_verified_bridges_only(self):
        folder = self.root / bundle.PORTABLE
        folder.mkdir(parents=True)
        for name in bundle.BINARIES:
            (folder / name).write_bytes(b'test')
        expected = dict(bundle.BINARIES)
        with patch.object(portable_runtime, 'digest', side_effect=lambda path: expected[path.name]):
            bundle.verify_portable(folder)
            expected.update(portable_runtime.LEGACY_BINARIES)
            expected['libclash_sim.so'] = portable_runtime.LEGACY_BRIDGE
            bundle.verify_portable(folder)
            expected['replay-worker'] = portable_runtime.LEGACY_BRIDGE
            with self.assertRaisesRegex(ValueError, 'replay-worker'):
                bundle.verify_portable(folder)
            expected.update(bundle.BINARIES)
            expected['libclash_sim.so'] = '0' * 64
            with self.assertRaisesRegex(ValueError, 'libclash_sim.so'):
                bundle.verify_portable(folder)

    def test_native_viewer_requires_links_replay_stage_and_hero_controls(self):
        health = b'{"build":190032019,"engine":"libg","live":true}'
        home = b'<html data-native-build="190032019" data-layout-links lang="zh-CN">'
        stage = b'<html data-replay-stage lang="zh-CN">'
        controls = b'export function portraitAction('
        for page, replay, module, valid in ((home, stage, controls, True), (home, home, controls, False),
                                            (home.replace(b'data-layout-links ', b''), stage, controls, False),
                                            (home, stage, b'', False)):
            with self.subTest(page=page, replay=replay), \
                    patch.object(panel.subprocess, 'check_output', side_effect=['123', 'n' + str(panel.ROOT)]), \
                    patch.object(panel, 'fetch', side_effect=[health, page, replay, module]):
                if valid:
                    self.assertTrue(panel.viewer_ready()['live'])
                else:
                    with self.assertRaisesRegex(ValueError, 'Outdated viewer'):
                        panel.viewer_ready()

    def test_foreign_viewer(self):
        with patch.object(panel.subprocess, 'check_output', side_effect=['123', 'n/another/project']), \
                self.assertRaisesRegex(ValueError, 'different checkout'):
            panel.viewer_ready()
