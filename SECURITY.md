# 安全说明

## 不要提交账号数据

Docker 运行的 `state/` 和本地运行的 `SourcePackages/user/` 保存学习强国账号 Cookie、
用户配置和运行产物。仓库的 `.gitignore` 已经排除这两个目录，提交前请确认：

```bash
git status --short
git ls-files | grep -E "cookies|user_status|state/|SourcePackages/user"
```

出现账号相关文件时不要提交，也不要贴到 Issue 里。

## 报告问题

发现安全问题请通过仓库的 Security 页面私密报告，不要公开贴出 Cookie、
二维码链接、账号信息或服务器地址。

## 使用风险

本项目只做个人学习自动化，不保证平台接口长期稳定。账号安全、平台风控和
使用后果由使用者自行承担。
