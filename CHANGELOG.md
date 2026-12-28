# Changelog

本文件记录本仓库的重要变更，格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。
本仓库尚未发布带版本号的正式版本（无 git tag），以下全部归入 Unreleased，条目来自 `git log`。

All notable changes to this project are documented here, following
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). No tagged release exists
yet, so everything is listed under Unreleased, derived from `git log`.

## [Unreleased]

### Fixed
- `ivv/verdict` 的两类运行（`workflow_run`、`issue_comment`）改为共用一个全局并发组 `ivv-verdict`，`cancel-in-progress: false`、`queue: max`（#55 独立评估 7927230883 非阻断观察 1；#56 独立评估 7930229648）：此前两类运行按 head sha 与 issue 号分组，可能重叠，较旧运行的 POST 有可能晚到，覆盖较新的判定。`queue: max` 让所有待运行排队等候，不被替换（GitHub 不保证待运行的启动顺序；每次运行都重读当前 head 与评论，正确性不依赖顺序）；默认的 `queue: single` 会让任一 PR 的事件取消其他 PR 的待运行判定。README 的 VER-3 段补记 #53 残余（PR 自带 workflow 可冒用 `ivv/verdict`，观察 3）/ ivv/verdict runs share one queued concurrency group; README notes the #53 residual.
- `ivv/verdict` 在 PR 事件上恢复运行（#6 评论 7923870981）：GitHub 自 2026-12-02 起在公开仓库默认封锁 `pull_request_target`，12-03 起所有 PR 事件的 `ivv-verdict.yml` 运行都以 `startup_failure` 结束，PR 拿不到任何判定状态。现改为 `ivv-verdict-trigger.yml`（普通 `pull_request`，无权限、不检出代码）完成后触发 `ivv-verdict.yml` 的 `workflow_run`。后者只用默认分支的工作流与脚本，只读 GitHub 自设的事件字段（head sha、head 仓库与分支），且只接受当前 head 等于触发 sha 的 PR，因此 PR 仍无法改写自己的判定。job 改名 `post-ivv-status`，与所写状态 `ivv/verdict` 区分（F-2）。新增 `tests/test_ivv_workflow.py` / ivv/verdict runs again on PR events via pull_request + workflow_run.

### Added
- 定时监控 `.github/workflows/monitor.yml`（OPS-2 告警）：每日以门禁 2 探测 vertciti.com，运行记录追加进 `monitor/run-log` 分支的哈希链日志，按 `docs/SLO.md` 检查 SLO。门禁失败或 SLO 违约时开或更新一个 `[monitor-alert]` issue，恢复后自动关闭。最小权限：探测 job 只读；只有记录 job 能推送 run-log 分支、写 issue / scheduled monitor with alerting.
- 定时监控接入门禁 3：新增 `probe-gate3` job，以 runner 的 Chrome（沙箱保持开启，playwright 驱动哈希锁定安装）按 `touch-target-routes.txt` 量取 vertciti.com 的触控目标；`record` job 把门禁 2、3 两份记录追加进同一条哈希链，`slo --gates "homepage-200 touch-target"` 同查两道门禁的判定率与新鲜度，任一门禁非 PASS 即告警。新增 `tests/test_monitor_workflow.py`：钉住探测 job 只读、驱动哈希锁定、保留沙箱，并对裸仓库实跑追加步骤（两门禁同链、缺记录记 ERROR、门禁 3 FAIL 告警）；在 #44 的 workflow 上 4 例失败 / the monitor also runs gate 3.
- 门禁运行可观测性（SOTA OPS-2，#6 路线图第 3 项、#25）/ gate run observability:
  - 门禁 2、3 支持 `GATE_JSON_OUT` 运行记录（`qa-gates/run_record.py`，schema `vertciti-qa-gate/1`），与门禁 1 同契约：每次运行（含中途退出）都写，写不出即 exit 1。核心字段 `gate`、`run_id`、`trace_id`、`started_at`/`finished_at`/`duration_ms`、`result`、`exit_code`、`script_sha256`；门禁 2 另记目标、钉住地址、实际连接地址、状态码与失败原因，门禁 3 另记逐路由量取数、违规选择器与尺寸、render error，不含页面文字 / gates 2 and 3 write run records.
  - 三道门禁共用 `trace_id`：发布流水线设 `GATE_TRACE_ID` 时，同一次发布的三份记录可关联；未设时取本次 `run_id`。门禁 1 记录新增 `trace_id` 与 `gate` 字段 / shared trace_id across gates.
  - `scripts/run-log.py`：只追加、带哈希链的运行日志（`append` / `verify`），行被改、删或调序都可检出；`slo` 子命令计算 SLO-1 判定率（≥ 99 %，30 天）与 SLO-2 新鲜度（每道门禁 26 h 内有运行）。违约、断链或无数据即打印 `[ALERT]` 并 exit 1。SLO 定义见 `docs/SLO.md` / hash-chained run log and SLO check.
