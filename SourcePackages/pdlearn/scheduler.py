"""每日定时学习。

容器时区是 Asia/Shanghai，默认每天 00:10 触发一次一键学习；
开关和时间可以改，也可以由环境变量覆盖初始值。
"""
import json
import os
import threading
import time
from datetime import datetime, timedelta

from pdlearn import file

SETTINGS_PATH = 'user/auto_learn.json'
DEFAULT_TIME = os.getenv('TECHXUEXI_AUTO_LEARN_TIME', '00:10')
DEFAULT_ENABLED = os.getenv('TECHXUEXI_AUTO_LEARN', '1') != '0'
CHECK_INTERVAL = 20

_scheduler_thread = None
_scheduler_lock = threading.Lock()


def _read():
    try:
        with open(SETTINGS_PATH, encoding='utf-8') as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write(data):
    file.save_json_data(SETTINGS_PATH, data, sort_keys=False)


def settings():
    data = _read()
    return {
        'enabled': bool(data.get('enabled', DEFAULT_ENABLED)),
        'time': data.get('time') or DEFAULT_TIME,
        'last_run': data.get('last_run'),
    }


def set_enabled(enabled):
    data = _read()
    data['enabled'] = bool(enabled)
    data.setdefault('time', DEFAULT_TIME)
    _write(data)
    return detail()


def _parse_time(value):
    try:
        hour, minute = str(value).split(':')[:2]
        return int(hour), int(minute)
    except Exception:
        hour, minute = DEFAULT_TIME.split(':')
        return int(hour), int(minute)


def next_run(now=None):
    now = now or datetime.now()
    hour, minute = _parse_time(settings()['time'])
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target


def detail():
    config = settings()
    return {
        'enabled': config['enabled'],
        'time': config['time'],
        'last_run': config['last_run'],
        'next_run': next_run().strftime('%Y-%m-%d %H:%M') if config['enabled'] else None,
    }


def _run_once():
    from pdlearn import control_service, user
    try:
        # 先续一次会话，过期就交给控制台提示重扫，别带着旧 token 硬跑。
        user.refresh_all_cookies()
    except Exception as error:
        print('定时学习前续期失败：{}'.format(error))
    message = control_service.start_learning()
    print('定时学习：' + str(message))
    return message


def _should_run(now, config):
    if not config['enabled']:
        return False
    if config['last_run'] == now.strftime('%Y-%m-%d'):
        return False
    hour, minute = _parse_time(config['time'])
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return now >= target


def loop(stop_event=None):
    stop_event = stop_event or threading.Event()
    while not stop_event.is_set():
        try:
            config = settings()
            now = datetime.now()
            if _should_run(now, config):
                data = _read()
                data['last_run'] = now.strftime('%Y-%m-%d')
                data.setdefault('time', config['time'])
                data['enabled'] = config['enabled']
                _write(data)
                _run_once()
        except Exception as error:
            print('定时学习失败：{}'.format(error))
        stop_event.wait(CHECK_INTERVAL)


def start_scheduler():
    global _scheduler_thread
    with _scheduler_lock:
        if _scheduler_thread and _scheduler_thread.is_alive():
            return _scheduler_thread
        _scheduler_thread = threading.Thread(target=loop, name='auto-learn', daemon=True)
        _scheduler_thread.start()
        return _scheduler_thread
