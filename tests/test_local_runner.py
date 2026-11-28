# -*- coding: utf-8 -*-
"""tools/local/run.py 的纯函数测试。

这些测试不导入 Flask / Selenium，也不启动浏览器或服务，因此在只装了
标准库的机器上也能运行：

    python3 -m unittest tests.test_local_runner -v
"""

import argparse
import contextlib
import io
import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.local import run


class PythonVersionTests(unittest.TestCase):
    def test_supported_versions(self):
        for version in ((3, 8, 0), (3, 8, 10), (3, 10, 14), (3, 11, 9), (3, 13, 1)):
            with self.subTest(version=version):
                self.assertTrue(run.python_version_supported(version))

    def test_old_versions_rejected(self):
        for version in ((2, 7, 18), (3, 6, 15), (3, 7, 17)):
            with self.subTest(version=version):
                self.assertFalse(run.python_version_supported(version))

    def test_short_version_tuple(self):
        self.assertTrue(run.python_version_supported((3, 8)))
        self.assertFalse(run.python_version_supported((3, 7)))
        self.assertEqual(run._version_tuple((3, 10)), (3, 10, 0))


class ChromeCandidateTests(unittest.TestCase):
    def test_env_bin_comes_first_on_macos(self):
        paths = run.chrome_candidates(
            "Darwin",
            env={run.CHROME_ENV: "/opt/custom/chrome"},
            home="/Users/me",
        )
        self.assertEqual(paths[0], "/opt/custom/chrome")
        self.assertIn(
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", paths)
        self.assertIn("/Applications/Chromium.app/Contents/MacOS/Chromium", paths)
        self.assertIn(
            "/Users/me/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            paths)

    def test_windows_program_files(self):
        env = {
            "ProgramFiles": r"C:\Program Files",
            "ProgramFiles(x86)": r"C:\Program Files (x86)",
            "LOCALAPPDATA": r"C:\Users\me\AppData\Local",
        }
        paths = run.chrome_candidates("Windows", env=env, home=r"C:\Users\me")
        self.assertIn(
            r"C:\Program Files\Google\Chrome\Application\chrome.exe", paths)
        self.assertIn(
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe", paths)
        self.assertIn(
            r"C:\Users\me\AppData\Local\Google\Chrome\Application\chrome.exe",
            paths)

    def test_linux_uses_which_and_common_paths(self):
        found = {
            "google-chrome": "/usr/bin/google-chrome",
            "chromium": "/usr/bin/chromium",
        }
        paths = run.chrome_candidates(
            "Linux", env={}, which=lambda name: found.get(name))
        self.assertIn("/usr/bin/google-chrome", paths)
        self.assertIn("/usr/bin/chromium", paths)
        self.assertIn("/opt/google/chrome/chrome", paths)

    def test_candidates_are_deduplicated(self):
        paths = run.chrome_candidates(
            "Linux",
            env={},
            which=lambda name: "/usr/bin/google-chrome"
            if name in ("google-chrome", "google-chrome-stable") else None,
        )
        self.assertEqual(paths.count("/usr/bin/google-chrome"), 1)

    def test_find_chrome_returns_first_existing(self):
        candidates = ["/missing/a", "/exists/b", "/exists/c"]
        self.assertEqual(
            run.find_chrome(candidates, exists=lambda path: path != "/missing/a"),
            "/exists/b")
        self.assertIsNone(run.find_chrome(candidates, exists=lambda path: False))

    def test_env_path_preferred_by_find_chrome(self):
        paths = run.chrome_candidates(
            "Darwin", env={run.CHROME_ENV: "/custom/chrome"}, home="/Users/me")
        self.assertEqual(
            run.find_chrome(
                paths,
                exists=lambda path: path in ("/custom/chrome", paths[1]),
            ),
            "/custom/chrome")


class ChromedriverCandidateTests(unittest.TestCase):
    def test_macos_order_env_repo_path_then_brew(self):
        paths = run.chromedriver_candidates(
            root="/repo",
            system="Darwin",
            env={
                run.CHROMEDRIVER_ENV: "/env/chromedriver",
                "PATH": "/usr/bin:/custom/bin",
            },
            path_env="/usr/bin:/custom/bin",
        )
        self.assertEqual(paths[0], "/env/chromedriver")
        self.assertLess(paths.index("/repo/chromedriver"),
                        paths.index("/custom/bin/chromedriver"))
        self.assertIn("/repo/chrome/chromedriver", paths)
        self.assertIn("/custom/bin/chromedriver", paths)
        self.assertIn("/opt/homebrew/bin/chromedriver", paths)
        self.assertIn("/usr/local/bin/chromedriver", paths)

    def test_windows_uses_exe_and_semicolon_path(self):
        env = {
            "PATH": r"C:\tools;D:\bin",
            run.CHROMEDRIVER_ENV: r"C:\env\chromedriver.exe",
        }
        paths = run.chromedriver_candidates(
            root=r"C:\repo", system="Windows", env=env)
        self.assertEqual(paths[0], r"C:\env\chromedriver.exe")
        self.assertIn(r"C:\repo\chromedriver.exe", paths)
        self.assertIn(r"C:\repo\chrome\chromedriver.exe", paths)
        self.assertIn(r"C:\tools\chromedriver.exe", paths)
        self.assertIn(r"D:\bin\chromedriver.exe", paths)

    def test_find_chromedriver_skips_missing(self):
        candidates = ["/missing", "/repo/chromedriver"]
        self.assertEqual(
            run.find_chromedriver(
                candidates, exists=lambda path: path == "/repo/chromedriver"),
            "/repo/chromedriver")
        self.assertIsNone(run.find_chromedriver(candidates, exists=lambda path: False))

    def test_driver_is_usable(self):
        self.assertTrue(run.driver_is_usable("C:/driver.exe", system="Windows",
                                            access=lambda path, mode: False))
        self.assertTrue(run.driver_is_usable("/repo/chromedriver", system="Darwin",
                                            access=lambda path, mode: True))
        self.assertFalse(run.driver_is_usable("/repo/chromedriver", system="Linux",
                                             access=lambda path, mode: False))

    def test_real_executable_file_is_usable(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "chromedriver"
            path.write_text("#!/bin/sh\n", encoding="utf-8")
            path.chmod(0o755)
            self.assertTrue(run.driver_is_usable(str(path), system="Darwin"))
            path.chmod(0o644)
            self.assertFalse(run.driver_is_usable(str(path), system="Darwin"))


class MacosZbarTests(unittest.TestCase):
    def test_homebrew_library_is_detected(self):
        found = run.macos_zbar_library_dir(
            "Darwin",
            exists=lambda path: path == "/opt/homebrew/lib/libzbar.dylib")
        self.assertEqual(found, "/opt/homebrew/lib")

    def test_other_platforms_do_not_search(self):
        self.assertIsNone(run.macos_zbar_library_dir(
            "Linux", exists=lambda path: True))
        self.assertIsNone(run.macos_zbar_library_dir(
            "Darwin", exists=lambda path: False))

    def test_prepare_adds_dyld_library_path(self):
        with mock.patch.object(
                run, "macos_zbar_library_dir",
                return_value="/opt/homebrew/lib"):
            with mock.patch.dict(
                    os.environ, {"DYLD_LIBRARY_PATH": "/existing/lib"}, clear=False):
                self.assertEqual(run.prepare_macos_zbar_path(),
                                 "/opt/homebrew/lib")
                self.assertEqual(
                    os.environ["DYLD_LIBRARY_PATH"],
                    "/opt/homebrew/lib" + os.pathsep + "/existing/lib")


class PortTests(unittest.TestCase):
    def test_free_port_is_available(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        finally:
            sock.close()
        self.assertFalse(run.port_in_use("127.0.0.1", port))

    def test_listening_port_is_reported_in_use(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(("127.0.0.1", 0))
            sock.listen(1)
            port = sock.getsockname()[1]
            self.assertTrue(run.port_in_use("127.0.0.1", port))
        finally:
            sock.close()

    def test_console_url(self):
        self.assertEqual(run.console_url("127.0.0.1", 9980),
                         "http://127.0.0.1:9980/")
        self.assertEqual(run.console_url("0.0.0.0", 18099),
                         "http://127.0.0.1:18099/")
        self.assertEqual(run.console_url("::", 9980),
                         "http://127.0.0.1:9980/")
        self.assertEqual(run.console_url("::1", 9980), "http://[::1]:9980/")


class ArgumentTests(unittest.TestCase):
    def test_defaults(self):
        args = run.parse_args([])
        self.assertEqual(args.host, "127.0.0.1")
        self.assertEqual(args.port, 9980)
        self.assertFalse(args.install)
        self.assertFalse(args.no_browser)
        self.assertFalse(args.no_browser_check)

    def test_overrides(self):
        args = run.parse_args([
            "--host", "0.0.0.0", "--port", "18099", "--install",
            "--no-browser",
        ])
        self.assertEqual(args.host, "0.0.0.0")
        self.assertEqual(args.port, 18099)
        self.assertTrue(args.install)
        self.assertTrue(args.no_browser)

    def test_invalid_port(self):
        for value in ("0", "65536", "abc", ""):
            with self.subTest(value=value):
                with self.assertRaises(argparse.ArgumentTypeError):
                    run.port_number(value)
        with self.assertRaises(SystemExit):
            run.parse_args(["--port", "70000"])

    def test_help(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as raised:
                run.parse_args(["--help"])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn("--host", output.getvalue())
        self.assertIn("无头", output.getvalue())


class DependencyTests(unittest.TestCase):
    def test_missing_modules(self):
        modules = (("python_stdlib_os", "os"), ("not_installed_xyz", "demo"))
        missing = run.missing_modules(
            modules=modules,
            find_spec=lambda name: object() if name == "python_stdlib_os" else None,
        )
        self.assertEqual(missing, [("not_installed_xyz", "demo")])

    def test_find_spec_error_counts_as_missing(self):
        def broken(name):
            raise ImportError("broken parent")
        missing = run.missing_modules(
            modules=(("broken_package", "broken-package"),), find_spec=broken)
        self.assertEqual(missing, [("broken_package", "broken-package")])

    def test_install_command_is_copyable(self):
        command = run.build_install_command(
            python="/tmp/py 3.10/bin/python",
            requirements="/repo/requirements-local.txt",
        )
        self.assertIn("-m pip install -r", command)
        self.assertIn("requirements-local.txt", command)
        self.assertIn("/tmp/py 3.10/bin/python", command)

    def test_selenium_3_is_accepted(self):
        for version in ("3.141.0", "3.141.0.dev0", "4.2.0"):
            with self.subTest(version=version):
                self.assertIsNone(run.selenium_compat_problem(version))

    def test_selenium_43_and_newer_is_rejected(self):
        for version in ("4.3.0", "4.9.1", "5.0.0"):
            with self.subTest(version=version):
                self.assertIsNotNone(run.selenium_compat_problem(version))

    def test_selenium_version_lookup(self):
        self.assertIsNone(
            run.selenium_compat_problem(version_getter=lambda name: "3.141.0"))
        self.assertIsNotNone(
            run.selenium_compat_problem(version_getter=lambda name: "4.9.1"))


if __name__ == "__main__":
    unittest.main()