- `ivv/verdict` 提交状态（SOTA VER-3，#6、#22）：`.github/workflows/ivv-verdict.yml` 与 `scripts/ivv_verdict.py`。每次 PR 推送或评论变动时，读取 PR 评论并给当前 head 写 `ivv/verdict` 状态。success 必须同时满足：IVV 抬头含当前 head 的 sha 且 SOTA ≥ v1.3；判定行可机读（`判定: PASS`，中文释义可写在其后）；作者为 OWNER、MEMBER 或 COLLABORATOR。`FAIL` 记为 failure；`合`、自由格式、旧 head、旧版尺子、生人评论、整体 N/A 一律 pending。新推送后状态回到 pending。工作流与脚本恒取默认分支版本（`pull_request_target` / `issue_comment`），不检出、不执行 PR 代码。待 #22 的 ruleset 把它列为必需检查后才有拦截力。工作流设 `IVV_REQUIRE_DISTINCT_AUTHOR=1`（中枢 2026-11-29 裁定）：PR 作者本人的判定不计，须由他人出具 / machine-checkable IVV verdict status; the PR author's own verdict never counts.

### Security
- 门禁 1 规则 4：URL 内联凭据检测由数据库 scheme（postgres/mysql/mongodb/redis/amqp）扩展为任意 scheme 的 `scheme://用户:口令@`，包括 https、ftp、smtp、`git+https` 与只带 token 的 `https://:token@`。此前 `https://用户:口令@主机` 只触发规则 6 的 WARN（exit 4），见 #6 §1 L 残余。`host:port`、只有用户名、`mailto:` 不命中规则 4。规则 3–6 与部署侧全量集同文，**部署侧全量模式集须同步此改动并重新登记指纹** / rule 4 flags inline credentials in any URL scheme.
- 门禁 1 解码视图（#6 §3 E 编码绕过）：新增 `security-watch/decode_view.py`。此前 token 只要夹带零宽空格、零宽连接符、软连字符、BOM、bidi 控制符，或改写为全角、HTML 实体、百分号编码（含双重）、base64/base64url，或拆在两行，门禁就以 exit 0 通过（2026-11-28 实测 9 种变体全部通过）。现在为每个文本文件建两份同行数的镜像：`norm/` 放规范化与 base64 解码后的内容，`join/` 放跨行拼接；在镜像上重跑 FAIL 级规则 1–4，命中映射回原文行号与内容，记为 `rule<N>-decoded`，allowlist、脱敏与运行记录照常适用。原文已命中的行不重复报。**行为变更**：门禁 1 现在必须有 python3，缺失即 fail-closed。耗时约翻倍（3000 文件 × 40 行：5.0 s → 11.0 s）/ gate 1 decodes before matching: zero-width, fullwidth, entities, percent, base64 and line splits no longer hide a hit.
- 门禁 2/3 出站地址校验（SOTA SEC-A2，#6 路线图第 2 项）：新增 `qa-gates/egress_guard.py`。每一跳在连接前解析主机，全部解析地址都必须是公网单播地址：环回、RFC 1918 私网、链路本地（含 169.254.169.254 元数据地址）、CGNAT、保留段及其 IPv4 映射 / NAT64 形式一律拒绝，解析失败也拒，FAIL exit 1。门禁 2 用 `--resolve` 钉住已校验地址、`--noproxy '*'` 直连、`--proto =http,https`，连接后核对 `%{remote_ip}`。门禁 3 以 Playwright `route` / `route_web_socket` 拦截全部请求（导航、子资源、WebSocket）。http(s) 请求由拦截器以 `max_redirects=0` 取回，浏览器永远拿不到 3xx，因为 Playwright 只拦截重定向链的第一跳：实测 302 到 localhost 的那一跳已经连上了服务器。**导航被重定向即 FAIL**（同门禁 2，路由表须列最终地址）；子资源的重定向由拦截器逐跳校验后再取回，最多 5 跳。浏览器自行发出的连接核对 `server_addr()`；以 `--no-proxy-server` 直连并禁用 Service Worker。残余风险：拦截器取回时由 Playwright 自行解析 DNS，校验与连接之间的 DNS 重绑定无法核对实际地址。**行为变更**：两道门禁不再经代理出站，只有代理出口的环境会 FAIL（fail-closed）。`QA_EGRESS_ALLOW_HOSTS` 只用于测试豁免指定主机，每次使用都打印 `[egress]` 行 / gates 2 and 3 address-check every outbound hop and refuse non-public destinations.
- CI 并发取消只作用于 PR：此前 `cancel-in-progress: true` 也作用于 push 到 main，新合并会取消上一合并提交的 CI，main 上出现从未跑完检查的提交（`43deff6`、`365cc97`，#6 §3.8）/ CI on main is never cancelled.
- CI 新增 `Gate 3 browser tests (Chrome)` job：用 runner 预装 Chrome 实跑 `tests/test_gate3_browser.py`（此前在 CI 中全部 skip），playwright 驱动经 `requirements-gate3.txt` 哈希锁定安装；`GATE3_BROWSER_REQUIRED=1` 使缺浏览器即失败而非 skip；放开 Ubuntu 24.04 的 AppArmor 用户命名空间限制以保留 Chrome 沙箱（#26）/ CI runs the gate 3 browser tests. 新增 `tests/test_ci_config.py` 回归：main 上 CI 不得被取消、浏览器 job 必须实跑 `test_gate3_browser.py` 且 `GATE3_BROWSER_REQUIRED=1`、依赖经哈希锁定安装、保留 Chromium 沙箱；在 main 上 4 例失败。
- `github/codeql-action` 三个步骤（init / analyze / upload-sarif）一次性同步升到 v4.39.3（`33d7b85`，已按标签核验）；Dependabot 为它们新增 `codeql-action` 分组。新增 `tests/test_workflow_pins.py` 回归：所有 codeql-action 步骤须同一提交、所有 action 按 40 位 SHA 固定且带版本注释、Dependabot 分组存在；在 #29 分支上 2 例失败，在 main 上 1 例失败。逐步骤分开升级的 PR（#29、#31）会让同一 workflow 内 init 与 analyze 版本不一致，CodeQL 直接报错，单独永远无法转绿 / codeql-action steps bumped together; Dependabot now groups them.
- 门禁 1 指纹语义过渡标注（中枢 2026-11-20 裁定）：打印 fp 哈希「行内容」、allowlist `fp:` 条目哈希「相对路径:行号:内容」，两面语义不同、不可互比、不可互抄——脚本头注与 `--help` 输出已显名标注；统一至「相对路径:行号:内容」并入批 2 与 ARCH-3 指纹重注册同批落码 / gate 1 fingerprint inputs are labelled as non-interchangeable pending unification in batch 2.
- 门禁 1 批次 1（#6 评分卡 §3.1 F/L/K/I/J、§3.3、§3.4）/ gate 1 batch 1:
  - **退出码契约变更**：仅 WARN 级命中改为 exit 4（此前与 PASS 同为 0、不可区分）；0=PASS、1=FAIL、2=用法错误、3=NON-BINDING 不变；优先级 1 > 3 > 4 > 0；运行记录 `result: WARN` 对应 `exit_code: 4`。依赖"退出码 0 即放行"的流水线须同步处理 4（人工复核后放行）/ **exit-code contract change**: WARN-only runs now exit 4.
  - 规则 4 补 OpenAI `sk-proj-`、GitLab `glpat-`、`npm_`、JWT、`aws_secret_access_key=`、Stripe/restricted `*_test_`、Twilio `SK…`、SendGrid `SG.…`、Slack webhook URL、数据库连接串内联口令；骨架头注明规则 3–6 与全量集同文，缺口同样存在于生产集，部署侧须同步（§3.1-F）/ rule 4 covers 9 more token types.
  - 掩码不再泄露口令首字符：URL/连接串 userinfo 口令整段掩码，真实邮箱仍保留首字符（§3.1-L）/ masking never preserves a credential character.
  - 运行记录路径/行号改用 `grep -Z` 解析，行内容形如 `ref:2:…` 不再错位（§3.1-K）/ run-record path and line parsing is unambiguous.
  - 模式集严格校验：缺模式正文、空值、重复、未知条目、六规则与规则 5 排除清单不全一律 exit 1，骨架与全量集同一检查（§3.1-I）/ pattern set loading is strict and fail-closed.
  - 运行记录新增 `run_id`（UUIDv4）与 `gate_version`（§3.4）/ run record gains run_id and gate_version.
  - 命中指纹改为完整 SHA-256，设 `GATE_FP_KEY` 时为 HMAC-SHA256；allowlist `fp:` 条目同走该函数，设密钥后旧的无密钥条目失效须重新登记；残余风险（无密钥时低熵内容可被离线猜测）见脚本头与 README（§3.1-J）/ fingerprints are full-length, optionally keyed.
