import base64  # 解码二维码图片
import io
import os
import random
import re
import shutil
import string
import time
import uuid
from typing import Any, List
from urllib.parse import quote, quote_plus

import lxml
import qrcode
import requests
import selenium
from bs4 import BeautifulSoup
from PIL import Image
from pyzbar import pyzbar
from selenium import webdriver
from selenium.common import exceptions
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.desired_capabilities import DesiredCapabilities
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from pdlearn.globalvar import web
from webServerConf import WebMessage, WebQrUrl, web_db

from pdlearn import globalvar as gl, auto
from pdlearn import user, user_agent
from pdlearn.web import WebHandler
from pdlearn.config import cfg_get
from pdlearn.dingding import DingDingHandler


# from pdlearn.qywx import WeChat  # 使用微信发送二维码图片到手机


def decode_img(data):
    if None == data:
        raise Exception('未获取到二维码,请检查网络并重试')

    img_b64decode = base64.b64decode(data[data.index(';base64,') + 8:])
    decoded = pyzbar.decode(Image.open(io.BytesIO(img_b64decode)))
    return decoded[0].data.decode("utf-8")


def login(chat_id=None):
    client = requests.session()
    # 1. 获取sign
    sign: str = client.get(url="https://pc-api.xuexi.cn/open/api/sns/sign").json().get("data").get("sign")
    # 2. 获取qr
    qr_data: str = client.get("https://login.xuexi.cn/user/qrcode/generate").json().get("result")
    # 3. 生成登录链接
    code_url = f"https://login.xuexi.cn/login/qrcommit?showmenu=false&code={qr_data}&appId=dingoankubyrfkttorhpou"
    # 生成二维码
    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_L, box_size=10, border=2)
    qr.add_data(code_url)
    qr.make(fit=True)
    img = qr.make_image()
    img.show()
    img.save("qrcode.png")
    print("二维码已保存到qrcode.png")
    # 二维码转base64
    output_buffer = io.BytesIO()
    img.save(output_buffer, format='JPEG')
    byte_data = output_buffer.getvalue()
    qrbase64 = "data:image/png;base64," + base64.b64encode(byte_data).decode("utf-8")

    # 推送消息
    if gl.nohead or cfg_get("addition.SendLoginQRcode", 0) == 1:
        print("二维码将发往机器人...\n" + "=" * 60)
        # 发送二维码
        gl.send_qrbase64(qrbase64)
        # 发送链接
        if gl.scheme:
            qrurl = gl.scheme + quote_plus(code_url)
        else:
            qrurl = decode_img(qrbase64)
        gl.pushprint(qrurl, chat_id, log=False)

    web_qr_url = ""
    web_msg = ""
    try:
        web_qr_url = web_db.session.query(
            WebQrUrl).filter_by(url=qrbase64).first()
        web_msg = web_db.session.query(
            WebMessage).filter_by(text=code_url).first()
    except Exception as e:
        print(str(e))
        print("web数据库添加失败")
        web_db.session.rollback()

    secret = ""
    for i in range(60):
        resp = client.post(url="https://login.xuexi.cn/login/login_with_qr",
                           data={"qrCode": qr_data, "goto": "https://oa.xuexi.cn", "pdmToken": ""},
                           ).json()
        if resp.get("success"):
            secret = resp.get("data")
            break
        else:
            print("等待扫码中---")
        time.sleep(5)
    if secret == "":
        if gl.islooplogin:
            print("循环模式开启，即将重新获取二维码")
            time.sleep(3)
            return login(chat_id)
        return None
    client.get("https://pc-api.xuexi.cn/login/secure_check",
               params={"code": secret.split("=")[1], "state": sign + str(uuid.uuid4())})

    cookies = [
        {'domain': '.xuexi.cn',
         "expiry": int(time.time())+12*3600,
         'httpOnly': False,
         'name': 'token', 'path': '/',
         'secure': False,
         'value': client.cookies.get("token")}]
    user.save_cookies(cookies)
    web_qr_url and web_db.session.delete(web_qr_url)
    web_msg and web_db.session.delete(web_msg)
    web_db.session.commit()
    return cookies


