# 12-05 闸包备件（VER-3 / VER-4）

按中枢 2026-11-29 裁定，VER-3 与 VER-4 并入 2026-12-05 闸包，备件提前备齐。本文件与下列两件备件随 PR 一并送审。**合入本 PR 不改变任何仓库设置，也不发布任何东西**：ruleset 要由管理员导入，release 要由维护者推 tag，二者都在闸包当日按裁定执行。

## VER-3：每个 PR 经独立判定后才算完成

已在 main 上的部分：
- `ivv/verdict` 状态由 `.github/workflows/ivv-verdict.yml` 与 `scripts/ivv_verdict.py` 产生（#47）；
- 判定须由 PR 作者以外的人出具（`IVV_REQUIRE_DISTINCT_AUTHOR=1`）。

还缺的是拦截力。备件为 `docs/governance/ruleset-main.json`，与 #22 的 A 案相比有三处改动：

| 项 | #22 原稿 | 本备件 |
|---|---|---|
| 必需检查 | 4 项 | 4 项，另加 `ivv/verdict` |
| 管理员绕过（`bypass_actors`） | Repository admin 可绕过 | 空，不允许任何人绕过，效果等同 `enforce_admins=true` |
| 推新提交后作废旧批准（`dismiss_stale_reviews_on_push`） | false | true |
| 要求最新（`strict_required_status_checks_policy`） | false | true，与现行经典保护一致 |

导入路径：Settings → Rules → Rulesets → New ruleset → Import a ruleset。导入后，现行经典分支保护可以停用，二者择一，避免双重配置。

**前置条件，须中枢先解决**：
- 至少需要一个 HUIIIM 以外、对本仓有 OWNER/MEMBER/COLLABORATOR 身份的判定账号。否则 `ivv/verdict` 永远停在 pending，所有 PR 都无法合并。
- 需要批准数大于 0 时，把 `required_approving_review_count` 调高，同样需要第二身份。

## `ivv/verdict` 判据（什么算过、什么算挂、什么是待定）

`ivv/verdict` 是 `.github/workflows/ivv-verdict.yml` 给 PR 当前 head 写的提交状态，由 `scripts/ivv_verdict.py` 判定。状态只有三种，没有口头状态：

| 状态 | 含义 | 是否可合（ruleset 导入后） |
|---|---|---|
| `success` | 当前 head 有一条**合格判定评论**，且其判定行为 `PASS` | 可合 |
| `failure` | 最新一条合格判定评论的判定行为 `FAIL` | 不可合 |
| `pending` | 没有合格判定评论，或最新一条合格判定为整体 `N/A` | 不可合 |

**合格判定评论**须**同时**满足以下 6 条，缺一条即不算判定。状态描述会写明落在哪一条：

| # | 条件 | 不满足时 `pending` 描述里的字样 |
|---|---|---|
| 1 | 首个非空行为抬头 `### 独立评估 · SOTA v<主>.<次> · <sha>`（分隔符可用 `·` 或 `\|`；"独立评估"可写作 "Independent assessment"） | 不计入；无其他判定时为 `no IVV verdict for this head` |
| 2 | 有可机读的判定行 `判定: PASS`、`判定: FAIL` 或 `判定: N/A`（也可写 `Verdict:`；全角、半角冒号都可以；可加粗；其后可附中文释义）。单写"合""不合"不算 | `IVV header on <sha> but no machine-readable verdict line` |
| 3 | 抬头里的 `<sha>`（7–40 位十六进制）是 PR **当前 head** 的前缀；推新提交后旧判定作废 | `verdict on <sha>, head is <head>` |
| 4 | SOTA 版本不低于 v1.3（`IVV_MIN_SOTA`） | `verdict cites SOTA v<x.y> < v1.3` |
| 5 | 评论者在本仓的身份为 OWNER、MEMBER 或 COLLABORATOR；公开仓库中陌生人的 PASS 不算 | `verdict by <login> (<association>) is not from a trusted reviewer` |
| 6 | 评论者**不是 PR 作者**（`IVV_REQUIRE_DISTINCT_AUTHOR=1`，中枢 2026-11-29 裁定） | `verdict author is the PR author` |

存在多条合格判定时，以 `updated_at` 最新的一条为准。整体 `N/A` 不算过：N/A 只用于单个条款，若整体 N/A 也能过闸，任何 PR 都能借此绕过。

**两个易混点（#6 评估席 F-2、F-3，2026-11-29）**：
- 判定以 commit status `ivv/verdict` 为准。发出它的 job 原名也叫 `ivv/verdict`：脚本跑完 job 就是 success，于是同一 head 上会并存一个 success 的同名 check run 和一个 pending 的 status，ruleset 的必需检查可能被前者满足。本 PR 已把 job 改名为 `post-ivv-status`，并以测试钉住"job 名 ≠ status context"。ruleset 生效后，须用一个无判定的 PR 实测合并按钮确实被挡住，才算验收。
- 判定只从 PR 的**普通评论**读取。写成 PR review 的判定既不会触发 workflow，也不会被读取。

**现状（main `b88920c`，2026-11-29）**：#52（head `2c32b9c`）和 #53（head `5dadbc8`）的 `ivv/verdict` 均为 `pending — no IVV verdict for this head`，即上表第 1 条未满足：没有任何判定评论。两个 PR 的作者都是 HUIIIM，按第 6 条，只有 HUIIIM 以外的账号出具的判定才算数。

## VER-4：可复现发布物、SBOM、签名

备件为 `.github/workflows/release.yml`，只在推送 `vX.Y.Z` tag 时运行：
1. 校验 tag 与 `security-watch/data-room-gate.sh` 中的 `GATE_VERSION` 一致，不一致即失败、不发布。
2. 构建可复现源码包：`git archive` 打包 tag 对应的树，再经 `gzip -n` 压缩。同一 tag 每次产出字节相同，测试中构建两次并比对 SHA-256。
3. 生成 SHA-256 校验文件，以及 SPDX 格式的 SBOM（`anchore/sbom-action`）。
4. 签名：`actions/attest-build-provenance` 生成 Sigstore 无密钥签名的构建来源证明。用户可这样验证：

   ```
   gh attestation verify vertciti-security-watch-vX.Y.Z.tar.gz --repo HUIIIM/vertciti-security-watch
   ```

5. 建 GitHub release，附上源码包、`.sha256` 与 `.spdx.json`。

闸包当日的首个 release 建议用 `v1.1.0`（现行 `GATE_VERSION`）：
```
git tag -a v1.1.0 -m "v1.1.0" <main 提交> && git push origin v1.1.0
```

由 owner 执行，或按裁定授权执行。发布属对外动作，须 owner 定。

## 尚未覆盖

- release workflow 只能在真 tag 推送后实测。仓内测试覆盖 tag 校验、版本一致性和打包可复现性，覆盖不到 Sigstore 签名与 release 上传。
- 仓库描述中仍写着 "headers"，属仓库设置，由 owner 在 Settings 中修改。
