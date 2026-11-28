import base64
import pickle
import time

from pdlearn.mydriver import Mydriver


DEFAULT_LIVE_TIME = 6.0


def decode_cookies(encoded):
    return pickle.loads(base64.b64decode(encoded))


def token_expiry(cookies):
    token = next((item for item in reversed(cookies) if item.get('name') == 'token'), {})
    try:
        return int(token['expiry'])
    except (KeyError, TypeError, ValueError):
        return None


def refresh_if_needed(cookies, live_time=DEFAULT_LIVE_TIME, *, now=None, driver_factory=Mydriver):
    expiry = token_expiry(cookies)
    if expiry is None:
        return cookies, 'unknown'
    remaining = (expiry - int(now if now is not None else time.time())) / 3600
    if remaining < 0:
        return cookies, 'expired'
    if remaining > live_time:
        return cookies, 'valid'

    driver = driver_factory(nohead=False)
    try:
        driver.get_url('https://www.xuexi.cn/notFound.html')
        driver.set_cookies(cookies)
        driver.get_url('https://pc.xuexi.cn/points/my-points.html')
        refreshed = driver.get_cookies()
    finally:
        driver.quit()

    refreshed_expiry = token_expiry(refreshed)
    if refreshed_expiry is None or refreshed_expiry < expiry:
        return cookies, 'refresh_failed'
    return refreshed, 'refreshed'
