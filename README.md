# vertciti security-watch

vertciti.com 生产发布前运行的三道发布门禁脚本（敏感信息扫描、首页 200、390px 触控目标），给负责发布 vertciti.com 的维护者使用；任一门禁 FAIL 即停止发布。

| | |
|---|---|
| 状态 | 内部工具，维护中；尚无带版本号的发布（无 git tag）。CI 在 push 到 main 和 PR 时运行 ruff、pytest、`py_compile`、shellcheck；另有 CodeQL、dependency-review、gitleaks、Scorecard |
| 部署 | 不部署：在发布流水线或维护者本机运行。需要 bash、Python 3（CI 用 3.13）；门禁 3 需要 Playwright＋Chromium。脚本默认路径绑定维护者本机目录 |
| 在线演示 | 不适用 |
| 接口 | 命令行（bash 门禁脚本 · 只读 Python 审计脚本），以退出码表示通过/失败 |
| 许可证 | 专有，保留所有权利，VERTCITY LLC（[LICENSE](LICENSE)，法务裁定文本） |
| 语言 | 简体中文（安全、许可证段落附英文） |
| 联系 | 安全漏洞：[.github/SECURITY.md](.github/SECURITY.md) · 产品：[vertciti.com](https://vertciti.com) |

演示录屏（示意演示：门禁 1 通过 → 门禁 3 通过 → 混入假密钥后 FAIL 停发；该 GIF 与截图为合成示意图、非真实运行录制，真实录屏待重录）、架构图和门禁运行截图在
[docs/assets](docs/assets)；仓库已公开，演示图以链接形式给出、不内嵌。演示用的是假密钥（`ghp_fake…`），不含任何真实凭证。

## 概览

vertciti.com 每次生产发布前要过三道门禁，全部脚本化：敏感信息扫描、首页返回 200、390px 视口下的触控目标尺寸。
三道门禁是发布流水线的硬门，不是建议：脚本 FAIL 时 exit 1，发布必须停下，没有"这次先过"的开关。

门禁 1 退出码契约（流水线须分别处理，不得把 0 与 4 混同）：`0`=PASS（无命中，全量模式集）· `1`=FAIL · `2`=用法错误 · `3`=NON-BINDING（骨架运行、无 FAIL，不是放行）· `4`=WARN（仅 WARN 级命中，须人工复核后方可发布；此前与 PASS 同为 0）。优先级 1 > 3 > 4 > 0。`GATE_ALLOW_SKELETON=1` 的本地/测试运行：无命中 0、仅 WARN 4。
Gate 1 exit codes: 0 PASS, 1 FAIL, 2 usage error, 3 NON-BINDING (skeleton run), 4 WARN-only (manual review required; previously indistinguishable from PASS).
误报在 allowlist 里登记，而不是放宽扫描器。产品一页纸见 [docs/PRODUCT.md](docs/PRODUCT.md)。

## 能力一览

| # | 门禁 / 工具 | 脚本 | 判定 |
|---|---|---|---|
| 1 | 敏感信息扫描 | `security-watch/data-room-gate.sh [目录]` | 扫描目录内全部文件（不限 .txt）。FAIL：私钥 / `ghp_`、`sk-proj-`、`glpat-`、`npm_`、JWT、`aws_secret_access_key=`、Stripe `sk_test_`/`sk_live_`、Twilio `SK…`、SendGrid `SG.…`、Slack webhook URL、URL 与连接串内联口令（任意 scheme 的 `scheme://用户:口令@…`，如 `https://`、`postgres://`）等 token / 规则 2 停发字样 / 规则 1 封存日期及其各种写法 / 无法按文本扫描的文件（二进制、不可读）/ 目录为空。WARN（人工复核，exit 4）：口令赋值、邮箱地址。FAIL 级规则 1–4 另在解码视图上重跑：零宽字符、全角、HTML 实体、百分号编码、base64 以及拆行都不能藏住命中（需要 python3）。命中默认脱敏输出（`路径:行号` + 掩码/指纹），不回显明文；URL/连接串里的口令整段掩码，不保留首字符；指纹为完整 SHA-256，设 `GATE_FP_KEY` 则改用 HMAC-SHA256（无密钥时低熵内容的指纹可被持日志者离线猜测，allowlist 的 `fp:` 条目随之改用同一函数，换密钥须重新登记）。**过渡标注（中枢 2026-11-20 裁定）：打印 fp 的哈希输入是「行内容」，allowlist `fp:` 条目的哈希输入是「相对路径:行号:内容」，两面语义不同、不可互比、不可互抄（把打印 fp 抄进 allowlist 不会命中）；统一至「相对路径:行号:内容」并入批 2 与 ARCH-3 指纹重注册同批落码。**模式集装载严格校验：缺正文/空值/重复/未知条目、六规则与规则 5 排除清单不全即 exit 1。设 `GATE_JSON_OUT=<路径>` 另写机器可读运行记录（JSON：`run_id`、`gate_version`、结果、模式集/allowlist/脚本 sha256、被扫文件清单指纹、命中位置，不含命中内容） |
| 2 | 首页可访问 | `qa-gates/homepage-200-check.sh [URL]` | 站点自身返回的状态码非 200（含重定向、4xx/5xx、连接失败、超时）即 FAIL；目标主机解析到非公网地址（环回/私网/链路本地/元数据/CGNAT）或无法解析也 FAIL（出站校验 SEC-A2，见下） |
| 3 | 触控目标 | `qa-gates/touch-target-check.sh [URL]` | headless 渲染后量取所有可见可交互元素的 boundingBox，390px 视口下宽或高 < 44px 即 FAIL（WCAG 2.5.8）；纯文本内联链接豁免但留痕。页面返回非 2xx、出现 JS 报错或某条路由量不到任何可交互元素时也 FAIL；所有路由渲染出相同布局时 FAIL（路由表与站点不符，实际只测了一页），真实路由可经 `TOUCH_TARGET_ROUTES` 指定；环境变量未设时读脚本同目录的 `touch-target-routes.txt`（发布管线定版表，2026-10-27 按线上 sitemap 与首页链接面核定为 `/ /business/ /data-room/ /company/ /accessibility/ /contact/`），运行日志以 `[routes] source=` 标明实际生效来源；浏览器发出的每个请求都经出站校验，被拒即 FAIL（SEC-A2，见下） |
| — | 颜色审计 | `security-watch/color-audit.py` | 只读：提取首页内联 CSS 与 `style=` 中的全部色值并统计 |
| — | box-shadow 审计 | `security-watch/shadow-audit.py` | 只读：列出首页每条 box-shadow 声明的选择器、行号与取值 |
| — | allowlist | `security-watch/gate-allowlist.txt` | 门禁 1 的误报在这里登记：按 `文件:行号:精确内容`（或 `fp:` 指纹）逐实例登记，二进制文件以 `bin:路径:sha256` 登记，子串匹配已废止；部署侧登记为准，仓内文件只有格式说明；审计产物归档在 `security-watch/archive/` |

## 快速开始

```bash
cd vertciti-security-watch
bash security-watch/data-room-gate.sh --help        # 看门禁 1 的 FAIL/WARN 规则
bash security-watch/data-room-gate.sh ./data-room   # 骨架运行：无 FAIL 时 exit 3（NON-BINDING），不是放行；全量集下仅 WARN 为 exit 4
# 发布运行：GATE_PATTERN_FILE=<部署侧全量模式集> GATE_PATTERN_SHA256=<登记指纹> bash security-watch/data-room-gate.sh ./data-room
```

```bash
bash qa-gates/touch-target-check.sh https://vertciti.com/  # 门禁 3：390px 触控目标
bash qa-gates/homepage-200-check.sh https://vertciti.com/  # 门禁 2：首页 200
```

开发检查：

```bash
pip install --require-hashes -r requirements-dev.txt   # 与 CI 同一份哈希锁定的工具版本
ruff check .          # lint（规则见 ruff.toml）
python3 -m pytest -q  # 冒烟测试
```

CI 配置在 `.github/workflows/ci.yml`（ruff＋pytest、`py_compile`、shellcheck），gitleaks 密钥扫描在
`.github/workflows/gitleaks.yml`。

## 架构

```
vertciti-security-watch/
├── security-watch/   # 门禁 1（data-room-gate.sh）、allowlist、只读审计脚本与归档
├── qa-gates/         # 门禁 3（touch-target-check.sh，Playwright + Chromium）
├── tests/            # 审计脚本冒烟测试
└── docs/             # PRODUCT.md 与 assets
```

**出站校验（SOTA SEC-A2）**：门禁 2、3 的每一跳都先经 `qa-gates/egress_guard.py` 校验，目标主机的全部解析地址都必须是公网单播地址，连接后再核对实际连接地址（门禁 2 看 curl 的 `%{remote_ip}`，门禁 3 看 Playwright 的 `server_addr()`）。门禁 3 不让浏览器自己跟随重定向（Playwright 只拦截重定向链的第一跳）：导航被重定向即 FAIL，路由表须列最终地址；子资源的重定向逐跳校验后再取回。两道门禁都直连、不走代理，因为经代理时无法核对实际地址；只有代理出口的环境会 FAIL。`QA_EGRESS_ALLOW_HOSTS`（空格分隔的精确主机名或 IP）只供本仓测试在 127.0.0.1 上起夹具用，每次豁免都会打印 `[egress]` 行。门禁 2 需要 `python3`（可经 `HOMEPAGE_CHECK_PYTHON` 指定）。

**运行记录与 SLO（OPS-2）**：三道门禁都支持 `GATE_JSON_OUT=<路径>`，结束时写 JSON 运行记录（含 `run_id`、`trace_id`；设 `GATE_TRACE_ID` 时同一次发布的三份记录可关联）。`scripts/run-log.py append` 把记录追加进只追加、带哈希链的日志，`run-log.py slo` 按 `docs/SLO.md` 计算判定率与新鲜度两条 SLO，违约即 `[ALERT]` 并 exit 1。`.github/workflows/monitor.yml` 每日用门禁 2 探测线上站点，记录进 `monitor/run-log` 分支的哈希链日志；门禁失败或 SLO 违约时开 `[monitor-alert]` issue，恢复后自动关闭。

**独立评估判定（VER-3）**：`.github/workflows/ivv-verdict.yml` 给每个 PR 的当前 head 写 `ivv/verdict` 状态（PR 事件经 `ivv-verdict-trigger.yml` 的 `pull_request` → `workflow_run` 触发，`issue_comment` 照旧；判定逻辑恒取默认分支），规则见 `scripts/ivv_verdict.py`。判定评论须以 `### 独立评估 · SOTA v<版本> · <head sha>` 开头，含可机读的判定行 `判定: PASS`（或 `FAIL`，中文释义可写在其后），作者须为仓库 OWNER、MEMBER 或 COLLABORATOR，且不得是该 PR 的作者（`IVV_REQUIRE_DISTINCT_AUTHOR=1`，中枢 2026-11-29 裁定），SOTA 版本不低于 v1.3。推新提交后须对新 head 重新判定。**残余（#53，FAIL 7468992312，未修）**：`ivv/verdict` 由 GitHub Actions 身份上报，同仓分支的 PR 仍可自带一个 workflow，以同一身份写出名为 `ivv/verdict` 的 success 状态（fork PR 的 token 只读，写不了）；本仓的 handler 只保证自己写出的判定不被 PR 改写，挡不住这种冒用。在 #53 按 7468992312 修复（专用上报身份或 CODEOWNERS + 审批）之前，不应把 `ivv/verdict` 列为必需检查，也不应拿它当独立判定的证明。

每道门禁是独立脚本，以退出码向发布流水线报告结果；门禁 2 为 `qa-gates/homepage-200-check.sh`（此前只是文档里一条 `curl -sI … | head -1`，退出码恒为 0）。架构图见
[docs/assets/architecture.png](docs/assets/architecture.png)。

## 安全与合规

- 门禁脚本只做它声明的事：扫描、断言、报告。不自动改生产，不动防火墙。
- 审计脚本只读：不修改输入文件，也不向外推送结果。
- 发现安全问题请勿开公开 issue，按 [.github/SECURITY.md](.github/SECURITY.md) 的流程私下报告。
  Please do not open a public issue for vulnerabilities; follow [.github/SECURITY.md](.github/SECURITY.md).

## 现状与边界

内部工具，维护中，尚无带版本号的发布；变更记录见 [CHANGELOG.md](CHANGELOG.md)。

已知限制：
- 门禁 1 为双层形态（2026-10-27 双层化）：仓内 `gate-patterns-skeleton.txt` 只是结构骨架（真合成模式），不是完整门禁；具约束力的发布运行装载部署侧私有全量模式集并先验 sha256 指纹，不符或缺失即 fail-closed 停发、不回退骨架判定。未装载全量模式集的骨架运行在无 FAIL 时以 exit 3（NON-BINDING）结束，不会以 0 被流水线当作放行；本地调试/测试可设 `GATE_ALLOW_SKELETON=1` 恢复 0。
  A skeleton run (no full pattern set loaded) never exits 0: without a FAIL it ends with exit 3 (NON-BINDING); `GATE_ALLOW_SKELETON=1` restores exit 0 for local/test use only.
  Gate 1 is two-tier: the in-repo pattern file is a synthetic skeleton, not the complete gate; binding release runs load the deployment-side full pattern set and verify its registered sha256 fingerprint first, failing closed on any mismatch.
- `data-room-gate.sh` 的 allowlist 按脚本同目录相对解析、随脚本分发；缺失/不可读时 fail-closed 停发，
  不再静默跳过检查（早期固定机器专属绝对路径、不可达时假过 PASS 的问题已修复）。条目为精确匹配
  （`文件:行号:精确内容` 或 `fp:` 指纹），子串匹配已废止；可扫描文件数为 0 时 FAIL（2026-10-26，issue #6）。
  The allowlist resolves relative to the script's own directory and ships with it; a missing or
  unreadable allowlist fails closed instead of silently skipping checks. Entries match exactly
  (`file:line:exact content` or `fp:` fingerprints); substring matching was abolished, and zero
  scannable files fails instead of passing vacuously (2026-10-26, issue #6).
- 门禁 1 扫描全部文件（不限 .txt），但不解析 PDF/DOCX 等二进制文件：这类文件一律 FAIL，人工复核后以
  `bin:<相对路径>:<sha256(文件)>` 登记放行，文件变化后条目失效（issue #5）。
  Gate 1 scans every file but does not parse binaries (PDF/DOCX/…): they fail until reviewed and
  allowlisted as `bin:<path>:<sha256>`, an entry that goes stale when the file changes (issue #5).
- 审计脚本与门禁 3 的解释器/目标路径经环境变量显式指定（无内置默认）；门禁 3 的浏览器默认 `/opt/meta-chromium/chrome`，可经 `TOUCH_TARGET_CHROME` 覆盖。

更多见 [docs/PRODUCT.md](docs/PRODUCT.md)。

## 文档 · 支持 · 许可证

[产品一页纸](docs/PRODUCT.md) · [更新记录](CHANGELOG.md) · [security-watch 说明](security-watch/README.md) ·
[贡献说明](.github/CONTRIBUTING.md)

本仓库为 vertciti 内部工程，暂不接受外部 PR；发现问题请走内部渠道。

**许可证 / License**：专有许可（非开源），保留所有权利，详见 [LICENSE](LICENSE)。权利人 VERTCITY LLC，
文本经法务裁定。
Proprietary, all rights reserved — see [LICENSE](LICENSE). Rights holder: VERTCITY LLC; the text is the
legally reviewed version.

---

由 [vertciti](https://vertciti.com) 构建。vertciti 为 Miao 构建运营人生的个人 AI 基础设施。

---

Jiahui Miao — Participates in 3GPP working on 6G core network standards; founder of [vertciti](https://vertciti.com/en/answers/vertciti/), building N=1 personal AI infrastructure.