class title_of_login:
    def __call__(self, driver):
        """ 用来结合webDriverWait判断出现的title """
        try:
            is_title1 = bool(EC.title_is(u'我的学习')(driver))
            is_title2 = bool(EC.title_is(u'系统维护中')(driver))
        except Exception as e:
            print("chrome 开启失败。" + str(e))
            exit()
        if is_title1 or is_title2:
            return True
        else:
            return False


class Mydriver:

    def __init__(self, noimg=True, nohead=True, *, standard_browser=False):
        self.web = WebHandler()
        nohead = gl.nohead
        mydriver_log = ''
        try:
            # ==================== 设置options ====================
            self.options = Options()
            if noimg:
                self.options.add_argument(
                    'blink-settings=imagesEnabled=true')  # 不加载图片, 提升速度，但无法显示二维码
            if nohead:
                self.options.add_argument('--headless=new')
                self.options.set_capability(
                    'unhandledPromptBehavior', 'accept')
                self.options.add_argument("--window-size=1920,1050")
            else:
                self.options.add_argument('--window-size=750,450')
                # self.options.add_argument('--window-size=400,500')
                # self.options.add_argument('--window-size=900,800')
                # self.options.add_argument("--window-size=1920,1050")

            self.options.add_argument('--disable-dev-shm-usage')
            self.options.add_argument(
                '--disable-software-rasterizer')  # 解决GL报错问题
            self.options.add_argument('--disable-extensions')
            self.options.add_argument('--disable-gpu')
            self.options.add_argument('--no-sandbox')
            self.options.add_argument('--mute-audio')  # 关闭声音
            self.options.add_argument('--window-position=700,0')
            self.options.add_argument('--log-level=3')
            # chromedriver 注入的 $cdc_ 变量会被阿里云验证码判为攻击，启动前抹掉。
            self.options.add_argument('--disable-blink-features=AutomationControlled')
            self.options.add_experimental_option('excludeSwitches', ['enable-automation'])
            self.options.add_experimental_option('useAutomationExtension', False)
            # 使用浏览器真实UA和系统网络，避免旧UA导致当前网站空白。
            self.webdriver = webdriver

            # ==================== 寻找 chrome ====================
            # 环境变量优先，供本地入口和自定义安装位置使用。
            chrome_paths = [
                os.getenv("TECHXUEXI_CHROME_BIN"),
                "./chrome/chrome.exe",  # win
                "/opt/google/chrome/chrome",  # linux
                # macOS
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "/Applications/Chromium.app/Contents/MacOS/Chromium",
            ]
            for env_name in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
                base = os.getenv(env_name)
                if base:
                    chrome_paths.append(os.path.join(
                        base, "Google", "Chrome", "Application", "chrome.exe"))
            for one_path in chrome_paths:
                if one_path and os.path.exists(one_path):
                    self.options.binary_location = one_path
                    mydriver_log = '可找到 "' + one_path + '"'
                    break
            # ==================== 寻找 chromedriver ====================
            chromedriver_paths = [
                os.getenv("TECHXUEXI_CHROMEDRIVER"),  # 本地入口/自定义安装
                "./chrome/chromedriver.exe",  # win
                "./chromedriver",  # linux
                # 从 SourcePackages 启动时，仓库根目录的约定位置
                "../chromedriver",
                "../chrome/chromedriver",
                "/usr/bin/chromedriver",  # linux用户安装
                # raspberry linux （需要包安装chromedriver）
                "/usr/lib64/chromium-browser/chromedriver",
                # raspberry linux （需要包安装chromedriver）
                "/usr/lib/chromium-browser/chromedriver",
                shutil.which("chromedriver") or "",
                "/opt/homebrew/bin/chromedriver",  # macOS Apple Silicon
                "/usr/local/bin/chromedriver",  # macOS Intel / linux 包安装
            ]
            have_find = False
            for one_path in chromedriver_paths:
                if one_path and os.path.exists(one_path):
                    self.driver = self.webdriver.Chrome(
                        executable_path=one_path, chrome_options=self.options)
                    mydriver_log = mydriver_log + '\r\n可找到 "' + one_path + '"'
                    have_find = True
                    break
            if not have_find:
                self.driver = self.webdriver.Chrome(
                    chrome_options=self.options)
                mydriver_log = mydriver_log + '\r\n未找到chromedriver，使用默认方法。'
            self.driver.set_page_load_timeout(45)
            self.driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': '''
