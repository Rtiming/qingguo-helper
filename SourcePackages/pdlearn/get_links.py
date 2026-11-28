from urllib.parse import urlparse

import requests


ARTICLE_FEEDS = ('1ap1igfgdn2', '1jscb6pu1n2')
VIDEO_FEEDS = ('1742g60067k', '3o3ufqgl8rsn')
VIDEO_ITEM_TYPES = ('kVideo', 'kPureVideo')


def public_feed(feed):
    if feed not in ARTICLE_FEEDS + VIDEO_FEEDS:
        raise ValueError('未知的公开内容源')
    response = requests.get(
        'https://www.xuexi.cn/lgdata/{}.json'.format(feed),
        headers={'User-Agent': 'Mozilla/5.0'},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def links_from_feed(rows, video=False, limit=500):
    if not isinstance(rows, list):
        raise ValueError('内容列表不是JSON数组')
    rows = sorted(
        (row for row in rows if isinstance(row, dict)),
        key=lambda row: str(row.get('publishTime', '')),
        reverse=True,
    )
    links = []
    seen = set()
    for row in rows:
        if video and row.get('itemType') not in VIDEO_ITEM_TYPES:
            continue
        if not video and row.get('itemType') in VIDEO_ITEM_TYPES:
            continue
        url = row.get('url') or row.get('static_page_url') or ''
        parsed = urlparse(url)
        if parsed.scheme not in ('http', 'https') or not (
                parsed.hostname == 'xuexi.cn' or
                (parsed.hostname or '').endswith('.xuexi.cn')):
            continue
        url = url.replace('http://', 'https://', 1)
        if url not in seen:
            seen.add(url)
            links.append(url)
        if len(links) >= limit:
            break
    return links


def _get_links(feeds, video=False):
    errors = []
    for feed in feeds:
        try:
            links = links_from_feed(public_feed(feed), video=video)
            if links:
                return links
            errors.append(feed + '：没有有效内容')
        except (requests.RequestException, ValueError, RuntimeError, OSError) as exc:
            errors.append(feed + '：' + str(exc))
    raise RuntimeError('获取当前内容列表失败：' + '；'.join(errors))


def get_article_links():
    return _get_links(ARTICLE_FEEDS)


def get_video_links():
    return _get_links(VIDEO_FEEDS, video=True)
