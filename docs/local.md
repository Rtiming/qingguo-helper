# 本地一键运行控制台

这条路线面向 **macOS / Windows / Linux 桌面**：不装 Docker，用一条命令启动网页
控制台，扫码登录后点“一键学习”。学习过程使用无头 Chrome，桌面上不会弹出学习强国
页面，只会打开控制台这一个网页。

- 控制台入口：`tools/local/run.py`
- 默认地址：`http://127.0.0.1:9980/`
- 推荐 Python：3.10 / 3.11（最低 3.8）
- 运行数据：`SourcePackages/user/`，已在 `.gitignore` 中，不会进 Git

> Docker 部署仍以 `deploy/rtime/` 为准；本地路线不读取 Docker 的 `state/` 目录。

## 1. 准备环境

本机需要：

1. Python 3.8 以上（推荐 3.10 或 3.11）；
2. Google Chrome（或 Chromium）；
3. 与 Chrome **主版本号一致**的 chromedriver；
4. 二维码识别所需的系统库 zbar。

缺少 chromedriver 时控制台仍会启动，但启动器会明确提示“扫码登录和一键学习会
失败”；按提示补装驱动后重新启动即可。

### macOS

```bash
cd "/path/to/学习强国"

# 安装 Chrome（已安装可跳过）
brew install --cask google-chrome
# 二维码识别依赖
brew install zbar

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -r requirements-local.txt
```

