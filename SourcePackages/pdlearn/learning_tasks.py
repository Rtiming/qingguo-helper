from pdlearn import globalvar
from pdlearn import threads
from pdlearn.answer_question import daily, weekly, zhuanxiang
from pdlearn.article_video import article, video
from pdlearn.challenge import challenge
from pdlearn.const import const


TASKS = {
    'article': {
        'title': '阅读文章',
        'aliases': ('选读文章', '我要选读文章', '阅读文章', '文章学习时长'),
        'handler': article,
        'score_keys': ('article_num', 'article_time'),
    },
    'video': {
        'title': '视听学习',
        'aliases': ('视听学习', '观看视频', '视听学习时长'),
        'handler': video,
        'score_keys': ('video_num', 'video_time'),
    },
    'daily': {
        'title': '每日答题',
        'aliases': ('每日答题',),
        'handler': daily,
        'score_keys': ('daily',),
    },
    'weekly': {
        'title': '每周答题',
        'aliases': ('每周答题',),
        'handler': weekly,
        'score_keys': ('weekly',),
    },
    'zhuanxiang': {
        'title': '专项答题',
        'aliases': ('专项答题',),
        'handler': zhuanxiang,
        'score_keys': ('zhuanxiang',),
    },
    'challenge': {
        'title': '挑战答题',
        'aliases': ('挑战答题',),
        'handler': challenge,
        'score_keys': ('challenge',),
    },
}

LIMITS = {
    'article_num': const.article_num_all,
    'article_time': const.article_time_all,
    'video_num': const.video_num_all,
    'video_time': const.video_time_all,
    'daily': const.daily_all,
    'weekly': const.weekly_all,
    'zhuanxiang': const.zhuanxiang_all,
    'challenge': 10,
}

UNIMPLEMENTED_TITLES = (
    '四人赛', '双人对战', '订阅', '发表观点', '本地频道',
)


def needs_run(task_key, scores):
    if task_key == 'challenge' and not scores.get('_challenge_available'):
        return False
    return any(
        scores.get(score_key, 0) < LIMITS[score_key]
        for score_key in TASKS[task_key]['score_keys']
    )


def run_tasks(uid, cookies, scores, nohead, lock, article_index, video_index,
              *, content=True, quizzes=True):
    indexes = {'article': article_index, 'video': video_index}
    content_threads = []
    if content:
        for task_key in ('article', 'video'):
            if needs_run(task_key, scores):
                thread = threads.MyThread(
                    TASKS[task_key]['title'], TASKS[task_key]['handler'],
                    uid, cookies, indexes[task_key], scores, lock=lock)
                content_threads.append(thread)
                thread.start()
    for thread in content_threads:
        thread.join()

    if quizzes:
        for task_key in ('daily', 'weekly', 'zhuanxiang', 'challenge'):
            if not needs_run(task_key, scores):
                continue
            if task_key == 'zhuanxiang' and nohead and not globalvar.zhuanxiang:
                continue
            print('开始{}……'.format(TASKS[task_key]['title']))
            TASKS[task_key]['handler'](cookies, scores)


def capability_for_title(title):
    normalized = (title or '').strip()
    if normalized == '登录':
        return {'supported': True, 'label': '自动完成'}
    for task in TASKS.values():
        if any(alias in normalized for alias in task['aliases']):
            return {'supported': True, 'label': '可自动学习'}
    if any(alias in normalized for alias in UNIMPLEMENTED_TITLES):
        return {'supported': False, 'label': '未接入'}
    return {'supported': False, 'label': '未接入'}


def describe_categories(categories):
    described = []
    for category in categories:
        item = dict(category)
        item['capability'] = capability_for_title(item.get('title'))
        described.append(item)
    return described


def describe_accounts(accounts):
    described = {}
    for uid, account in accounts.items():
        item = dict(account)
        details = dict(item.get('details') or {})
        points = details.get('points')
        if points and points.get('categories') is not None:
            points = dict(points)
            points['categories'] = describe_categories(points['categories'])
            details['points'] = points
        item['details'] = details
        described[uid] = item
    return described