- 门禁 3：Chromium 沙箱默认开启（此前恒以 `--no-sandbox` 渲染被测页面并执行其 JS；且 Playwright 默认 `chromium_sandbox=False` 会自行关沙箱，现显式传 True）。仅在以 root 运行（Chromium 拒绝 root 下沙箱）或设 `TOUCH_TARGET_NO_SANDBOX=1` 时关闭，运行日志 `[sandbox]` 行注明（#6 SEC-A3、#26）/ gate 3 runs Chromium sandboxed by default.
- 门禁 3：`touch-target-routes.txt`（站点真实路径）只用于 http(s) 目标。此前它也作用于 `file://` 目标（README 的无参数模式：测生产 `index.html`），`/business/` 被解析成 `file:///business/`（文件系统根目录），该模式先"测"了根目录列表再崩溃退出；现 `file://` 目标沿用内置 hash 路由，若经环境变量强行给 `file://` 指定路径路由则明确 FAIL / gate 3 applies the routes file to http(s) targets only.
- 门禁 1 机器可读运行记录：设 `GATE_JSON_OUT=<路径>` 时，每次运行（含中途 fail-closed 退出）结束都写 JSON——结果与退出码、模式集形态与 sha256、allowlist 与脚本 sha256、被扫文件清单指纹（相对路径 + 文件 sha256）、每条命中的规则/级别/相对路径/行号，**不含命中内容**；要求了记录却写不出即 exit 1（#6 OPS-2、§4c-1）/ gate 1 writes an optional machine-readable run record (locations only, never content).
- 门禁 1：数据目录内的符号链接改为 FAIL。`grep -r` 不跟随、`find -type f` 不计数，链接目标却可能随发布带出（#6 复现 G2）/ gate 1 fails on symlinks.
- 门禁 3：完全移出页面的元素（如 `left:-9999px` 的跳转链接）不再误报为触控违规（#6 §2.2）/ gate 3 ignores fully off-page elements.
- 门禁 2 落成脚本 `qa-gates/homepage-200-check.sh`：取站点自身状态码（`curl -w '%{http_code}'`，不跟随重定向），非 200 / 连接失败 / 超时即 exit 1。此前只是文档里的 `curl -sI … | head -1`，退出码恒为 0，且在代理后读到的是代理的 CONNECT 200（#6 ARCH-6）/ gate 2 is now a real script.
- 门禁 3 覆盖面自检：所有路由渲染出完全相同的可交互布局即 FAIL——#6 实测线上站点用真实路径导航、不认 `#page=` 路由，门禁实际是把首页测了 14 遍；新增 `TOUCH_TARGET_ROUTES` 指定真实路由（以 `/` 开头按路径访问）/ gate 3 fails when every route renders the same page; real routes via TOUCH_TARGET_ROUTES.
- 门禁 3 路由表落入配置：新增 `qa-gates/touch-target-routes.txt` 为发布管线定版表（2026-10-27 按线上 sitemap 65 条与首页链接面核定：`/ /business/ /data-room/ /company/ /accessibility/ /contact/`，逐条 200 且布局互异）；脚本在环境变量未设时自动读该文件（环境变量优先），并以 `[routes] source=` 日志标明生效来源，缺文件才回落内建 hash 路由 / gate 3 route table now ships as a config file the script reads when the env var is unset (env still wins), with the source logged per run.
- 所有 GitHub Actions 改为按完整 commit SHA 固定（版本号留在行尾注释，供 Dependabot 更新；scorecard-action 顺带升到 v2.5.0，取代 #4），见独立评估 #5 P2-5 / all GitHub Actions pinned to full commit SHAs (assessment #5).
- CI 测试工具改为按哈希锁定安装：`requirements-dev.in` → `pip-compile --generate-hashes` → `requirements-dev.txt`，CI 用 `pip install --require-hashes`；Dependabot 的 pip 生态此前指向 `/` 却没有任何清单，现在有了（#6 SEC-A5）/ CI test tools installed from a hash-locked requirements-dev.txt.
- `.github/SECURITY.md` 给出实际的私下报告渠道（GitHub private vulnerability reporting，已启用）；原文只写"直接邮件联系维护者"却没有地址（#5 P2-7）/ SECURITY.md now names a working private reporting channel.
- 门禁 1 骨架运行不再以 PASS/exit 0 结束（独立评估 #5 复核发现的新失效开放）：未设 `GATE_PATTERN_FILE` 时规则 1/2 是合成占位，真实封存内容不会命中，原先却照常 exit 0；按 README 快速开始原样运行即可复现。现无 FAIL 时 exit 3（NON-BINDING），`GATE_ALLOW_SKELETON=1` 仅供本地/测试恢复 0 / skeleton runs exit 3 instead of passing.
- 门禁 1 模式集双层化（2026-10-27）：六规则模式串移出脚本本体——仓内只留结构骨架 `gate-patterns-skeleton.txt`（真合成模式、非完整门禁），全量模式集存部署侧私有面，约束性运行前验 sha256 指纹、不符 fail-closed；判据内容不变。受保护字面量（规则 1 日期全变体、规则 2 三词）全仓归零（含注释、测试、fixtures 与文档）/ gate 1 pattern set split into two tiers (in-repo synthetic skeleton + deployment-side full set, sha256 fingerprint verified before binding runs, fail-closed on mismatch); detection criteria unchanged.
- 门禁 1 `data-room-gate.sh` 覆盖面补强，见独立评估 #5（在 #6 的 fail-closed / 精确 allowlist / 脱敏输出之上）/ gate 1 coverage fixes (assessment #5, on top of #6):
  扫描全部文件而非只扫 `*.txt`；二进制文件改为 FAIL，人工复核后以 `bin:<相对路径>:<sha256>` 登记放行；
  不再按 "classification" 整行豁免规则 2 字样；规则 1 增加多种日期写法（分隔符/中文年月/英文月份名变体）与
  `github_pat_`、`ghs_/ghu_/ghr_`、`sk-ant-`、`AIza` token。
