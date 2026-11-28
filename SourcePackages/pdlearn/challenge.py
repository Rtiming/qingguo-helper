from selenium.common.exceptions import TimeoutException

from pdlearn.answer_question import answer_question


CATEGORY_XPATH = '//*[@id="app"]/div/div[2]/div/div[4]/div[1]/div[1]'


def open_challenge(driver):
    entries = driver.driver.find_elements_by_xpath("//*[normalize-space(text())='挑战答题']")
    for entry in entries:
        if entry.is_displayed():
            entry.click()
            return
    raise TimeoutException('当前积分页没有可用的挑战答题入口')


def challenge(cookies, scores, driver_default=None):
    scores = dict(scores)
    scores['challenge'] = scores.get('challenge', 0)
    answer_question(
        'challenge', cookies, scores, 10, None, CATEGORY_XPATH,
        driver_default=driver_default,
    )
