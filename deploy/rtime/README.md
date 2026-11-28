01控制台部署

运行目录示例为`/opt/qingguo-helper`，默认入口是`http://127.0.0.1:9980/`，需要外部访问时用`TECHXUEXI_BIND_ADDRESS`改监听地址。镜像面向Linux amd64，Compose是统一启动入口。

日常使用

serve.py关闭调试器并每15分钟检查一次登录状态，剩余约6小时以内开始刷新，关闭控制台页面后也会继续。只有新会话不短于原会话时才保存，刷新失败保留原记录并重试。该机制只延长平台允许的滑动会话，不修改本地Cookie过期时间。

1. 在右侧「扫码登录」点「添加用户」，用学习强国App扫码。等待扫码时可以刷新页面继续查看这一轮二维码。
2. 点「刷新状态」读取今日和累计积分。「积分分类」逐项展示平台返回的分数和上限，可切换账号或筛选未达上限的项目。分类显示范围随平台返回而定。
3. 「账号状态」显示实际到期时间，剩余1小时以内提示扫码。会话到期后可重新扫码。「退出」移除本地会话，「近期消息」显示最近五分钟的操作反馈。

构建与启动

项目的`state`目录单独挂载到容器。登录会话保存在这里，更新镜像时使用同一个挂载。交接代码时用Git传输已跟踪文件。

```bash
cd /opt/qingguo-helper
export TECHXUEXI_IMAGE_TAG="$(git rev-parse --short HEAD)"
mkdir -p state
chmod 700 state
docker compose -f deploy/rtime/compose.yaml config --quiet
DOCKER_BUILDKIT=0 docker compose -f deploy/rtime/compose.yaml build
docker compose -f deploy/rtime/compose.yaml up -d --no-build --wait
curl --fail http://127.0.0.1:9980/api/now
```

构建参数把Git版本写入镜像和控制台。依赖沿[固定基础镜像和Python约束](Dockerfile)安装；Chrome for Testing与ChromeDriver固定为158.0.8127.88，使用真实UA和CDP恢复Cookie。默认绑定地址和端口可以通过`TECHXUEXI_BIND_ADDRESS`和`TECHXUEXI_PORT`调整。端口诊断以Compose的`ps`和实际HTTP请求为准。

回退时使用已保留的上一版本镜像标签。确认标签后，在同一目录执行以下命令。示例中的`629d264`是本次积分分类上线前的版本。

```bash
TECHXUEXI_IMAGE_TAG=629d264 docker compose -f deploy/rtime/compose.yaml up -d --no-build --pull never --wait
```

维护入口

- 页面、样式和交互分别在`SourcePackages/static/index.html`、`console.css`和`console.js`。页面可见时读取控制台快照，等待扫码时加快轮询。
- `SourcePackages/webserverListener.py`提供快照和积分查询入口。积分查询使用当前有效会话，已过期的账号保留在列表供重新扫码。
- [运行与维护](../../docs/operations.md)记录配置、会话续期、答题与排错。
