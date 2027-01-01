# 五平台精简订阅

从 [qist/tvbox](https://github.com/qist/tvbox) 的 `js.json` 筛选腾讯、爱奇艺、优酷、芒果 TV、哔哩影视。只同步配置，不复制或执行上游爬虫、不托管视频。

## 导入映匣 / TVBox

订阅地址：

```text
https://raw.githubusercontent.com/Nshandeshu/tvbox-five-platforms/main/five-platforms.json
```

GitHub 直连不通时可尝试第三方镜像（需自行信任镜像服务）：

```text
https://gh-proxy.org/https://raw.githubusercontent.com/Nshandeshu/tvbox-five-platforms/main/five-platforms.json
```

订阅保留 5 个独立站点，不会变成一个站点内的五个平台分类：

| 平台 | 上游站点 key |
| --- | --- |
| 腾讯视频 | `drpy_js_腾云驾雾` |
| 爱奇艺 | `drpy_js_奇珍异兽` |
| 优酷 | `drpy_js_优酷` |
| 芒果 TV | `drpy_js_百忙无果` |
| B站影视 | `drpy_js_哔哩影视` |

**这是配置可获取性与筛选自动化，不是播放可用性保证。** 本项目未完成映匣内五平台全流程播放测试。上游 JS 运行时、登录要求、地区限制和播放解析仍决定能否使用；腾讯独立分类此前一次接口探测返回过业务错误。

## 如何更新

- 每 **4 天**同步一次上游，计划时间为 **北京时间 08:23（UTC 00:23）**。以 2027-01-01 为基准，每隔 4 个 UTC 日同步，不会在跨月时缩短间隔。GitHub 定时任务可能延迟或漏跑。
- GitHub cron 不支持连续跨月的四天周期，因此工作流每天做一次轻量日期判断；只有到同步日才运行测试并拉取上游，其他日期跳过更新任务。
- 修改 `selection.json`、脚本或工作流会自动更新；也能在 **Actions → Update five-platform subscription → Run workflow** 手动运行。
- 按 key 筛选，按名单顺序输出；相对脚本地址改为上游完整 URL。脚本内部的相对 import 仍以其上游脚本地址解析。
- 保留上游的 `spider`（含 MD5 后缀）和 `flags`；去掉其余站点、直播、壁纸、DNS、规则、广告设置和第三方解析。`parses` 默认为空，请在客户端配置你信任且有权使用的播放方式。
- 上游访问失败、配置异常、目标站点缺失或重复时任务失败，原订阅不被覆盖。可在 Actions 查看错误，并在 GitHub 通知设置中开启失败通知。
- 没有选中内容变化时不提交。只要上游脚本地址不变，客户端重新加载就能获取脚本更新；脚本缓存、配置刷新由客户端决定。
- 公开仓库的定时工作流可能在 60 天无仓库活动后被 GitHub 停用，需要到 Actions 重新启用。首次发布后也请确认 Actions 没有被账号或组织策略禁用。

## 修改保留名单

编辑 `selection.json` 的 `site_keys` 即可。以实际站点 key 为准，不使用显示名称模糊匹配。想额外保留聚合入口，可加入 `drpy_js_360影视`。

复制本仓库自用时，将上面的 `Nshandeshu/tvbox-five-platforms` 改为自己的用户名/仓库名。默认工作流使用内置 `GITHUB_TOKEN` 提交，不需要配置个人访问令牌。

## 本地运行与测试

只需 Python 3.10+ 标准库，无第三方依赖：

```sh
python3 -m unittest discover -s tests -v
python3 scripts/update.py
```

脚本严格读取 JSON；上游改成 JSONC 等格式时会报错而不是擅自执行代码。输出经过基础凭证字段与 URL 参数检查，但不是完整的安全审计。不要把私人 Cookie、Token、密码、解析 Key 放进公开仓库；客户端运行上游脚本仍需自行信任维护者。本项目引用上游 JAR/JS，不对其安全性作背书。

请仅使用你有权访问的内容，并遵守平台条款与当地法律。上游删除或迁移文件仍会影响使用；本项目不是上游代码的完整镜像。
