from pdlearn import globalvar, scheduler
from webserverListener import app, start_cookie_keepalive


if __name__ == "__main__":
    # 控制台入口也要初始化全局配置，否则续期线程会把 Chrome 当有头模式启动。
    globalvar.init_global()
    start_cookie_keepalive()
    scheduler.start_scheduler()
    app.run(host="0.0.0.0", port=80, debug=False, threaded=True)
