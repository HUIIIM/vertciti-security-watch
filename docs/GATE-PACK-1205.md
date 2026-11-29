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
