"""Exercise the legacy elevation boundary without granting device permissions."""
import hashlib
import importlib.util
import os
from pathlib import Path
import platform
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('input_setup_installer', ROOT / 'dist/linux/install.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


@unittest.skipUnless(platform.system() == 'Linux', 'Linux legacy installer boundary')
class InputSetupBoundaryTests(unittest.TestCase):
    def test_modified_helper_is_rejected_before_authentication(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            helper = root / 'dist/linux/setup-input.sh'
            helper.parent.mkdir(parents=True)
            helper.write_text('echo unexpected\n')
            with patch.object(installer, 'input_access', return_value=False), \
                 patch.object(installer, 'run') as run:
                with self.assertRaisesRegex(RuntimeError, 'checksum mismatch'):
                    installer.configure_input(root)
                run.assert_not_called()

    def test_checkout_swap_during_authentication_cannot_change_payload(self):
        original = (ROOT / 'dist/linux/setup-input.sh').read_bytes()
        for terminal, elevation in [(True, '/usr/bin/sudo'), (False, '/usr/bin/pkexec')]:
            with self.subTest(terminal=terminal), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                helper = root / 'dist/linux/setup-input.sh'
                helper.parent.mkdir(parents=True)
                helper.write_bytes(original)

                def authenticate(*args, **kwargs):
                    # Simulate replacement while the authentication prompt is up.
                    helper.unlink()
                    helper.symlink_to(root / 'replacement')
                    (root / 'replacement').write_text('echo attacker-controlled\n')
                    self.assertEqual(args[:4], (elevation, '/usr/bin/python3', '-I', '-c'))
                    self.assertEqual(args[4], installer.INPUT_SETUP_RUNNER)
                    self.assertEqual(bytes.fromhex(args[5]), original)
                    self.assertEqual(kwargs['cwd'], '/')
                    self.assertNotIn(str(helper), args)

                with patch.object(installer, 'input_access', side_effect=[False, True]), \
                     patch.object(installer.sys.stdin, 'isatty', return_value=terminal), \
                     patch.object(installer.sys.stdout, 'isatty', return_value=terminal), \
                     patch.object(installer.shutil, 'which', return_value=elevation), \
                     patch.object(installer, 'run', side_effect=authenticate) as run:
                    installer.configure_input(root)
                    run.assert_called_once()

    def test_privileged_runner_rejects_modified_payload(self):
        # Run the actual verifier unprivileged; malicious code must never execute.
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / 'executed'
            payload = ('touch ' + str(marker)).encode().hex()
            result = subprocess.run(['/usr/bin/python3', '-I', '-c',
                                     installer.INPUT_SETUP_RUNNER, payload],
                                    capture_output=True, text=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('checksum mismatch', result.stderr)
            self.assertFalse(marker.exists())

    def test_verified_bytes_execute_without_inherited_shell_startup(self):
        # Substitute a harmless reviewed fixture; never execute the real helper.
        source = b'printf "%s|%s" "$PATH" "${ACCENT_UNTRUSTED-unset}"'
        runner = installer.INPUT_SETUP_RUNNER.replace(
            installer.INPUT_SETUP_SHA256, hashlib.sha256(source).hexdigest())
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / 'startup-ran'
            startup = Path(directory) / 'startup.sh'
            startup.write_text('touch ' + str(marker))
            environment = dict(os.environ, BASH_ENV=str(startup), ENV=str(startup),
                               ACCENT_UNTRUSTED='inherited', PYTHONPATH=directory)
            result = subprocess.run(['/usr/bin/python3', '-I', '-c', runner, source.hex()],
                                    env=environment, cwd=directory, check=True,
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.stdout, '/usr/bin:/bin|unset')
            self.assertFalse(marker.exists())

    def test_authentication_failure_propagates(self):
        with patch.object(installer, 'input_access', return_value=False), \
             patch.object(installer.shutil, 'which', return_value='/usr/bin/pkexec'), \
             patch.object(installer, 'run', side_effect=subprocess.CalledProcessError(126, 'pkexec')):
            with self.assertRaises(subprocess.CalledProcessError):
                installer.configure_input(ROOT)


if __name__ == '__main__':
    unittest.main()