- 门禁 3 `touch-target-check.sh`：页面非 2xx、JS 报错或路由量不到任何可交互元素时 FAIL（原来空白页/错误页也报 PASS）；
  浏览器路径可经 `TOUCH_TARGET_CHROME` 覆盖 / gate 3 fails on non-2xx, JS errors and empty routes.

### Fixed
- `shadow-audit.py`：去掉写死的 "declaration count != 71" 警告（2026-09-27 快照的数目，对其他页面恒报 WARN）；改为可选 `--expect N`，不等即 WARN 并 exit 1（#26）/ the declaration-count check is now opt-in via --expect N.
- `color-audit.py`：`--json` 缺少路径时给出用法提示而非 IndexError；越界色值分量按 CSS 规则钳位 / usage error and component clamping.

### Added
- 产品一页纸 `docs/PRODUCT.md` 与本 CHANGELOG / product one-pager and this changelog (2026-10-22).
- README 增加状态说明、`## 安全 / Security`、`## 许可证 / License` 双语章节 / README status line and bilingual security and license sections (2026-10-22).
- `tests/test_audit_scripts.py`：8 个 pytest 冒烟测试，覆盖 color-audit、shadow-audit、data-room-gate / 8 pytest smoke tests (2026-10-22).
- CI `test` job：ruff（规则见 `ruff.toml`）+ pytest，在 pull_request 与 push 到 main 时运行 / CI job running ruff and pytest (2026-10-22).
- 工程基线：CODEOWNERS、`.editorconfig`，各 workflow 设置最小权限与 `timeout-minutes` / engineering baseline (2026-10-22, `cc1f563`).
- README v1.0：hero 图、demo GIF、架构图、截图、徽章、30 秒 quickstart (2026-10-02, `9ca0319`).
- README 补全门禁说明 / README documents the gates (2026-09-27, `cabb9d9`).
- Issue/PR 模板、SECURITY.md、CONTRIBUTING.md、README 徽章 / issue and PR templates, SECURITY.md, CONTRIBUTING.md (2026-09-27, `5215eb1`).
- AGENTS.md、Copilot 指令、Dependabot、CI、CodeQL、gitleaks、Scorecard、dependency-review、pre-commit (2026-09-27, `661bc55`).
- 初始导入：data-room 门禁、触控目标门禁、color-audit / shadow-audit 脚本与 2026-09-27 审计归档 / initial import of gate and audit scripts (2026-09-27, `8d8bc42`).

