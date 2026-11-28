import json
import os
from re import T
import threading
import time
from datetime import date, datetime, timedelta
from threading import Lock
from typing import List

from flask import redirect, request
from flask_cors import CORS

import pandalearning as pdl
from pdlearn import control_service, learning_tasks, scheduler, user
from webServerConf import UserInfo, WebMessage, WebQrUrl, app, web_db, LAST_STATUS_REFRESH_ALL_COOKIES


COOKIE_KEEPALIVE_INTERVAL = 15 * 60
COOKIE_REFRESH_LOCK = threading.RLock()
COOKIE_KEEPALIVE_START_LOCK = threading.Lock()
COOKIE_KEEPALIVE_THREAD = None
login_lock = Lock()
login_started_at = None
status_refresh_lock = Lock()


def refresh_cookies_safely(display_score=False):
    with COOKIE_REFRESH_LOCK:
        return user.refresh_all_cookies(display_score=display_score)


def cookie_keepalive_loop(stop_event=None):
    stop_event = stop_event or threading.Event()
    while not stop_event.is_set():
        try:
            refresh_cookies_safely()
        except Exception as exc:
            # 保活失败不能带垮Web服务，下一轮仍会重试。
            print('后台登录保活失败：{}'.format(exc))
        stop_event.wait(COOKIE_KEEPALIVE_INTERVAL)


def start_cookie_keepalive():
    global COOKIE_KEEPALIVE_THREAD
    with COOKIE_KEEPALIVE_START_LOCK:
        if COOKIE_KEEPALIVE_THREAD and COOKIE_KEEPALIVE_THREAD.is_alive():
            return COOKIE_KEEPALIVE_THREAD
        COOKIE_KEEPALIVE_THREAD = threading.Thread(
            target=cookie_keepalive_loop,
            name='cookie-keepalive',
            daemon=True,
        )
        COOKIE_KEEPALIVE_THREAD.start()
        return COOKIE_KEEPALIVE_THREAD


@app.before_first_request
def create_db():
    '创建表格、插入数据'
    # Recreate database each time for demo
    web_db.drop_all()
    web_db.create_all()


def request_parse(req_data):
    data = None
    if req_data.method == 'POST':
        data = req_data.json
    elif req_data.method == 'GET':
        data = req_data.args
    return data


def resp(code=200, data=dict(), status='success', resp_code=200):
    resp = {'code': code, 'data': data, 'status': status}
    return resp, resp_code


def resp_ok(resp_data=dict()):
    resp = {'code': 200, 'data': resp_data, 'status': "success"}
    return resp


def web_log_and_resp_ok(resp_data=dict()):
    web_log(resp_data)
    return resp_ok(resp_data)


def resp_db_ok(res_rows=None):
    resp = {'code': 200, 'data': [
        dict(zip(result.keys(), result)) for result in res_rows], 'status': "success"}
    return resp


def serialize(model):
    from sqlalchemy.orm import class_mapper
    columns = [c.key for c in class_mapper(model.__class__).columns]
    return dict((c, getattr(model, c)) for c in columns)


def resp_models_ok(models=[None]):
    if not isinstance(models, List):
        models = [models]
    list_json_models = [serialize(model) for model in models]
    resp = {'code': 200, 'data':
            list_json_models, 'status': "success"}
    return resp


def resp_not_found(resp_msg=None):
    resp = {'code': 404, 'msg': resp_msg, 'status': "404 NOT FOUND"}
    return resp, 404


def resp_err(resp_msg=None, http_status=500):
    resp = {'code': http_status, 'msg': resp_msg, 'status': "ERRO"}
    return resp, http_status


def web_log(send_log):
    print(send_log)
    web_db.session.add(WebMessage(send_log))
    web_db.session.commit()


@app.route('/')
def hello_world():
    return redirect('/static/index.html', code=302)


@app.route('/jump')
def jump_app():
    return redirect('/static/jump.html', code=302)


@app.route('/api/sleep/<sleep_time>')
def sleep(sleep_time):
    time.sleep(float(sleep_time))
    resp_data = dict()
    resp_data['sleep'] = sleep_time
    return resp_ok(resp_data)


@app.route('/api/now')
def now():
    return resp_ok(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))


