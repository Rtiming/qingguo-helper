# 运行与维护

## 目录与状态

- `SourcePackages/`：控制台与自动化代码；容器入口是 `deploy/rtime/serve.py`，本地入口是 `tools/local/run.py`。
- `deploy/rtime/`：Dockerfile、Compose、部署说明。
- `state/`：运行数据，挂载进容器的 `/xuexi/user`。里面有账号 Cookie、用户配置和自动化产物，**不要提交**。

## 启动

```bash
mkdir -p state && chmod 700 state
docker compose -f deploy/rtime/compose.yaml build
docker compose -f deploy/rtime/compose.yaml up -d --no-build --wait
curl --fail http://127.0.0.1:9980/api/now
```

浏览器打开控制台，用学习强国 App 扫“添加用户”的二维码，然后点“一键学习”。内容学习都是无头浏览器，桌面上不会弹出学习强国页面。

## 配置

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `TECHXUEXI_BIND_ADDRESS` | `127.0.0.1` | 控制台监听地址。控制台没有登录鉴权，不要直接暴露到公网；远程访问请用 Tailscale、SSH 隧道或带认证的反向代理 |
| `TECHXUEXI_PORT` | `9980` | 控制台端口 |
| `TECHXUEXI_AUTO_LEARN` | `1` | 是否开启每日定时学习 |
| `TECHXUEXI_AUTO_LEARN_TIME` | `00:10` | 定时学习时间，容器时区 `Asia/Shanghai` |

定时学习的开关也可以在控制台页面直接切换，状态保存在 `state/auto_learn.json`。

## 会话

- 登录后平台下发 `token` Cookie，有效期约 12 小时；能否延长取决于平台的滑动窗口。
- 控制台每 15 分钟检查一次，剩余不足 6 小时时用无头浏览器续期；只有新到期时间不短于旧值才保存。
- 续期失败不影响已保存的会话，下一轮重试；平台要求重新扫码时，页面会提示“需要重新扫码”。

## 答题

- 每日答题走“我的积分”卡片的“去答题”，支持单选、多选、填空和点选填空。
- 点选填空按提示答案顺序点击词库；填空题按提示依次填入输入框。
- 提交遇到阿里云滑块时，用 CDP 可信事件加拟人轨迹拖动；失败三次记录并停止，不再空点按钮。
- 每周答题、专项答题、挑战答题是否有入口由平台当天决定，没有入口时任务会跳过。

## 排错

- 控制台打不开：先看容器是否 `healthy`，再确认端口映射和监听地址。
- 提示需要重新扫码：扫码后重新执行一键学习。
- 积分不涨：以平台“我的积分”页为准，控制台的评分数据来自平台接口。
- Chrome 启动失败：确认镜像内 Chrome 与 chromedriver 版本一致，`state/` 权限正确。
