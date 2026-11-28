from pickle import TRUE
from math import isfinite
from pdlearn import globalvar
import requests
from requests.cookies import RequestsCookieJar
import json
from pdlearn import color
from pdlearn import file
from pdlearn.const import const
import threading
import time
import datetime


# 总积分
# https://pc-api.xuexi.cn/open/api/score/get?_t=1608769882241
# 今日积分
# https://pc-api.xuexi.cn/open/api/score/today/query


def handle_score_color(score, full_score, colorful=True):
    if int(score) < int(full_score) and colorful:
        return color.red(str(score))+" / "+str(full_score)
    else:
        return str(score)+" / "+str(full_score)


def show_score(cookies):
    userId, total, scores, userName = get_score(cookies)
    print(userName+" 当前学 xi 总积分：" + str(total) +
          "\t" + "今日得分：" + str(scores["today"]))
    print("阅读文章:", handle_score_color(scores["article_num"], const.article_num_all), ",",
          "观看视频:", handle_score_color(
              scores["video_num"], const.video_num_all), ",",
          "文章时长:", handle_score_color(
              scores["article_time"], const.article_time_all), ",",
          "视频时长:", handle_score_color(
              scores["video_time"], const.video_time_all), ",",
          "\n每日登陆:", handle_score_color(scores["login"], const.login_all), ",",
          "每日答题:", handle_score_color(scores["daily"], const.daily_all), ",",
          "每周答题:", handle_score_color(scores["weekly"], const.weekly_all), ",",
          "专项答题:", handle_score_color(scores["zhuanxiang"], const.zhuanxiang_all))
    return total, scores


def show_scorePush(cookies, chat_id=None):
    userId, total, scores, userName = get_score(cookies)
    globalvar.pushprint(userName+" 当前学 xi 总积分：" + str(total) + "\t" + "今日得分：" + str(scores["today"]) +
                        "\n阅读文章:" + handle_score_color(scores["article_num"], const.article_num_all, False) + "," +
                        "观看视频:" + handle_score_color(scores["video_num"], const.video_num_all, False) + "," +
                        "文章时长:" + handle_score_color(scores["article_time"], const.article_time_all, False) + "," +
                        "视频时长:" + handle_score_color(scores["video_time"], const.video_time_all, False) + "," +
                        "\n每日登陆:" + handle_score_color(scores["login"], const.login_all, False) + "," +
                        "每日答题:" + handle_score_color(scores["daily"], const.daily_all, False) + "," +
                        "每周答题:" + handle_score_color(scores["weekly"], const.weekly_all, False) + "," +
                        "专项答题:" + handle_score_color(scores["zhuanxiang"], const.zhuanxiang_all, False), chat_id)
    return total, scores


class ScoreSessionExpired(RuntimeError):
    """平台拒绝了当前的积分查询会话。"""


def _fetch_score_report(cookies, timeout):
    jar = RequestsCookieJar()
    for cookie in cookies:
        jar.set(cookie['name'], cookie['value'])
    timestamp = int(round(time.time() * 1000))
    options = {'cookies': jar, 'headers': {'Cache-Control': 'no-cache'}, 'timeout': timeout}
    response = requests.get(
        "https://pc-proxy-api.xuexi.cn/delegate/score/get?_t=%d" % timestamp, **options)
    if response.status_code in (401, 403):
        raise ScoreSessionExpired()
    response.raise_for_status()
    total = response.json().get("data")
    if not total:
        raise ScoreSessionExpired()

    response = requests.get("https://pc-api.xuexi.cn/open/api/user/info", **options)
    if response.status_code in (401, 403):
        raise ScoreSessionExpired()
    response.raise_for_status()
    account = response.json()["data"]
    response = requests.get(
        "https://pc-proxy-api.xuexi.cn/delegate/score/days/listScoreProgress?sence=score&deviceType=2",
        **options)
    if response.status_code in (401, 403):
        raise ScoreSessionExpired()
    response.raise_for_status()
    return account, total["score"], response.json()["data"]


def _score_value(value):
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not isfinite(value) or value < 0:
        return None
    return int(value) if value.is_integer() else value


def _score_categories(progress):
    if not isinstance(progress, list):
        return []
    categories = []
    for entry in progress:
        if not isinstance(entry, dict):
            continue
        title = entry.get("title")
        if isinstance(title, str) and title.strip():
            categories.append({
                "title": title.strip(),
                "earned": _score_value(entry.get("currentScore")),
                "limit": _score_value(entry.get("dayMaxScore")),
            })
    return categories


def read_points_report(cookies, *, timeout=4):
    account, total, daily = _fetch_score_report(cookies, timeout)
    return str(account["uid"]), account.get("nick"), {
        "today": _score_value(daily.get("totalScore")),
        "total": _score_value(total),
        "categories": _score_categories(daily.get("taskProgress")),
    }


def get_score(cookies, *, timeout=None):
    chat_id = None
    th_name = threading.current_thread().name
    if "开始学xi" in th_name:
        chat_id = th_name[:th_name.index("开始学xi")]
    requests.adapters.DEFAULT_RETRIES = 5
    try:
        account, total, dayScoreDtos = _fetch_score_report(cookies, timeout)
    except ScoreSessionExpired:
        globalvar.pushprint("cookie过期，请重新登录", chat_id)
        if chat_id:
            remove_cookie(chat_id)
        raise
    total = int(total)
    userId = account["uid"]
    userName = account["nick"]
    today = dayScoreDtos["totalScore"]
    rule_list = [1, 2, 9, 1002, 1003, 6, 5, 4]
    score_list = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]  # 长度为十
    for i in dayScoreDtos["taskProgress"]:
        for j in range(len(rule_list)):
            if str(rule_list[j]) in i["taskCode"]:
                score_list[j] = int(
                    int(i["currentScore"])/len(i["taskCode"]))
    # 阅读文章，视听学 xi ，登录，文章时长，视听学 xi 时长，每日答题，每周答题，专项答题
    scores = {}
    scores["article_num"] = score_list[0]  # 0阅读文章
    scores["video_num"] = score_list[1]  # 1视听学 xi
    scores["login"] = score_list[2]  # 7登录
    scores["article_time"] = score_list[3]  # 6文章时长
    scores["video_time"] = score_list[4]  # 5视听学 xi 时长
    scores["daily"] = score_list[5]  # 2每日答题
    scores["weekly"] = score_list[6]  # 3每周答题
    scores["zhuanxiang"] = score_list[7]  # 4专项答题
    scores["challenge"] = 0
    scores["_challenge_available"] = False
    for entry in dayScoreDtos["taskProgress"]:
        if "挑战答题" in entry.get("title", ""):
            scores["challenge"] = int(entry.get("currentScore") or 0)
            scores["_challenge_available"] = True

    scores["today"] = today         # 8今日得分
    return userId, total, scores, userName


def remove_cookie(uid):
    template_json_str = '''{}'''
    cookies_json_obj = file.get_json_data(
        "user/cookies.json", template_json_str)
    cookies_json_obj.pop(str(uid))
    file.save_json_data("user/cookies.json", cookies_json_obj)