### Changed
- `security-watch/color-audit.py`：为通过 ruff 做的等价改写（拆分 import 与分号语句、重命名变量 `l`、闭包显式绑定循环变量），行为不变 / behavior-preserving lint fixes (2026-10-22).
- GitHub Actions 升级到最新主版本 / GitHub Actions upgraded to latest major versions (2026-09-27, `6b61814`).

### Fixed
- `security-watch/data-room-gate.sh`（issue #6）：门禁 1 改 fail-closed——`set -o pipefail`，逐检查区分 grep 退出码（≥2 为扫描出错即 FAIL）；allowlist 缺失即 FAIL（不再自动建空文件），空行/注释行剔除；可扫描 `.txt` 文件数为 0 即 FAIL，禁止真空通过 / gate 1 made fail-closed: pipefail, grep exit codes distinguished, missing allowlist fails, zero scannable files fails (2026-10-26).
- `security-watch/data-room-gate.sh`（issue #6）：allowlist 改精确匹配——条目 `文件:行号:精确内容` 或 `fp:<sha256>` 指纹，废止整行子串匹配（空行/短条目曾可放行一切）；部署侧旧条目已迁移（1 条有现行实例者转精确条目，1 条无实例者失效待重登记）/ allowlist switched to exact file:line:content or fingerprint entries, substring matching abolished (2026-10-26).
- `security-watch/data-room-gate.sh`（issue #6）：命中输出默认脱敏——只出文件:行号与掩码/指纹，口令、连接串、token 明文零出 stdout；原文输出须显式 `GATE_SHOW_CONTENT=1`（仅限本机人工复核）/ hit output redacted by default, plaintext only behind explicit GATE_SHOW_CONTENT=1 (2026-10-26).
- README 与 `docs/PRODUCT.md`：演示 GIF/截图的「本机真实运行 / Real runs」措辞改为「示意 / illustrative」——素材为合成示意图、非真实运行录制，真实录屏待重录 / demo assets re-labelled illustrative pending real re-recording (2026-10-26).
- `tests/test_audit_scripts.py`：新增 6 个门禁 fail-closed 回归用例（issue #6），共 14 个 / six new fail-closed regression tests, 14 total (2026-10-26).
- `security-watch/data-room-gate.sh`：目标目录参数化（位置参数/环境变量 `DATA_ROOM_DIR`、无内置默认），allowlist 改脚本同目录相对解析＋不可读 fail-closed，消除固定机器专属绝对路径与已退役检出路径默认；`qa-gates/touch-target-check.sh` 解释器改经 `TOUCH_TARGET_PYTHON` 指定 / gate target parameterized, allowlist script-relative with fail-closed guard, touch-target interpreter via env var (2026-10-26).
- gitleaks workflow 增加 `pull-requests: read` 权限 / gitleaks workflow gains `pull-requests: read` (2026-10-22).
