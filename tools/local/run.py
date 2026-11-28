#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地一键运行网页控制台（macOS / Windows / Linux）。

设计目标：
- 只依赖标准库做环境检查，缺少项目依赖时也能给出明确的安装命令；
- Chrome、chromedriver 支持环境变量和常见安装位置；
- 控制台固定使用无头模式，学习过程不会在桌面上弹出学习强国页面。

真正的 Flask、Selenium 依赖在 ``main()`` 里延迟导入，因此本文件可以被
单元测试直接导入。
"""

import argparse
import importlib.metadata
import importlib.util
import ntpath
import os
import platform
import posixpath
import shutil
import socket
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_PACKAGES = REPO_ROOT / "SourcePackages"
REQUIREMENTS_FILE = REPO_ROOT / "requirements-local.txt"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 9980
MIN_PYTHON = (3, 8)

CHROME_ENV = "TECHXUEXI_CHROME_BIN"
CHROMEDRIVER_ENV = "TECHXUEXI_CHROMEDRIVER"

# (import 名, pip 包名)。列表与 requirements-local.txt 保持一致。
REQUIRED_MODULES = (
    ("flask", "Flask"),
    ("flask_sqlalchemy", "Flask-SQLAlchemy"),
    ("flask_cors", "Flask-Cors"),
    ("selenium", "selenium"),
    ("requests", "requests"),
    ("lxml", "lxml"),
    ("bs4", "beautifulsoup4"),
    ("qrcode", "qrcode"),
    ("PIL", "Pillow"),
    ("pyzbar", "pyzbar"),
    ("pyhocon", "pyhocon"),
    ("telebot", "pyTelegramBotAPI"),
    ("colorama", "colorama"),
)


def _version_tuple(version_info=None):
    """把 sys.version_info 或 (3, 10) 统一成三位整数元组。"""
    info = sys.version_info if version_info is None else version_info
    parts = [int(part) for part in tuple(info)[:3]]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def python_version_supported(version_info=None, minimum=MIN_PYTHON):
    """Python 版本是否满足最低要求。"""
    return _version_tuple(version_info)[:2] >= tuple(minimum)


def _join(system, *parts):
    """按目标系统拼接路径，便于测试跨平台候选路径。"""
    joiner = ntpath if system == "Windows" else posixpath
    return joiner.join(*parts)


def _unique(paths):
    """去重并保持顺序，同时丢弃空值。"""
    result = []
    seen = set()
    for path in paths:
        if not path or path in seen:
            continue
        seen.add(path)
        result.append(path)
    return result


def chrome_candidates(system=None, env=None, home=None, which=None):
    """生成 Chrome 可执行文件的候选路径，环境变量永远排在最前面。"""
    system = platform.system() if system is None else system
    env = os.environ if env is None else env
    home = str(Path.home()) if home is None else home
    which = shutil.which if which is None else which
    join = lambda *parts: _join(system, *parts)

    candidates = []
    configured = env.get(CHROME_ENV)
    if configured:
        candidates.append(configured)

    if system == "Darwin":
        candidates.extend([
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            join(home, "Applications", "Google Chrome.app",
                 "Contents", "MacOS", "Google Chrome"),
            join(home, "Applications", "Chromium.app",
                 "Contents", "MacOS", "Chromium"),
        ])
    elif system == "Windows":
        for env_name in ("ProgramFiles", "ProgramFiles(x86)"):
            base = env.get(env_name)
            if not base:
                continue
            candidates.append(
                join(base, "Google", "Chrome", "Application", "chrome.exe"))
            candidates.append(
                join(base, "Chromium", "Application", "chrome.exe"))
        local_appdata = env.get("LOCALAPPDATA")
        if local_appdata:
            candidates.append(
                join(local_appdata, "Google", "Chrome",
                     "Application", "chrome.exe"))
    else:
        for name in ("google-chrome", "google-chrome-stable",
                     "chromium", "chromium-browser"):
            found = which(name)
            if found:
                candidates.append(found)
        candidates.extend([
            "/usr/bin/google-chrome",
            "/usr/bin/chromium",
            "/opt/google/chrome/chrome",
            "/snap/bin/chromium",
        ])

    return _unique(candidates)


def find_chrome(candidates=None, exists=None, **kwargs):
    """返回第一个存在的 Chrome 路径，找不到时返回 None。"""
    exists = os.path.exists if exists is None else exists
    if candidates is None:
        candidates = chrome_candidates(**kwargs)
    for path in candidates:
        if path and exists(path):
            return path
    return None


def chromedriver_candidates(root=None, system=None, env=None, path_env=None):
    """生成 chromedriver 候选路径，顺序为环境变量、仓库目录、PATH、系统目录。"""
    system = platform.system() if system is None else system
    env = os.environ if env is None else env
    root = str(REPO_ROOT if root is None else root)
    if path_env is None:
        path_env = env.get("PATH", "")
    separator = ntpath.pathsep if system == "Windows" else os.pathsep
    join = lambda *parts: _join(system, *parts)
    names = ("chromedriver.exe", "chromedriver") if system == "Windows" \
        else ("chromedriver",)

    candidates = []
    configured = env.get(CHROMEDRIVER_ENV)
    if configured:
        candidates.append(configured)

    # 仓库根目录和 ./chrome/ 是上游约定的放置位置。
    for name in names:
        candidates.append(join(root, name))
    for name in names:
        candidates.append(join(root, "chrome", name))

    for directory in path_env.split(separator):
        directory = directory.strip().strip('"')
        if not directory:
            continue
        for name in names:
            candidates.append(join(directory, name))

    if system == "Darwin":
        candidates.extend([
            "/opt/homebrew/bin/chromedriver",
            "/usr/local/bin/chromedriver",
        ])
    else:
        candidates.extend([
            "/usr/bin/chromedriver",
            "/usr/local/bin/chromedriver",
            "/usr/lib64/chromium-browser/chromedriver",
            "/usr/lib/chromium-browser/chromedriver",
        ])

    return _unique(candidates)


def find_chromedriver(candidates=None, exists=None, **kwargs):
    """返回第一个存在的 chromedriver 路径，找不到时返回 None。"""
    exists = os.path.isfile if exists is None else exists
    if candidates is None:
        candidates = chromedriver_candidates(**kwargs)
    for path in candidates:
        if path and exists(path):
            return path
    return None


def driver_is_usable(path, system=None, access=None):
    """Windows 只看文件是否存在；其他系统还要求可执行权限。"""
    system = platform.system() if system is None else system
    if system == "Windows":
        return True
    access = os.access if access is None else access
    return bool(access(path, os.X_OK))


def macos_zbar_library_dir(system=None, exists=None):
    """返回 macOS 上 zbar 动态库所在目录，找不到时返回 None。

    pyzbar 用 ctypes.util.find_library('zbar') 查找系统库，Homebrew 的
    /opt/homebrew/lib 不在默认搜索路径里，需要补进 DYLD_LIBRARY_PATH。
    """
    system = platform.system() if system is None else system
    if system != "Darwin":
        return None
    exists = os.path.exists if exists is None else exists
    for directory in ("/opt/homebrew/lib", "/usr/local/lib"):
        if exists(os.path.join(directory, "libzbar.dylib")):
            return directory
    return None


def prepare_macos_zbar_path():
    """把 Homebrew 的 zbar 目录加入 DYLD_LIBRARY_PATH（仅 macOS 生效）。"""
    directory = macos_zbar_library_dir()
    if not directory:
        return None
    current = os.environ.get("DYLD_LIBRARY_PATH", "")
    entries = [entry for entry in current.split(os.pathsep) if entry]
    if directory not in entries:
        os.environ["DYLD_LIBRARY_PATH"] = os.pathsep.join(
            [directory] + entries)
    return directory


def port_in_use(host, port):
    """检查端口是否已被监听。

    POSIX 上用带 SO_REUSEADDR 的 bind：能识别正在监听的进程，同时不会把
    刚关闭连接留下的 TIME_WAIT 误判为占用。Windows 的 SO_REUSEADDR 语义
    不同，改用 connect 探测。
    """
    port = int(port)
    probe_host = "127.0.0.1" if host in ("", "0.0.0.0", "::") else host

    if os.name == "nt":
        try:
            connection = socket.create_connection(
                (probe_host, port), timeout=0.5)
        except OSError:
            return False
        connection.close()
        return True

    family = socket.AF_INET6 if ":" in probe_host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        sock.settimeout(0.5)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((probe_host, port))
    except OSError:
        return True
    finally:
        sock.close()
    return False


def console_url(host, port):
    """浏览器实际打开的地址；监听 0.0.0.0/:: 时改用本机回环地址。"""
    host = (host or "").strip()
    if host in ("", "0.0.0.0", "::"):
        display_host = "127.0.0.1"
    elif ":" in host and not host.startswith("["):
        display_host = "[" + host + "]"
    else:
        display_host = host
    return "http://{}:{}/".format(display_host, int(port))


def port_number(value):
    """argparse 使用的端口校验函数。"""
    try:
        port = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("端口必须是整数：{!r}".format(value))
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("端口范围必须在 1-65535 之间")
    return port


def parse_args(argv=None):
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(
        prog="tools/local/run.py",
        description="本地一键启动学习强国网页控制台（无头 Chrome）。",
    )
    parser.add_argument(
        "--host", default=DEFAULT_HOST,
        help="控制台监听地址，默认 {}。控制台没有登录鉴权，不建议用 0.0.0.0 直接暴露；远程访问请用 Tailscale/SSH 隧道".format(DEFAULT_HOST))
    parser.add_argument(
        "--port", default=DEFAULT_PORT, type=port_number,
        help="控制台监听端口，默认 {}".format(DEFAULT_PORT))
    parser.add_argument(
        "--install", action="store_true",
        help="缺少依赖时自动执行 pip install -r requirements-local.txt")
    parser.add_argument(
        "--no-browser", action="store_true",
        help="启动后不自动打开浏览器")
    parser.add_argument(
        "--no-browser-check", action="store_true",
        help="跳过 Chrome / chromedriver 检查，只启动控制台（扫码和学习不可用）")
    return parser.parse_args(argv)


def build_install_command(python=None, requirements=None):
    """生成用户可以直接复制执行的安装命令。"""
    python = python or sys.executable
    requirements = requirements or REQUIREMENTS_FILE
    return '"{}" -m pip install -r "{}"'.format(python, requirements)


def missing_modules(modules=REQUIRED_MODULES, find_spec=None):
    """返回缺失依赖的 (import 名, pip 包名) 列表。"""
    find_spec = importlib.util.find_spec if find_spec is None else find_spec
    missing = []
    for module, package in modules:
        try:
            spec = find_spec(module)
        except (ImportError, AttributeError, ValueError):
            spec = None
        if spec is None:
            missing.append((module, package))
    return missing


def selenium_compat_problem(version=None, version_getter=None):
    """检查 Selenium 版本是否还能运行现有的 find_element_by_* 代码。

    Selenium 4.3 起移除了这些旧接口，学习流程会直接报错，因此本地依赖
    必须保持在 3.x（requirements-local.txt 固定为 3.141.0）。
    """
    if version is None:
        getter = importlib.metadata.version if version_getter is None \
            else version_getter
        try:
            version = getter("selenium")
        except importlib.metadata.PackageNotFoundError:
            return None
        except Exception:
            return None
    try:
        major, minor = (int(part) for part in str(version).split(".")[:2])
    except (TypeError, ValueError):
        return None
    if major >= 5 or (major == 4 and minor >= 3):
        return ("当前 selenium 版本为 {}，本项目使用 Selenium 3 接口，"
                "4.3 及以上版本无法运行。请安装 requirements-local.txt。"
                .format(version))
    return None


def _print_dependency_hint(missing):
    print("缺少运行依赖：{}".format(
        "、".join(package for _, package in missing)))
    print("请在项目根目录执行：")
    print("  " + build_install_command())
    print("或者重新运行：python3 tools/local/run.py --install")


def _install_requirements():
    if not REQUIREMENTS_FILE.is_file():
        print("找不到依赖清单：{}".format(REQUIREMENTS_FILE))
        return 1
    command = [sys.executable, "-m", "pip", "install", "-r",
               str(REQUIREMENTS_FILE)]
    print("开始安装依赖：{}".format(" ".join(command)), flush=True)
    return subprocess.call(command)


def _check_browser():
    """检查 Chrome 和 chromedriver，返回 (chrome, driver, 错误码)。"""
    chrome = find_chrome()
    if not chrome:
        print("没有找到 Google Chrome。")
        configured = os.environ.get(CHROME_ENV)
        if configured:
            print("环境变量 {} 指向的文件不存在：{}".format(
                CHROME_ENV, configured))
        print("请先安装 Chrome：https://www.google.com/chrome/")
        print("已安装但不在默认位置时，用环境变量指定：")
        print('  macOS/Linux: export {}="/path/to/Chrome"'.format(CHROME_ENV))
        print('  Windows:     set {}="C:\\path\\to\\chrome.exe"'.format(CHROME_ENV))
        print("已检查以下位置：")
        for path in chrome_candidates():
            print("  - " + path)
        return None, None, 2

    driver = find_chromedriver()
    if not driver:
        # 控制台本身不依赖驱动，先让页面起来；扫码和学习前再按提示补装。
        print("警告：没有找到 chromedriver，控制台可以启动，"
              "但扫码登录和“一键学习”会失败。")
        configured = os.environ.get(CHROMEDRIVER_ENV)
        if configured:
            print("环境变量 {} 指向的文件不存在：{}".format(
                CHROMEDRIVER_ENV, configured))
        print("chromedriver 必须和 Chrome 主版本一致，"
              "可在 chrome://version 查看 Chrome 版本。")
        print("下载地址：https://googlechromelabs.github.io/chrome-for-testing/")
        print("请放到仓库根目录（Windows 为 chromedriver.exe），或设置：")
        print('  macOS/Linux: export {}="/path/to/chromedriver"'.format(
            CHROMEDRIVER_ENV))
        print('  Windows:     set {}="C:\\path\\to\\chromedriver.exe"'.format(
            CHROMEDRIVER_ENV))
        print("macOS 也可以尝试：brew install --cask chromedriver")
        print("已检查以下位置：")
        for path in chromedriver_candidates():
            print("  - " + path)
        return chrome, None, 0

    if not driver_is_usable(driver):
        print("找到的 chromedriver 没有可执行权限：{}".format(driver))
        print("请执行：chmod +x \"{}\"".format(driver))
        print("如果来自浏览器下载，macOS 还可能被隔离："
              "xattr -d com.apple.quarantine \"{}\"".format(driver))
        return chrome, driver, 2

    print("Chrome:      {}".format(chrome))
    print("chromedriver: {}".format(driver))
    return chrome, driver, 0


def import_console():
    """切换工作目录并导入现有 Flask 入口。

    返回 (webserverListener 模块, globalvar 模块, scheduler 模块)。
    """
    os.chdir(str(SOURCE_PACKAGES))
    if str(SOURCE_PACKAGES) not in sys.path:
        sys.path.insert(0, str(SOURCE_PACKAGES))

    # pandalearning 导入时会调用 boot.check_environment()，那里按
    # sys.argv[0] 切换目录；本地入口不能被切到 tools/local 下，所以
    # 导入期间临时把 argv[0] 指向 SourcePackages 里的入口文件。
    import pdlearn.boot as boot

    def _no_auto_install(exception=None):
        raise RuntimeError("控制台依赖加载失败：{}".format(exception))

    # 本地入口明确不自动 pip install，避免在用户机器上产生意外安装。
    boot.try_pip_install = _no_auto_install

    original_argv0 = sys.argv[0]
    sys.argv[0] = str(SOURCE_PACKAGES / "webserverListener.py")
    try:
        import webserverListener
    finally:
        sys.argv[0] = original_argv0

    from pdlearn import globalvar, scheduler
    return webserverListener, globalvar, scheduler


def _print_startup_error(error):
    message = str(error)
    print("启动控制台失败：{}".format(message))
    lowered = message.lower()
    if "zbar" in lowered:
        print("二维码识别需要系统库 zbar：")
        print("  macOS:         brew install zbar")
        print("  Debian/Ubuntu: sudo apt install libzbar0（Ubuntu 24.04+ 为 libzbar0t64）")
        print("  Windows:       重新安装 pyzbar，并确认其依赖的 DLL 可被找到")
    elif "no module named" in lowered or "缺少" in message:
        print("请先安装依赖：")
        print("  " + build_install_command())
    else:
        print("请确认依赖版本与 requirements-local.txt 一致，"
              "并检查上面第一条错误信息。")


def main(argv=None):
    args = parse_args(argv)

    if not python_version_supported():
        print("需要 Python {} 或更高版本，当前为 {}。".format(
            ".".join(str(part) for part in MIN_PYTHON),
            platform.python_version()))
        return 2

    missing = missing_modules()
    if missing and args.install:
        code = _install_requirements()
        if code != 0:
            print("依赖安装失败，请检查网络或 Python 环境。")
            return code or 2
        missing = missing_modules()
    if missing:
        _print_dependency_hint(missing)
        return 2

    selenium_problem = selenium_compat_problem()
    if selenium_problem:
        print(selenium_problem)
        print("请执行：" + build_install_command())
        return 2

    chrome = driver = None
    if args.no_browser_check:
        print("已跳过 Chrome / chromedriver 检查，只启动控制台。")
    else:
        chrome, driver, error_code = _check_browser()
        if error_code:
            return error_code
        # 环境变量可能指向不存在的文件；检测结果有效时强制覆盖，避免后面继续用错的路径。
        for name, value in ((CHROME_ENV, chrome), (CHROMEDRIVER_ENV, driver)):
            if not value:
                continue
            previous = os.environ.get(name)
            if previous and os.path.abspath(previous) != os.path.abspath(value):
                print("环境变量 {} 指向 {}，改用自动检测到的 {}".format(
                    name, previous, value))
            os.environ[name] = value

    if port_in_use(args.host, args.port):
        print("端口 {} 已被占用。".format(args.port))
        print("可以换一个端口：python3 tools/local/run.py --port 18099")
        print("macOS/Linux 查看占用：lsof -nP -iTCP:{} -sTCP:LISTEN".format(
            args.port))
        print("Windows 查看占用：netstat -ano | findstr :{}".format(args.port))
        return 2

    # 与容器保持一致：无头浏览器 + 控制台消息，避免桌面弹出浏览器窗口。
    os.environ["Nohead"] = "True"
    os.environ.setdefault("TECHXUEXI_VERSION", "0.1.0")
    os.environ["Pushmode"] = "6"
    os.environ["islooplogin"] = "False"

    # macOS 上 Homebrew 的 zbar 不在默认搜索路径，导入 pyzbar 前补上。
    prepare_macos_zbar_path()

    try:
        web, globalvar, scheduler = import_console()
    except Exception as error:  # 依赖或系统库问题，给出可操作的提示
        _print_startup_error(error)
        return 1

    # 顺序与 deploy/rtime/serve.py 一致：初始化全局配置、会话保活、定时学习。
    globalvar.init_global()
    web.start_cookie_keepalive()
    scheduler.start_scheduler()

    url = console_url(args.host, args.port)
    print("")
    print("控制台已启动：{}".format(url))
    print("扫码登录后点“一键学习”；学习过程使用无头 Chrome，不会弹出窗口。")
    print("按 Ctrl+C 停止控制台（会话保活和定时学习也会停止）。")
    print("")

    if not args.no_browser:
        timer = threading.Timer(1.2, webbrowser.open, args=(url,))
        timer.daemon = True
        timer.start()

    try:
        web.app.run(host=args.host, port=args.port, debug=False,
                    threaded=True, use_reloader=False)
    except KeyboardInterrupt:
        print("\n已停止控制台。")
    except OSError as error:
        print("Flask 启动失败：{}".format(error))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