for (const k of Object.keys(window)) { if (k.indexOf('cdc_') === 0 || k.indexOf('$cdc_') === 0) { try { delete window[k]; } catch (e) {} } }
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN', 'zh'] });
'''})
        except:
            print("=" * 60)
            print(" Chrome 浏览器初始化失败。信息：")
            print(mydriver_log)
            print('您可以检查下：')
            print("1. 是否设置了 TECHXUEXI_CHROMEDRIVER，或 ./chrome/chromedriver / PATH 中是否存在 chromedriver")
            print(
                "2. 浏览器地址栏输入 chrome://version 看到的chrome版本 和 运行 chromedriver 显示的版本整数部分是否相同")
            print("针对上述问题，请在 https://registry.npmmirror.com/binary.html?path=chromedriver/ 下载对应版本程序并放在合适的位置")
            print("3. 如不是以上问题，请提issue，附上报错信息和您的环境信息")
            print("=" * 60)
            auto.prompt("按回车键继续......")
            raise

    def get_cookie_from_network(self, chat_id=None):
        print("正在打开二维码登陆界面,请稍后")
        self.web_log('正在打开二维码登陆界面,请稍后')
        try:
            self.driver.get("https://pc.xuexi.cn/points/login.html")
        except exceptions.TimeoutException:
            raise TimeoutError("打开学习强国登录页超时，请重试。") from None
        qrurl = ''
        qcbase64 = ''
        # 取出iframe中二维码，并发往钉钉
        if gl.nohead == True or cfg_get("addition.SendLoginQRcode", 0) == 1:
            print("二维码将发往机器人...\n" + "=" * 60)
            qrurl, qcbase64 = self.sendmsg(chat_id)

        # 扫码登录后删除二维码和登录链接 准备
        web_qr_url = web_db.session.query(
            WebQrUrl).filter_by(url=qcbase64).first()
        web_msg = web_db.session.query(
            WebMessage).filter_by(text=qrurl).first()

        # print(' ----------------------------------------------------------------')
        # print(web_qr_url)
        # print(' ----------------------------------------------------------------')
        # print(web_msg)
        # print(web_db.session.query(WebMessage).all())

        # try:
        #     # 取出iframe中二维码，并发往方糖，拿到的base64没办法直接发钉钉，所以发方糖
        #     if  gl.nohead==True or cfg["addition"]["SendLoginQRcode"] == 1 :
        #         print("二维码将发往方糖机器人...\n" + "=" * 60)
        #         self.toFangTang()
        # except Exception as e:
        #     print("未检测到SendLoginQRcode配置，请手动扫描二维码登陆..."+e)

        try:
            # 获取二维码图片  # 这一块等待测试完毕再加入代码
            # self.driver.switch_to.frame("ddlogin-iframe")
            # source = self.driver.page_source
            # picc = re.search(
            #     "(data:image/png;base64,)(.*)(\"></div><div data-v-be4de7b6)", source).group(2)
            # pic = base64.b64decode(picc)
            # 微信发送图片到手机，以便扫码（此配置项暂未应用至代码。结合 default_template.conf 修改）
            # wx = WeChat()
            # media_id = wx.get_media_url(pic)
            # wx.send_image(media_id)

            # WebDriverWait(self.driver, 270).until(EC.title_is(u"我的学习"))
            WebDriverWait(self.driver, 270).until(title_of_login())
            cookies = self.get_cookies()
            user.save_cookies(cookies)
            # 扫码登录后删除二维码和登录链接
            # print('扫码登录后删除二维码和登录链接 {} - {}'.format(web_msg, web_qr_url))
            self.web_log('扫码登录后删除二维码和登录链接')
            web_qr_url and web_db.session.delete(web_qr_url)
            web_msg and web_db.session.delete(web_msg)
            web_db.session.commit()
            return cookies

        except Exception as e:
            print("扫描二维码超时... 错误信息：" + str(e))
            self.web_log("扫描二维码超时... 错误信息：" + str(e))
            if (gl.islooplogin == True):
                print("循环模式开启，即将重新获取二维码")
                self.web_log("循环模式开启，即将重新获取二维码")
                time.sleep(3)
                return self.get_cookie_from_network()
            self.quit()

            if str(e).find("check_hostname") > -1 and str(e).find("server_hostname") > -1:
                print("针对“check_hostname requires server_hostname”问题：")
                print("您的网络连接存在问题，请检查您与xuexi.cn的网络连接并关闭“某些”软件")
                self.web_log(
                    "针对“check_hostname requires server_hostname”问题：")
                self.web_log(
                    "您的网络连接存在问题，请检查您与xuexi.cn的网络连接并关闭“某些”软件")
            auto.prompt("按回车键退出程序. ")
            exit()

    def web_log(self, send_log):
        self.web.add_message(send_log)

    def sendmsg(self, chat_id=None):
        qcbase64 = self.getQRcode()
        gl.send_qrbase64(qcbase64)
        try:
            qrurl = decode_img(qcbase64)
        except (IndexError, OSError, ValueError):
            # 手机跳转链接不可用时，仍可用App扫描已显示的二维码。
            return "", qcbase64
        if gl.scheme:
            qrurl = gl.scheme + quote_plus(qrurl)
        gl.pushprint(qrurl, chat_id, log=False)
        return qrurl, qcbase64

    def getQRcode(self):
        wait = WebDriverWait(self.driver, 15, 0.2)
        try:
            wait.until(EC.frame_to_be_available_and_switch_to_it((By.ID, "ddlogin-iframe")))
            image = wait.until(EC.visibility_of_element_located(
                (By.CSS_SELECTOR, 'img[src^="data:image/"]')
            ))
            return image.get_attribute("src")
        except exceptions.TimeoutException:
            raise TimeoutError("学习强国登录页未生成二维码，请重试。") from None
        finally:
            self.driver.switch_to.default_content()

    def login(self, chat_id=None):
        # 调用前要先尝试从cookie加载，失败再login
        cookie_list = self.get_cookie_from_network(chat_id)
        return cookie_list

    def get_cookies(self):
        cookies = self.driver.get_cookies()
        return cookies

    def set_cookies(self, cookies):
        # CDP不需要先打开对应域名，避免重定向造成Cookie写入中断。
        applied = 0
        for cookie in cookies:
            domain = cookie.get('domain', '').lstrip('.')
            if domain != 'xuexi.cn' and not domain.endswith('.xuexi.cn'):
                continue
            if cookie.get('expiry', float('inf')) <= time.time():
                continue
            params = {key: cookie[key] for key in (
                'name', 'value', 'domain', 'path', 'secure', 'httpOnly', 'sameSite')
                if key in cookie}
            if 'expiry' in cookie:
                params['expires'] = float(cookie['expiry'])
            result = self.driver.execute_cdp_cmd('Network.setCookie', params)
            if not result.get('success'):
                print(f"cookie rejected {domain}, skip it")
                continue
            applied += 1
        if not applied:
            raise RuntimeError('没有有效登录Cookie，请重新扫码登录。')
        return applied

    def title_is(self, title):
        return self.driver.title == title

    def get_url(self, url):
        self.driver.get(url)

    def go_js(self, js):
        self.driver.execute_script(js)

    def quit(self):
        self.driver.quit()

    def click_xpath(self, xpath):
        try:
            self.condition = EC.visibility_of_element_located(
                (By.XPATH, xpath))
            WebDriverWait(driver=self.driver, timeout=15,
                          poll_frequency=1).until(self.condition)
        except Exception as e:
            print('一点小问题：', e)
        self.driver.find_element_by_xpath(xpath).click()

    def xpath_getText(self, xpath):
        self.condition = EC.visibility_of_element_located(
            (By.XPATH, xpath))
        WebDriverWait(driver=self.driver, timeout=15,
                      poll_frequency=1).until(self.condition)
        return self.driver.find_element_by_xpath(xpath).text

    def check_delay(self):
        delay_time = random.randint(2, 5)
        print('等待 ', delay_time, ' 秒')
        time.sleep(delay_time)

    def _tip_button(self):
        candidates = []
        for selector in ('.q-footer .tips', '.tips'):
            candidates.extend(self.driver.find_elements_by_css_selector(selector))
        candidates.extend(self.driver.find_elements_by_xpath(
            '//span[contains(text(), "查看提示")]'))
        for candidate in candidates:
            if candidate.is_displayed():
                return candidate
        return None

    def _close_tips(self):
        """提示浮层会挡住确定按钮，读完后按ESC收起。"""
        for _ in range(2):
            if not self.driver.find_elements_by_css_selector(
                    '.ant-popover:not(.ant-popover-hidden) .line-feed'):
                return
            try:
                self.driver.find_element_by_tag_name('body').send_keys(Keys.ESCAPE)
            except Exception:
                return
            time.sleep(0.5)

    def _view_tips(self):
        """点开“查看提示”读出高亮答案；新版页面提示在 .ant-popover .line-feed。"""
        tips_open = self._tip_button()
        if tips_open is None:
            print("没有可点击的【查看提示】按钮")
            try:
                answer_list = self.driver.find_element_by_css_selector(
                    ".answer").text[5:].split(' ')
                ans_options = self.radio_get_options()
                answer = []
                for opt in ans_options:
                    for ans in answer_list:
                        if ans == opt[0]:
                            answer.append(opt)
                print("找到答案解析：", answer)
                return answer, ""
            except Exception:
                return [], ""
        print("有可点击的【查看提示】按钮")
        self.driver.execute_script('arguments[0].click()', tips_open)
        time.sleep(1)
        contents = self.driver.find_elements_by_css_selector(
            '.ant-popover:not(.ant-popover-hidden) .line-feed')
        if not contents:
            contents = self.driver.find_elements_by_css_selector('.ant-popover .line-feed')
        if not contents:
            print('提示内容没有加载出来')
            self._close_tips()
            return [], ""
        tip_full_text = contents[0].get_attribute('innerHTML')
        html = re.sub('</font[a-zA-Z]*?><font+.*?>', '', tip_full_text)
        soup1 = BeautifulSoup(html, 'lxml')
        answer = [font.text for font in soup1.find_all('font')]
        print('获取提示：', answer)
        self._close_tips()
        time.sleep(1)
        return answer, tip_full_text

    def radio_get_options(self):
        html = self.driver.page_source
        soup1 = BeautifulSoup(html, 'lxml')
        content = soup1.find_all('div', attrs={'class': 'choosable'})
        if len(content) <= 0:
            content = soup1.find_all('div', attrs={'class': 'q-answer'})
        options = []
        for i in content:
            options.append(i.text)
        print('获取选项：', options)
        return options

    def radio_check(self, check_options):
        for check_option in check_options:
            clicked = False
            for _ in range(3):
                opts = self.driver.find_elements_by_class_name("choosable")
                target = None
                for opt in opts:
                    text = (opt.text or '').strip()
                    if text and text[0] == check_option:
                        target = opt
                        break
                if target is None:
                    index = ord(check_option) - ord('A')
                    if 0 <= index < len(opts):
                        target = opts[index]
                if target is None:
                    break
                try:
                    self.driver.execute_script('arguments[0].click()', target)
                    clicked = True
                    break
                except Exception as error:
                    print("点击", check_option, '失败，重试：', error)
                    time.sleep(0.5)
            if not clicked:
                print("点击", check_option, '失败！')
            time.sleep(0.3)
        self.submit_answer()

    def _question_text(self):
        for body in self.driver.find_elements_by_css_selector('.q-body'):
            text = (body.text or '').strip()
            if text:
                return text
        return ''

    def _submit_buttons(self):
        buttons = []
        for row in self.driver.find_elements_by_css_selector('.action-row'):
            buttons.extend(row.find_elements_by_xpath('button'))
        return [button for button in buttons
                if button.is_displayed() and button.is_enabled()]

    def submit_answer(self):
        """提交当前题：一般题是“确定”，最后一题是“交卷”。"""
        self.check_delay()
        before = self._question_text()
        clicked = False
        for _ in range(4):
            usable = self._submit_buttons()
            if not usable:
                time.sleep(1)
                continue
            try:
                self.driver.execute_script('arguments[0].click()', usable[-1])
                print('点击提交：' + (usable[-1].text or '').replace('\n', ' '))
                clicked = True
                break
            except Exception as error:
                print('提交按钮点击失败，重试：%s' % error)
                time.sleep(1)
        if not clicked:
            print('没有可点击的提交按钮')
            return False
        time.sleep(1)
        if self._captcha_slider() is not None:
            if self.solve_slider_captcha() is False:
                print('滑块验证没有通过，答题停在提交页')
                return False
        for _ in range(12):
            time.sleep(0.5)
            if self._question_text() != before:
                break
        if self.driver.find_elements_by_class_name("nc-mask-display"):
            gl.pushprint("出现滑块验证，本次答题结束")
            raise Exception("出现滑块验证。")
        return True

    def click_element(self, element):
        """原生点击失败时退化为JS点击，兼容遮挡与重渲染。"""
        try:
            element.click()
            return True
        except Exception:
            try:
                self.driver.execute_script('arguments[0].click()', element)
                return True
            except Exception:
                return False

    def fill_by_words(self, answer):
        """点选填空：题干没有输入框，按答案顺序点词库里的词。"""
        question = self.driver.find_elements_by_css_selector('.question')
        if not question or not answer:
            return False
        words = []
        for element in question[0].find_elements_by_css_selector('span, div, button'):
            text = (element.text or '').strip()
            if not text or len(text) > 12:
                continue
            if [child for child in element.find_elements_by_css_selector('*') if (child.text or '').strip()]:
                continue
            words.append((text, element))
        position = 0
        picked = ''
        while position < len(answer):
            matched = False
            for text, element in words:
                if answer.startswith(text, position):
                    if self.click_element(element):
                        picked += text
                        position += len(text)
                        time.sleep(random.uniform(0.5, 1.0))
                        matched = True
                    break
            if not matched:
                break
        print('点选填空已选：%s' % picked)
        return picked == answer

    def _captcha_slider(self):
        for selector in ('#aliyunCaptcha-sliding-slider', '.aliyunCaptcha-sliding-slider'):
            found = self.driver.find_elements_by_css_selector(selector)
            if found:
                return found[0]
        return None

    def solve_slider_captcha(self, attempts=3):
        """阿里云滑动验证：CDP可信事件加拟人轨迹。

        目前无头和有头环境都会被判失败，返回False并交给上层记录，不再空点按钮。
        """
        for attempt in range(attempts):
            slider = self._captcha_slider()
            track = self.driver.find_elements_by_css_selector('#aliyunCaptcha-sliding-body, .sliding')
            if slider is None or not track:
                return None
            rect = self.driver.execute_script(
                'var b=arguments[0].getBoundingClientRect();'
                'return {x:b.x,y:b.y,w:b.width,h:b.height};', slider)
            track_width = self.driver.execute_script(
                'var b=arguments[0].getBoundingClientRect();return b.width;', track[0])
            start_x = rect['x'] + rect['w'] / 2.0 + random.uniform(-2, 2)
            start_y = rect['y'] + rect['h'] / 2.0 + random.uniform(-2, 2)
            distance = track_width - rect['w']
            try:
                self.driver.execute_cdp_cmd('Emulation.setFocusEmulationEnabled', {'enabled': True})
                self.driver.execute_cdp_cmd('Page.bringToFront', {})
            except Exception:
                pass
            time.sleep(random.uniform(0.6, 1.4))
            self.driver.execute_cdp_cmd('Input.dispatchMouseEvent', {
                'type': 'mouseMoved', 'x': start_x, 'y': start_y, 'button': 'none', 'buttons': 0})
            time.sleep(random.uniform(0.2, 0.5))
            self.driver.execute_cdp_cmd('Input.dispatchMouseEvent', {
                'type': 'mousePressed', 'x': start_x, 'y': start_y, 'button': 'left', 'buttons': 1,
                'clickCount': 1})
            time.sleep(random.uniform(0.25, 0.6))
            steps = random.randint(40, 60)
            for index in range(1, steps + 1):
                ratio = index / float(steps)
                eased = 0.3 * ratio + 0.7 * (ratio * ratio * (3 - 2 * ratio))
                self.driver.execute_cdp_cmd('Input.dispatchMouseEvent', {
                    'type': 'mouseMoved',
                    'x': start_x + distance * eased + random.uniform(-0.7, 0.7),
                    'y': start_y + random.uniform(-1.2, 1.2),
                    'button': 'left', 'buttons': 1})
                time.sleep(random.uniform(0.015, 0.04))
            time.sleep(random.uniform(0.3, 0.7))
            self.driver.execute_cdp_cmd('Input.dispatchMouseEvent', {
                'type': 'mouseMoved', 'x': start_x + distance, 'y': start_y, 'button': 'left', 'buttons': 1})
            time.sleep(random.uniform(0.2, 0.5))
            self.driver.execute_cdp_cmd('Input.dispatchMouseEvent', {
                'type': 'mouseReleased', 'x': start_x + distance, 'y': start_y, 'button': 'left',
                'buttons': 0, 'clickCount': 1})
            time.sleep(3)
            if not self._captcha_slider():
                print('滑块验证通过')
                return True
            print('滑块验证未通过，第%d次' % (attempt + 1))
            time.sleep(random.uniform(1.5, 3.0))
        return False

    def _answer_fields(self):
        """题干里的作答框：新版是 .q-body 里的 input/textarea，旧版按位置兜底。"""
        fields = self.driver.find_elements_by_css_selector(
            '.q-body input, .q-body textarea, input.blank')
        return [field for field in fields if field.is_displayed()]

    def fill_in_blank(self, answer):
        fields = self._answer_fields()
        if not fields:
            print('没有找到填空框，保存现场供排查')
            try:
                self.driver.save_screenshot('/tmp/quiz_nofield.png')
                with io.open('/tmp/quiz_nofield.html', 'w', encoding='utf-8') as dump:
                    dump.write(self.driver.find_element_by_css_selector('.question').get_attribute('outerHTML'))
            except Exception as error:
                print('保存现场失败：%s' % error)
            return False
        if len(fields) < len(answer):
            print('填空框数量与答案数量不一致：%d/%d' % (len(fields), len(answer)))
        for index, text in enumerate(answer[:len(fields)]):
            field = fields[index]
            field.clear()
            field.send_keys(text)
        return self.submit_answer()

    def zhuanxiang_fill_in_blank(self, answer):
        for i in range(0, len(answer)):
            self.driver.find_element_by_xpath(
                '//*[@id="app"]/div/div[2]/div/div[6]/div[1]/div[2]/div/input[' + str(i + 1) + ']').send_keys(answer[i])
        self.check_delay()
        submit = WebDriverWait(self.driver, 15).until(
            lambda driver: driver.find_element_by_class_name("action-row").find_elements_by_xpath("button"))
        if len(submit) > 1:
            self.click_xpath(
                '//*[@id="app"]/div/div[2]/div/div[6]/div[2]/button[2]')
            print("成功点击交卷！")
        else:
            self.click_xpath(
                '//*[@id="app"]/div/div[*]/div/div[*]/div[*]/button')
            print("点击进入下一题")

    def _search(self, content, options, exclude=''):
        # 职责 网上搜索
        print(f'搜索 {content} <exclude = {exclude}>')
        print(f"选项 {options}")
        content = re.sub(r'[\(（]出题单位.*', "", content)
        if options[-1].startswith("以上") and chr(len(options) + 64) not in exclude:
            print(f'根据经验: {chr(len(options) + 64)} 很可能是正确答案')
            return chr(len(options) + 64)
        # url = quote('https://www.baidu.com/s?wd=' + content, safe=string.printable)
        url = quote("https://www.sogou.com/web?query=" +
                    content, safe=string.printable)
        response = requests.get(url, headers=self.headers).text
        counts = []
        for i, option in zip(['A', 'B', 'C', 'D', 'E', 'F'], options):
            count = response.count(option)
            counts.append((count, i))
            print(f'{i}. {option}: {count} 次')
        counts = sorted(counts, key=lambda x: x[0], reverse=True)
        counts = [x for x in counts if x[1] not in exclude]
        c, i = counts[0]
        if 0 == c:
            # 替换了百度引擎为搜狗引擎，结果全为零的机会应该会大幅降低
            _, i = random.choice(counts)
            print(f'搜索结果全0，随机一个 {i}')
        print(f'根据搜索结果: {i} 很可能是正确答案')
        return i