@app.route('/api/console')
def console_state():
    current = datetime.now()
    cutoff = current - timedelta(minutes=5)
    pending = login_lock.locked()
    login_cutoff = max(cutoff, login_started_at or current)
    qr = None
    if pending:
        qr = WebQrUrl.query.filter(WebQrUrl.timestamp >= login_cutoff).order_by(WebQrUrl.id.desc()).first()

    login_url = None
    messages = []
    recent = WebMessage.query.filter(WebMessage.timestamp >= cutoff).order_by(WebMessage.id.desc()).limit(20)
    for entry in recent:
        if 'login.xuexi.cn' in entry.text.lower():
            if pending and login_url is None and entry.timestamp >= login_cutoff and \
                    entry.text.startswith('https://login.xuexi.cn/'):
                login_url = entry.text
            continue
        messages.append({'time': entry.timestamp.strftime('%H:%M:%S'), 'text': entry.text})

    accounts = [serialize(account) for account in UserInfo.query.order_by(UserInfo.id)]
    checked = LAST_STATUS_REFRESH_ALL_COOKIES
    checked_at = checked['TIME'].strftime('%H:%M:%S') if checked['USER_STATUS'] is not None else None
    data = {
        'time': current.strftime('%H:%M:%S'),
        'epoch': int(current.timestamp()),
        'version': os.getenv('TECHXUEXI_VERSION', 'dev'),
        'checked_at': checked_at,
        'accounts': accounts,
        'messages': messages,
        'auto_learn': scheduler.detail(),
        'login': {'pending': pending, 'qr': qr.url if qr else None, 'url': login_url},
    }
    return resp_ok(data), 200, {'Cache-Control': 'no-store'}



@app.route('/api/auto_learn', methods=['GET', 'POST'])
def auto_learn():
    if request.method == 'POST':
        payload = request_parse(request) or {}
        enabled = payload.get('enabled')
        if enabled is None:
            return resp_err('缺少 enabled 参数。', 400)
        scheduler.set_enabled(bool(enabled))
        web_log('每日自动学习已{}。'.format('开启' if enabled else '关闭'))
    return resp_ok(scheduler.detail())


@app.route('/api/update')
def update():
    return web_log_and_resp_ok(
        "在项目目录运行git sync检查上游更新，选择提交接收后重建镜像。"
        "分支与同步说明见docs/operations.md。")


@app.route('/api/list_users_status_from_memory')
def list_users_status_from_memory():
    return resp_models_ok(web_db.session.query(UserInfo).all())


@app.route('/api/refresh_all_cookies')
def refresh_all_cookies():
    return do_refresh_all_cookies(force=False)


@app.route('/api/force_refresh_all_cookies')
def force_refresh_all_cookies():
    return do_refresh_all_cookies(force=True)


@app.route('/api/console/refresh', methods=['POST'])
def refresh_console():
    if login_lock.locked():
        return resp_err('扫码完成后可刷新积分。', 409)
    try:
        return do_refresh_all_cookies(force=False, read_only=True)
    except Exception as error:
        app.logger.warning('查询账号状态失败 (%s)', type(error).__name__)
        return resp_err('暂时无法获取平台积分。稍后可再次刷新。', 502)


def do_refresh_all_cookies(force, *, read_only=False):
    with status_refresh_lock:
        checked = LAST_STATUS_REFRESH_ALL_COOKIES
        if not force and checked['USER_STATUS'] is not None and (not read_only or checked.get('READ_ONLY')):
            if (datetime.now() - checked['TIME']).total_seconds() < 30:
                return list_users_status_from_memory()
        if read_only:
            accounts = user.read_console_accounts()
        else:
            accounts = {
                uid: {'status': status} for uid, status in refresh_cookies_safely(display_score=True).items()
            }
        accounts = learning_tasks.describe_accounts(accounts)
        accounts = control_service.describe_learning_status(accounts)
        UserInfo.query.delete()
        for uid, account in accounts.items():
            web_db.session.add(UserInfo(uid, account['status'], details=account.get('details')))
        web_db.session.commit()
        checked.update(TIME=datetime.now(), USER_STATUS=accounts, READ_ONLY=read_only)
        return list_users_status_from_memory()


