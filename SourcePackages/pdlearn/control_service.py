import threading

import pandalearning as pdl
from pdlearn import user


RUNNING_LOCK = threading.Lock()
RUNNING_UIDS = set()
FAILED_UIDS = {}


def learning_candidates(nick_name=None, uid=None):
    candidates = []
    for candidate_uid, name in user.list_user(printing=False):
        if uid is not None and str(candidate_uid) != str(uid):
            continue
        if nick_name is not None and nick_name not in (candidate_uid, name):
            continue
        with RUNNING_LOCK:
            running = candidate_uid in RUNNING_UIDS
            failed = candidate_uid in FAILED_UIDS
        if running:
            status = 'running'
        elif failed:
            status = 'failed'
        else:
            status = 'ready' if user.get_cookie(candidate_uid) else 'needs_login'
        candidates.append({'uid': candidate_uid, 'name': name, 'status': status})
    return candidates


def _run_learning(uid, name):
    try:
        pdl.start_learn(uid, name)
    except Exception as error:
        with RUNNING_LOCK:
            FAILED_UIDS[uid] = str(error)
        print('学习任务执行失败：{}'.format(error))
    finally:
        with RUNNING_LOCK:
            RUNNING_UIDS.discard(uid)


def start_learning(nick_name=None, uid=None):
    candidates = learning_candidates(nick_name=nick_name, uid=uid)
    if not candidates:
        return '没有找到对应账号，请先扫码添加。'
    ready = [item for item in candidates if item['status'] == 'ready']
    running = [item for item in candidates if item['status'] == 'running']
    needs_login = [item for item in candidates if item['status'] == 'needs_login']
    failed = [item for item in candidates if item['status'] == 'failed']
    for item in ready:
        with RUNNING_LOCK:
            FAILED_UIDS.pop(item['uid'], None)
            RUNNING_UIDS.add(item['uid'])
        try:
            thread = pdl.threads.MyThread(
                item['uid'] + '开始学xi', _run_learning,
                item['uid'], item['name'], lock=False)
            thread.start()
        except Exception:
            with RUNNING_LOCK:
                RUNNING_UIDS.discard(item['uid'])
            raise
    parts = []
    if ready:
        parts.append('已启动{}个账号的学习'.format(len(ready)))
    if running:
        parts.append('{}个账号正在学习'.format(len(running)))
    if needs_login:
        parts.append('{}个账号需要重新扫码'.format(len(needs_login)))
    if failed:
        parts.append('{}个账号上次学习失败，可重试'.format(len(failed)))
    return '；'.join(parts) + '。'


def describe_learning_status(accounts):
    with RUNNING_LOCK:
        running = set(RUNNING_UIDS)
        failed = dict(FAILED_UIDS)
    described = {}
    for uid, account in accounts.items():
        item = dict(account)
        details = dict(item.get('details') or {})
        if uid in running:
            details['learning'] = {'state': 'running', 'label': '正在学习'}
        elif uid in failed:
            details['learning'] = {'state': 'failed', 'label': '学习失败，可重试'}
        item['details'] = details
        described[uid] = item
    return described
