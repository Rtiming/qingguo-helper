import base64
import importlib
import json
import os
import pickle
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'SourcePackages'
sys.path.insert(0, str(SOURCE))


class FileWriteTests(unittest.TestCase):
    def setUp(self):
        from pdlearn import file
        self.files = file
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'nested' / 'user' / 'status.json'

    def test_nested_paths_and_sort_order(self):
        self.files.save_json_data(str(self.path), {'z': '测试', 'a': 1}, sort_keys=False)
        text = self.path.read_text(encoding='utf-8')
        self.assertEqual(json.loads(text), {'z': '测试', 'a': 1})
        self.assertLess(text.index('z'), text.index('a'))

    def test_serialization_failure_preserves_previous_file(self):
        self.files.save_json_data(str(self.path), {'previous': True})
        before = self.path.read_bytes()
        with self.assertRaises(TypeError):
            self.files.save_json_data(str(self.path), {'invalid': object()})
        self.assertEqual(self.path.read_bytes(), before)

    def test_replace_failure_preserves_previous_file_and_removes_temporary(self):
        self.files.save_json_data(str(self.path), {'previous': True})
        before = self.path.read_bytes()
        with mock.patch.object(self.files.os, 'replace', side_effect=OSError('test')):
            with self.assertRaises(OSError):
                self.files.save_json_data(str(self.path), {'new': True})
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_text_write_replaces_complete_content(self):
        self.files.save_text_file(str(self.path), '第一版')
        self.files.save_text_file(str(self.path), '第二版')
        self.assertEqual(self.path.read_text(encoding='utf-8'), '第二版')


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.import_directory = tempfile.TemporaryDirectory()
        previous = Path.cwd()
        try:
            os.chdir(cls.import_directory.name)
            shutil.copytree(SOURCE / 'config', Path('config'))
            with mock.patch('pdlearn.boot.check_environment'):
                cls.web = importlib.import_module('webserverListener')
        finally:
            os.chdir(previous)
        cls.web.app.config['TESTING'] = True

    @classmethod
    def tearDownClass(cls):
        cls.import_directory.cleanup()

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.previous = Path.cwd()
        os.chdir(self.directory.name)
        self.context = self.web.app.app_context()
        self.context.push()
        self.web.web_db.drop_all()
        self.web.web_db.create_all()
        self.client = self.web.app.test_client()

    def tearDown(self):
        self.web.web_db.session.remove()
        self.context.pop()
        os.chdir(self.previous)
        self.directory.cleanup()

    def test_first_add_initializes_status_file(self):
        with mock.patch.object(self.web.pdl, 'add_user', return_value='123'), \
                mock.patch.object(self.web, 'do_refresh_all_cookies'):
            response = self.client.get('/api/add')
        self.assertEqual(response.status_code, 200)
        self.assertIn('last_userId', json.loads(Path('user/user_status.json').read_text('utf-8')))

    def test_short_existing_status_and_login_timeout(self):
        Path('user').mkdir()
        Path('user/user_status.json').write_text('{}\n', encoding='utf-8')
        with mock.patch.object(self.web.pdl, 'add_user', return_value=None), \
                mock.patch.object(self.web, 'do_refresh_all_cookies') as refresh:
            response = self.client.get('/api/add')
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json['code'], 500)
        refresh.assert_not_called()
        self.assertEqual(Path('user/user_status.json').read_text('utf-8'), '{}\n')

    def test_concurrent_login_request_gets_conflict(self):
        with self.web.login_lock, mock.patch.object(self.web.pdl, 'add_user') as add_user:
            response = self.client.get('/api/add')
        self.assertEqual(response.status_code, 409)
        self.assertIn('已有扫码登录请求', response.json['msg'])
        add_user.assert_not_called()

    def test_command_line_login_exit_returns_error_and_unlocks(self):
        with mock.patch.object(self.web.pdl, 'add_user', side_effect=SystemExit):
            response = self.client.get('/api/add')
        self.assertEqual(response.status_code, 500)
        self.assertIn('扫码登录未完成', response.json['msg'])
        self.assertFalse(self.web.login_lock.locked())

    def test_qr_page_timeout_explains_failure_and_releases_lock(self):
        with mock.patch.object(self.web.pdl, 'add_user', side_effect=TimeoutError('二维码未生成')) as add:
            response = self.client.get('/api/add')
        add.assert_called_once_with(standard_browser=True)
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json['msg'], '二维码未生成')
        self.assertFalse(self.web.login_lock.locked())

    def test_qr_status_shows_pending_and_excludes_expired_codes(self):
        self.client.get('/api/now')
        expired = self.web.WebQrUrl('expired')
        expired.timestamp = datetime.now() - timedelta(days=1, minutes=6)
        self.web.web_db.session.add_all([expired, self.web.WebQrUrl('current')])
        self.web.web_db.session.commit()
        with self.web.login_lock:
            response = self.client.get('/api/list_qrurls')
        self.assertTrue(response.json['login_pending'])
        self.assertEqual([row['url'] for row in response.json['data']], ['current'])

    def test_web_update_returns_selective_sync_instructions(self):
        with mock.patch.object(self.web.os, 'popen') as shell:
            response = self.client.get('/api/update?params=ignored')
        self.assertEqual(response.status_code, 200)
        self.assertIn('git sync', response.json['data'])
        shell.assert_not_called()

    def test_console_limits_login_challenge_to_current_request(self):
        self.client.get('/api/now')
        started = datetime.now() - timedelta(seconds=10)
        old_code = self.web.WebQrUrl('old-qr')
        old_code.timestamp = started - timedelta(seconds=20)
        old_link = self.web.WebMessage('https://login.xuexi.cn/demo?old=1')
        old_link.timestamp = old_code.timestamp
        self.web.web_db.session.add_all([
            old_code, old_link, self.web.WebQrUrl('current-qr'),
            self.web.WebMessage('https://login.xuexi.cn/demo?current=1'),
            self.web.WebMessage('普通消息'),
        ])
        self.web.web_db.session.commit()
        with mock.patch.object(self.web, 'login_started_at', started), self.web.login_lock:
            response = self.client.get('/api/console')
        self.assertEqual(response.headers.get('Cache-Control'), 'no-store')
        self.assertEqual(response.json['data']['login'], {
            'pending': True, 'qr': 'current-qr', 'url': 'https://login.xuexi.cn/demo?current=1',
        })
        self.assertEqual([entry['text'] for entry in response.json['data']['messages']], ['普通消息'])
        self.assertIsNone(self.client.get('/api/console').json['data']['login']['qr'])

    def test_console_refresh_reuses_recent_read(self):
        records = {'123': {'status': '测试', 'details': {
            'name': '测试', 'expires_at': 1800000000, 'session': 'active',
            'points': {'today': 14, 'total': 184, 'categories': []},
        }}}
        with mock.patch.dict(self.web.LAST_STATUS_REFRESH_ALL_COOKIES, USER_STATUS=None), \
                mock.patch.object(self.web.user, 'read_console_accounts', return_value=records) as refresh:
            first = self.client.post('/api/console/refresh')
            second = self.client.post('/api/console/refresh')
        refresh.assert_called_once_with()
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json['data'], second.json['data'])
        snapshot = self.client.get('/api/console').json['data']
        self.assertIsInstance(snapshot['epoch'], int)
        self.assertEqual(snapshot['accounts'][0]['details']['points']['total'], 184)

    def test_read_only_console_status_keeps_sessions_and_queries_score_once(self):
        base = int(datetime.now().timestamp())
        cookies = {
            uid: base64.b64encode(pickle.dumps([{'name': 'token', 'value': 'fixture', 'expiry': base + offset}])).decode()
            for uid, offset in [('active', 3000), ('expired', -3000)]
        }
        Path('user').mkdir()
        path = Path('user/cookies.json')
        path.write_text(json.dumps(cookies), encoding='utf-8')
        original = path.read_bytes()
        user = self.web.user
        report = {'today': 3, 'total': 12, 'categories': []}
        with mock.patch.object(user, 'Mydriver') as browser, \
                mock.patch.object(user.score, 'read_points_report', return_value=('active', '测试', report)) as score:
            accounts = user.read_console_accounts()
        self.assertIn('今日得分：3', accounts['active']['status'])
        self.assertEqual(accounts['active']['details']['expires_at'], base + 3000)
        self.assertEqual(accounts['expired']['details']['session'], 'expired')
        self.assertIsNone(accounts['expired']['details']['points'])
        self.assertEqual(path.read_bytes(), original)
        self.assertFalse(Path('user/user_status.json').exists())
        self.assertEqual(score.call_count, 1)
        browser.assert_not_called()

    def test_points_report_preserves_platform_total_and_dynamic_groups(self):
        score = self.web.user.score
        payload = {'totalScore': 14, 'taskProgress': [
            {'title': '选读文章', 'currentScore': 12, 'dayMaxScore': 12, 'taskCode': ['1', '1002']},
            {'title': '新增学习项目', 'currentScore': '1.5', 'dayMaxScore': '5', 'extra': 'ignore'},
            {'title': '上限待核', 'currentScore': 0, 'dayMaxScore': None},
        ]}
        with mock.patch.object(score, '_fetch_score_report', return_value=({'uid': 'sample'}, 184, payload)):
            _, _, report = score.read_points_report([])
        self.assertEqual(report, {'today': 14, 'total': 184, 'categories': [
            {'title': '选读文章', 'earned': 12, 'limit': 12},
            {'title': '新增学习项目', 'earned': 1.5, 'limit': 5},
            {'title': '上限待核', 'earned': 0, 'limit': None},
        ]})

    def test_control_page_scripts_are_served_locally(self):
        response = self.client.get('/', follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        scripts = re.findall(
            r'''<script\b[^>]*\bsrc\s*=\s*["']([^"']+)["']''',
            response.data.decode('utf-8'),
        )
        self.assertTrue(scripts)
        for source in scripts:
            with self.subTest(source=source):
                self.assertTrue(source.startswith('/static/'))
                self.assertEqual(self.client.get(source).status_code, 200)

    def test_one_click_learning_button_is_visible(self):
        response = self.client.get('/', follow_redirects=True)
        html = response.data.decode('utf-8')
        visible_html = re.sub(r'<!--.*?-->', '', html, flags=re.S)
        self.assertIn('data-action="learn-all">一键学习</button>', visible_html)
        script = self.client.get('/static/console/actions.js').data.decode('utf-8')
        self.assertIn('request("/api/learn"', script)

    def test_one_click_learning_accepts_a_single_user(self):
        with mock.patch.object(
                self.web.control_service, 'start_learning', return_value='已启动1个账号的学习。') as start:
            response = self.client.get('/api/learn')
        self.assertEqual(response.status_code, 200)
        start.assert_called_once_with()

    def test_cookie_keepalive_starts_only_once(self):
        thread = mock.Mock()
        thread.is_alive.return_value = True
        with mock.patch.object(self.web, 'COOKIE_KEEPALIVE_THREAD', None), \
                mock.patch.object(self.web.threading, 'Thread', return_value=thread) as factory:
            first = self.web.start_cookie_keepalive()
            second = self.web.start_cookie_keepalive()
        self.assertIs(first, thread)
        self.assertIs(second, thread)
        factory.assert_called_once()
        thread.start.assert_called_once_with()

    def test_cookie_keepalive_retries_after_error(self):
        stop_event = mock.Mock()
        stop_event.is_set.side_effect = [False, False, True]
        with mock.patch.object(
                self.web, 'refresh_cookies_safely',
                side_effect=[RuntimeError('test'), {}]) as refresh:
            self.web.cookie_keepalive_loop(stop_event)
        self.assertEqual(refresh.call_count, 2)
        self.assertEqual(stop_event.wait.call_count, 2)

    def test_task_registry_receives_saved_progress(self):
        cookies = [{'name': 'synthetic'}]
        scores = {'daily': 0, 'weekly': 0, 'zhuanxiang': 0}
        with mock.patch.object(self.web.pdl, 'get_argv', return_value=(True, True, 0, True)), \
                mock.patch.object(self.web.pdl.user, 'get_cookie', return_value=cookies), \
                mock.patch.object(self.web.pdl.user, 'get_article_index', return_value=2), \
                mock.patch.object(self.web.pdl.user, 'get_video_index', return_value=3) as video_index, \
                mock.patch.object(self.web.pdl, 'show_score', return_value=(0, scores)), \
                mock.patch.object(self.web.pdl, 'show_scorePush'), \
                mock.patch.object(self.web.pdl.gl, 'pushprint'), \
                mock.patch.object(self.web.pdl.learning_tasks, 'run_tasks') as run_tasks, \
                mock.patch.object(self.web.pdl.user, 'shutdown'):
            self.web.pdl.start_learn('123', 'test')
        video_index.assert_called_once_with('123')
        run_tasks.assert_called_once_with(
            '123', cookies, scores, True, True, 2, 3,
            content=True, quizzes=True,
        )


    def test_known_account_without_cookie_requires_login(self):
        Path('user').mkdir()
        Path('user/user_status.json').write_text(json.dumps({
            'last_userId': '123', 'userId_mapping': {'0': 'default', '123': '测试账号'},
        }), encoding='utf-8')
        Path('user/cookies.json').write_text('{}\n', encoding='utf-8')
        accounts = self.web.user.read_console_accounts(display_score=False)
        self.assertEqual(accounts['123']['details']['session'], 'logged_out')
        self.assertIn('需要重新扫码', accounts['123']['status'])
        self.assertIn('测试账号', accounts['123']['details']['name'])

    def test_learning_preflight_only_starts_valid_sessions(self):
        service = self.web.control_service
        thread = mock.Mock()
        with mock.patch.object(service.user, 'list_user', return_value=[('1', '有效'), ('2', '过期')]), \
                mock.patch.object(service.user, 'get_cookie', side_effect=lambda uid: [{'name': 'token'}] if uid == '1' else []), \
                mock.patch.object(service.pdl.threads, 'MyThread', return_value=thread), \
                mock.patch.object(service, 'RUNNING_UIDS', set()):
            result = service.start_learning()
        self.assertIn('已启动1个账号', result)
        self.assertIn('1个账号需要重新扫码', result)
        thread.start.assert_called_once_with()

    def test_learning_preflight_rejects_empty_sessions(self):
        service = self.web.control_service
        with mock.patch.object(service.user, 'list_user', return_value=[('2', '过期')]), \
                mock.patch.object(service.user, 'get_cookie', return_value=[]), \
                mock.patch.object(service.pdl.threads, 'MyThread') as factory, \
                mock.patch.object(service, 'RUNNING_UIDS', set()):
            result = service.start_learning()
        self.assertIn('需要重新扫码', result)
        factory.assert_not_called()

    def test_browser_is_closed_on_login_error(self):
        driver = mock.Mock()
        driver.login.side_effect = RuntimeError('test login error')
        with mock.patch.object(self.web.pdl, 'get_argv'), \
                mock.patch.object(self.web.pdl.gl, 'pushprint'), \
                mock.patch.object(self.web.pdl, 'Mydriver', return_value=driver):
            with self.assertRaisesRegex(RuntimeError, 'test login error'):
                self.web.pdl.add_user()
        driver.quit.assert_called_once()

    def test_add_user_returns_saved_uid(self):
        driver = mock.Mock()
        driver.login.return_value = [{'name': 'synthetic'}]
        with mock.patch.object(self.web.pdl, 'get_argv'), \
                mock.patch.object(self.web.pdl.gl, 'pushprint'), \
                mock.patch.object(self.web.pdl, 'Mydriver', return_value=driver), \
                mock.patch.object(self.web.pdl.user, 'save_cookies') as save, \
                mock.patch.object(self.web.pdl.user, 'get_userId', return_value='123'), \
                mock.patch.object(self.web.pdl.user, 'get_fullname', return_value='123_test'), \
                mock.patch.object(self.web.pdl.user, 'update_last_user'):
            uid = self.web.pdl.add_user()
        self.assertEqual(uid, '123')
        save.assert_called_once_with(driver.login.return_value)
        driver.quit.assert_called_once()


class ModuleTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.import_directory = tempfile.TemporaryDirectory()
        cls.previous = Path.cwd()
        os.chdir(cls.import_directory.name)
        shutil.copytree(SOURCE / 'config', Path('config'))

    @classmethod
    def tearDownClass(cls):
        os.chdir(cls.previous)
        cls.import_directory.cleanup()


class SessionManagerTests(ModuleTestCase):
    def setUp(self):
        from pdlearn import session_manager
        self.sessions = session_manager
        self.old = [{'name': 'token', 'value': 'old', 'expiry': 5000}]

    def test_missing_refreshed_token_preserves_original_session(self):
        driver = mock.Mock()
        driver.get_cookies.return_value = []
        refreshed, state = self.sessions.refresh_if_needed(
            self.old, now=1000, driver_factory=mock.Mock(return_value=driver))
        self.assertIs(refreshed, self.old)
        self.assertEqual(state, 'refresh_failed')
        driver.quit.assert_called_once_with()

    def test_shorter_refreshed_session_does_not_replace_original(self):
        driver = mock.Mock()
        driver.get_cookies.return_value = [{'name': 'token', 'value': 'new', 'expiry': 4000}]
        refreshed, state = self.sessions.refresh_if_needed(
            self.old, now=1000, driver_factory=mock.Mock(return_value=driver))
        self.assertIs(refreshed, self.old)
        self.assertEqual(state, 'refresh_failed')

    def test_longer_refreshed_session_is_accepted(self):
        driver = mock.Mock()
        driver.get_cookies.return_value = [{'name': 'token', 'value': 'new', 'expiry': 6000}]
        refreshed, state = self.sessions.refresh_if_needed(
            self.old, now=1000, driver_factory=mock.Mock(return_value=driver))
        self.assertEqual(state, 'refreshed')
        self.assertEqual(refreshed[0]['value'], 'new')

    def test_expired_session_does_not_launch_browser(self):
        factory = mock.Mock()
        refreshed, state = self.sessions.refresh_if_needed(
            self.old, now=6000, driver_factory=factory)
        self.assertIs(refreshed, self.old)
        self.assertEqual(state, 'expired')
        factory.assert_not_called()


class DriverAndContentTests(ModuleTestCase):
    def test_one_bad_cookie_does_not_block_remaining_cookies(self):
        from pdlearn.mydriver import Mydriver
        driver = mock.Mock()
        driver.execute_cdp_cmd.side_effect = [{'success': False}, {'success': True}]
        instance = object.__new__(Mydriver)
        instance.driver = driver
        cookies = [
            {'name': 'first', 'domain': '.xuexi.cn'},
            {'name': 'token', 'domain': 'pc.xuexi.cn'},
        ]
        self.assertEqual(instance.set_cookies(cookies), 1)
        self.assertEqual(driver.execute_cdp_cmd.call_count, 2)
        self.assertEqual(driver.execute_cdp_cmd.call_args.args[1]['name'], 'token')

    def test_article_stops_after_bounded_failed_attempts(self):
        from pdlearn import article_video
        driver = mock.Mock()
        scores = {'article_num': 0, 'article_time': 6}
        with mock.patch.object(article_video, 'Mydriver', return_value=driver), \
                mock.patch.object(article_video.get_links, 'get_article_links', return_value=['https://www.xuexi.cn/a', 'https://www.xuexi.cn/b', 'https://www.xuexi.cn/c']), \
                mock.patch.object(article_video, 'browse_once'), \
                mock.patch.object(article_video, 'show_score', return_value=(0, scores)), \
                mock.patch.object(article_video.time, 'sleep'), \
                mock.patch.object(article_video.user, 'save_article_index'):
            with self.assertRaisesRegex(RuntimeError, '没有积分变化'):
                article_video.article('123', [], 0, scores)
        self.assertEqual(driver.set_cookies.call_count, 1)
        driver.quit.assert_called_once_with()


class LearningTaskTests(ModuleTestCase):
    def setUp(self):
        from pdlearn import learning_tasks
        self.tasks = learning_tasks

    def test_completed_tasks_are_not_started(self):
        scores = {key: value for key, value in self.tasks.LIMITS.items()}
        with mock.patch.object(self.tasks.threads, 'MyThread') as factory:
            self.tasks.run_tasks('123', [], scores, True, False, 0, 0)
        factory.assert_not_called()

    def test_capabilities_match_platform_titles(self):
        self.assertTrue(self.tasks.capability_for_title('选读文章')['supported'])
        self.assertTrue(self.tasks.capability_for_title('每日答题')['supported'])
        self.assertEqual(self.tasks.capability_for_title('登录')['label'], '自动完成')
        self.assertFalse(self.tasks.capability_for_title('四人赛')['supported'])
        self.assertEqual(self.tasks.capability_for_title('四人赛')['label'], '未接入')

    def test_challenge_only_runs_when_platform_offers_it(self):
        self.assertFalse(self.tasks.needs_run('challenge', {'challenge': 0}))
        self.assertTrue(self.tasks.needs_run(
            'challenge', {'challenge': 0, '_challenge_available': True}))
        self.assertTrue(self.tasks.capability_for_title('挑战答题')['supported'])

    def test_score_reads_challenge_progress(self):
        from pdlearn import score
        payload = {'totalScore': 4, 'taskProgress': [
            {'title': '挑战答题', 'currentScore': 4, 'dayMaxScore': 10, 'taskCode': ['challenge']},
        ]}
        with mock.patch.object(score, '_fetch_score_report', return_value=({'uid': '1', 'nick': '测试'}, 100, payload)):
            _, _, scores, _ = score.get_score([])
        self.assertEqual(scores['challenge'], 4)
        self.assertTrue(scores['_challenge_available'])

    def test_failed_learning_is_reported(self):
        from pdlearn import control_service
        with mock.patch.object(control_service.pdl, 'start_learn', side_effect=RuntimeError('test')), \
                mock.patch.object(control_service, 'RUNNING_UIDS', set()), \
                mock.patch.object(control_service, 'FAILED_UIDS', {}):
            control_service._run_learning('1', '测试')
            accounts = control_service.describe_learning_status({'1': {'details': {}}})
        self.assertEqual(accounts['1']['details']['learning']['state'], 'failed')


class ContentSourceTests(unittest.TestCase):
    def setUp(self):
        from pdlearn import get_links
        self.links = get_links

    def test_links_are_filtered_normalized_and_deduplicated(self):
        rows = [
            {'publishTime': '2', 'itemType': 'kNews', 'url': 'https://www.xuexi.cn/a'},
            {'publishTime': '1', 'itemType': 'kReading', 'static_page_url': 'http://www.xuexi.cn/a'},
            {'publishTime': '3', 'itemType': 'kPureVideo', 'url': 'https://video.xuexi.cn/v'},
            {'publishTime': '4', 'itemType': 'kNews', 'url': 'https://example.com/not-xuexi'},
        ]
        self.assertEqual(self.links.links_from_feed(rows), ['https://www.xuexi.cn/a'])
        self.assertEqual(
            self.links.links_from_feed(rows, video=True),
            ['https://video.xuexi.cn/v'],
        )

    def test_content_source_falls_back_to_next_feed(self):
        rows = [{'itemType': 'kNews', 'url': 'https://www.xuexi.cn/a'}]
        with mock.patch.object(
                self.links, 'public_feed',
                side_effect=[RuntimeError('offline'), rows]) as feed:
            links = self.links._get_links(self.links.ARTICLE_FEEDS)
        self.assertEqual(links, ['https://www.xuexi.cn/a'])
        self.assertEqual(feed.call_count, 2)

    def test_public_feed_has_bounded_timeout(self):
        response = mock.Mock()
        response.json.return_value = []
        with mock.patch.object(self.links.requests, 'get', return_value=response) as get:
            self.links.public_feed(self.links.ARTICLE_FEEDS[0])
        self.assertEqual(get.call_args.kwargs['timeout'], 30)
        self.assertEqual(get.call_args.kwargs['headers']['User-Agent'], 'Mozilla/5.0')
        response.raise_for_status.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
