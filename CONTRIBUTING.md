# 贡献指南

感谢参与。本项目是 TechXueXi 的维护分支，改动请尽量小而可验证。

## 提交前

1. 基于最新 `main` 开分支：`git checkout -b <描述> origin/main`。
2. 只改和问题相关的文件，不提交 `state/`、`SourcePackages/user/`、Cookie、二维码、日志。
3. 跑回归：

```bash
python -X utf8 -m unittest discover -s tests -v
```

4. 改了 Compose 或 Dockerfile 时再跑：

```bash
docker compose -f deploy/rtime/compose.yaml config --quiet
```

## 提交信息

用一句话说明改了什么，必要时在正文写验证方式和限制。不要写真实姓名、邮箱以外的个人信息。

## Pull Request

- 说明问题、改动点、验证命令与输出。
- 涉及答题、会话或部署的改动，注明是否在真实账号上验证过；没有验证就写清楚“未实测”。
- 上游同步的改动请注明来源提交。

## 许可

贡献的代码按 LGPL-3.0 发布，提交即表示同意。