chromedriver 可以尝试 `brew install --cask chromedriver`，但 Homebrew 的版本不一定
跟本机 Chrome 完全一致。更稳妥的做法是到
[Chrome for Testing](https://googlechromelabs.github.io/chrome-for-testing/) 下载
与本机 Chrome 主版本相同的 `chromedriver-mac-arm64`（Intel Mac 用
`chromedriver-mac-x64`），解压后放到仓库根目录并命名为 `chromedriver`：

```bash
chmod +x ./chromedriver
xattr -d com.apple.quarantine ./chromedriver 2>/dev/null || true
```

也可以放到任意位置，用 `TECHXUEXI_CHROMEDRIVER` 指定（见下文）。

### Windows

1. 从 [python.org](https://www.python.org/downloads/) 安装 Python 3.10/3.11，安装时
   勾选“Add Python to PATH”。
2. 安装 Google Chrome。
3. 打开 PowerShell 或命令提示符：

```powershell
cd "C:\path\to\学习强国"
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -U pip
.venv\Scripts\python.exe -m pip install -r requirements-local.txt
```

4. 到 [Chrome for Testing](https://googlechromelabs.github.io/chrome-for-testing/) 下载
   `chromedriver-win64`，解压后把 `chromedriver.exe` 放到仓库根目录，或设置环境变量：

```powershell
$env:TECHXUEXI_CHROMEDRIVER = "C:\path\to\chromedriver.exe"
```

pyzbar 在 Windows 上通常自带所需 DLL；如果启动时报找不到 zbar，重装
`pyzbar` 并确认 `libzbar-64.dll` 在 Python 的 `Lib\site-packages\pyzbar\` 下。

### Linux

```bash
# Debian / Ubuntu 示例
sudo apt install python3 python3-venv zbar-tools libzbar0   # Ubuntu 24.04+ 用 libzbar0t64

# 安装 Google Chrome：从官网下载 .deb 后
sudo dpkg -i google-chrome-stable_current_amd64.deb

cd /path/to/学习强国
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -r requirements-local.txt
```

chromedriver 可以从 [Chrome for Testing](https://googlechromelabs.github.io/chrome-for-testing/)
下载 `chromedriver-linux64`，放到仓库根目录。发行版自带的 `chromedriver` 版本可能
和 Google Chrome 不一致，优先用与 Chrome 主版本匹配的驱动。

## 2. 启动

```bash
# 在仓库根目录，先激活虚拟环境
python tools/local/run.py
```

启动后会自动打开 `http://127.0.0.1:9980/`。在页面里点“添加用户”，用学习强国 App
扫码；登录后点“一键学习”。

常用参数：

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `--host` | `127.0.0.1` | 监听地址。控制台没有登录鉴权，不建议直接设为 `0.0.0.0`；远程访问请用 Tailscale、SSH 隧道或带认证的反向代理 |
| `--port` | `9980` | 监听端口，被占用时可换，如 `--port 18099` |
| `--install` | 关闭 | 缺依赖时执行 `pip install -r requirements-local.txt` |
| `--no-browser` | 关闭 | 启动后不自动打开浏览器 |
| `--no-browser-check` | 关闭 | 跳过 Chrome/驱动检查，只启动控制台（扫码和学习不可用） |

例如：

```bash
python tools/local/run.py --port 18099 --no-browser
```

环境变量：

| 变量 | 说明 |
| --- | --- |
| `TECHXUEXI_CHROME_BIN` | Chrome/Chromium 可执行文件路径，优先级最高 |
| `TECHXUEXI_CHROMEDRIVER` | chromedriver 路径，优先级最高 |
| `TECHXUEXI_AUTO_LEARN` | `0` 关闭每日定时学习，默认开启 |
| `TECHXUEXI_AUTO_LEARN_TIME` | 定时学习时间，默认 `00:10` |

`TECHXUEXI_AUTO_LEARN` / `TECHXUEXI_AUTO_LEARN_TIME` 与容器一致；页面上的开关
也会写入 `SourcePackages/user/auto_learn.json`。本地路线按**本机时区**计算时间，
容器里固定为 `Asia/Shanghai`，跨时区使用时请留意。

停止：在终端按 `Ctrl+C` 会停止控制台和后台线程；如果正在执行一键学习，学习线程可能继续到当前任务结束，必要时再按一次或等待它退出。

## 3. 无头运行说明

`tools/local/run.py` 在导入 Flask 应用之前设置 `Nohead=True` 和 `Pushmode=6`，
和容器里的行为一致：

- 扫码、续期、一键学习全部由无头 Chrome 完成，**不会在桌面弹出学习强国窗口**；
- Chrome 使用 `--headless=new`，不显示窗口；二维码和进度显示在控制台页面
  “近期消息”里；
- 只会自动打开本地控制台这一个网页；
- 终端必须保持打开：关闭终端就停止了控制台、每 15 分钟的会话续期和每日定时学习。

## 4. 常见问题

### 找不到 Chrome

先确认 Chrome 已安装。默认会检查：

- macOS：`/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`、
  `/Applications/Chromium.app/Contents/MacOS/Chromium`
- Windows：`Program Files`、`Program Files (x86)`、`LOCALAPPDATA` 下的
  `Google\Chrome\Application\chrome.exe`
- Linux：`google-chrome`、`chromium` 等命令和常见安装路径

仍找不到时手动指定：

```bash
# macOS / Linux
export TECHXUEXI_CHROME_BIN="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
# Windows PowerShell
$env:TECHXUEXI_CHROME_BIN = "C:\Program Files\Google\Chrome\Application\chrome.exe"
```

路径里有空格时要加引号。

### 驱动版本不匹配

典型报错：

```
session not created: This version of ChromeDriver only supports Chrome version 120
```

1. 在 Chrome 地址栏打开 `chrome://version`，看版本号；
2. 运行 `chromedriver --version`（或直接看下载的文件名）；
3. 到 [Chrome for Testing](https://googlechromelabs.github.io/chrome-for-testing/)
   下载主版本号相同的驱动；
4. macOS 如果提示“无法验证开发者”或权限不足：

```bash
chmod +x ./chromedriver
xattr -d com.apple.quarantine ./chromedriver
```

也可以不覆盖仓库文件，改用 `TECHXUEXI_CHROMEDRIVER` 指向新驱动。

### 端口被占用

```bash
# macOS / Linux
lsof -nP -iTCP:9980 -sTCP:LISTEN
# Windows
netstat -ano | findstr :9980
```

换端口启动即可：

```bash
python tools/local/run.py --port 18099
```

注意：不要同时启动两份控制台共用 `SourcePackages/user/`，登录状态会互相覆盖。

### 依赖装不上

- 确认 Python 是 3.8 以上，优先 3.10/3.11；更老的版本可能没有预编译包；
- 先升级 pip：`python -m pip install -U pip`；
- `lxml` 等包在过新的 Python 上可能没有轮子，建议改用 3.11 虚拟环境；
- 国内网络慢可以加镜像：
  `python -m pip install -r requirements-local.txt -i https://pypi.tuna.tsinghua.edu.cn/simple`；
- 不要用系统里已安装的 Selenium 4 覆盖虚拟环境：本项目固定
  `selenium==3.141.0`，Selenium 4.3 起移除了学习代码使用的旧接口，启动器会直接
  给出提示。

### 报 “Unable to find zbar shared library”

二维码识别需要 zbar 系统库：

```bash
# macOS
brew install zbar
# Debian / Ubuntu
sudo apt install libzbar0   # Ubuntu 24.04+ 为 libzbar0t64
```

macOS 上启动器会自动把 Homebrew 的 `/opt/homebrew/lib`（Intel Mac 为
`/usr/local/lib`）加入 `DYLD_LIBRARY_PATH`。如果 zbar 装在自定义位置，需要自己补：

```bash
export DYLD_LIBRARY_PATH="/your/zbar/lib:$DYLD_LIBRARY_PATH"
```

Windows 下重装 pyzbar，并确认其 DLL 可被 Python 找到。

### 扫码或学习失败

先用 `--no-browser-check` 之外的方式启动，确认终端打印了 Chrome 和 chromedriver
的实际路径；再看控制台“近期消息”。常见原因是驱动缺失、驱动版本不匹配，或
`SourcePackages/user/` 没有写权限。

### 想清空登录状态

停止控制台后删除 `SourcePackages/user/`（会清掉本地账号和定时学习设置；二维码只
保存在内存里，停止后即失效），再重新启动扫码。不要删除 `SourcePackages/config/`。

## 5. 自检

```bash
python3 -m unittest discover -s tests -p 'test_local_runner.py' -v
python3 tools/local/run.py --help
```

单元测试只覆盖路径候选、版本校验、端口检查和参数解析，不启动浏览器。

本地路线的边界：它依赖本机 Chrome，能在桌面系统上免 Docker 使用；若要 7×24
小时定时学习，仍建议用 `deploy/rtime/` 的 Docker 部署在服务器上。