@app.route('/api/add')
def add():
    global login_started_at
    if not login_lock.acquire(blocking=False):
        return resp_err('已有扫码登录请求，请等待该请求结束。', 409)
    login_started_at = datetime.now()
    try:
        return add_user()
    finally:
        login_started_at = None
        login_lock.release()


def add_user():
    filename = os.path.join('user', 'user_status.json')
    if not os.path.exists(filename):
        user.get_user_status()
    new = []
    bad_file_flag=False
    error_line_index = 8
    with open(filename, 'r', encoding='utf-8') as conf:
        for line in conf:
            new.append(line)
        # 保险起见，判断两次
        if (len(new) > error_line_index + 1
                and '"0":"default"' in new[error_line_index-1]
                and '},' in new[error_line_index+1]):
            bad_file_flag=True
            print("================================================")
            print("检测到文件出现问题~~~")
            print("正在冒死修复", filename)
            # print(new[error_line_index-1])
            # 一般错误为'        "0":"default"\n'
            new[error_line_index-1] = new[error_line_index-1][:-1]+',\n'
            new[error_line_index] = ''
            new[error_line_index+1] = ''

    if bad_file_flag:
        with open(filename, 'w', encoding='utf-8') as conf:
            for line in new:
                conf.write(line)
            print("修复完毕~~~")
            print("================================================")

    try:
        uid = pdl.add_user(standard_browser=True)
    except TimeoutError as error:
        return resp_err(str(error), 504)
    except SystemExit:
        # 命令行登录超时会退出，网页上需要给用户一个可重试的响应。
        uid = None
    if not uid:
        return resp_err('扫码登录未完成，请重新添加账号')
    try:
        do_refresh_all_cookies(force=True, read_only=True)
    except Exception as error:
        app.logger.warning('扫码后读取积分失败 (%s)', type(error).__name__)
        return web_log_and_resp_ok('扫码登录成功，积分暂未取回。')
    return web_log_and_resp_ok('扫码登录成功。')


@app.route('/api/learn')
def learn():
    return web_log_and_resp_ok(control_service.start_learning())


@app.route('/api/learn_by_nick_name/<nick_name>')
def learn_by_nick_name(nick_name):
    return web_log_and_resp_ok(control_service.start_learning(nick_name=nick_name))


@app.route('/api/learn_by_uid/<uid>')
def learn_by_uid(uid):
    return web_log_and_resp_ok(control_service.start_learning(uid=uid))


@app.route('/api/list_user')
def list_user():
    return resp_ok(user.list_user(printing=False))


@app.route('/api/remove_cookie/<uid>', methods=['GET', 'POST'])
def remove_cookie(uid):
    with status_refresh_lock:
        user.remove_cookie(uid)
        UserInfo.query.filter_by(uid=uid).delete()
        web_db.session.commit()
        LAST_STATUS_REFRESH_ALL_COOKIES['USER_STATUS'] = None
    msg = '已退出账号。'
    web_log(msg)
    return resp_models_ok(WebMessage(msg))


@app.route('/api/list_qrurls')
def list_qrurls():
    qrurls = web_db.session.query(WebQrUrl).all()
    active = []
    now = datetime.now()
    for qrurl in qrurls:
        if (now - qrurl.timestamp).total_seconds() > 300:
            web_db.session.delete(qrurl)
        else:
            active.append(qrurl)
    web_db.session.commit()
    response = resp_models_ok(active)
    response['login_pending'] = login_lock.locked()
    return response


@app.route('/api/list_messages')
def list_messages():
    messages = web_db.session.query(WebMessage).all()
    # print(
    #     '消息:', [(datetime.now() - message.timestamp).seconds for message in messages])
    for message in messages:
        # print('--------------------------------\n分：{}\n--------------------------------'.format(
        #     (datetime.now() - message.timestamp).seconds/60))
        if (datetime.now() - message.timestamp).seconds > 300:
            # web_log('超时，消息已被移除: {} - {}'.format(message.id, message.timestamp))
            web_db.session.delete(message)
    web_db.session.commit()
    return resp_models_ok(messages)


if __name__ == "__main__":
    CORS(app, supports_credentials=True)
    app.run(host='0.0.0.0', port='80', debug=True)
