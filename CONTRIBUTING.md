# 贡献指南

谢谢你愿意一起把盘古 MOM 的 AI 交付做扎实。最有价值的贡献是**场景包**：你在测试环境里跑通过的一段业务链，写成 AI 能照着做、能自己验收的样子。

## 一个场景包 = 一个 md + 一个评测用例（+ 可选执行规格）

| 文件 | 放哪 | 必须？ | 从哪个模板复制 |
|---|---|---|---|
| 场景包说明 | `knowledge/scenarios/SP-<模块>-<序号>_<名称>.md` | 必须 | `knowledge/scenarios/_TEMPLATE.md` |
| 评测用例 | `evals/cases/EV-<模块>-<序号>_<名称>.json` | 必须 | `evals/cases/_TEMPLATE.json` |
| 目录登记 | `knowledge/scenarios/00_index.md` 加一行 | 必须 | 照现有行的格式 |
| 执行规格 | `knowledge/scenarios/exec/SP-<模块>-<序号>.json` | 可选（强烈欢迎） | `knowledge/scenarios/exec/_TEMPLATE.json` |
| 报错条目 | `knowledge/errors/error_codes.md` / `misjudgments.md` | 可选 | 文件里的格式说明 |

模块代号：`BS` 基础数据、`WMS` 仓储、`MES` 生产、`QC` 质量、`SMT`、`PLS` 注塑、`MAS` 机加、`SUP` 供应商协同；新模块在 PR 里说明。序号先查 `00_index.md`，取该模块下一个空号。

## 脱敏回读证据（必须）

PR 描述和场景包末尾都要附一段**脱敏后**的执行证据，证明你真的跑通过，例如 `pangus_run_scenario` 返回的 `status`、`evidence`、事件码：

```json
{"status": "done", "evidence": ["1 行", "EVT_XXX00023（bslog <序号>）", "qc_stat=3"]}
```

脱敏规则（不满足的 PR 不会合并）：

- 组织编码 → `<组织编码>` 或 `DEMO_ORG`；单号、物料、LPN → `DEMO_` 开头的占位。
- 删除客户名称、工厂名、人名、手机号、邮箱、IP、域名、端口、账号、token、cookie。
- 截图要打码，并去掉水印和浏览器地址栏。
- 不粘贴原厂受版权保护的手册、课件、视频原文；用自己的话写步骤和原因。

## 提交前自检

```powershell
python -X utf8 evals/run_evals.py --offline
```

必须全部通过。如果你改了内核（`deliveryos_mcp/`）或工具层（`pangu/tools.py`），请同时在 `evals/run_evals.py` 里补对应的测试。

再自查一遍敏感信息，例如：

```powershell
git diff --cached | Select-String -Pattern '\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}|password|token|@'
```

维护者发版前另有一份更严格的 [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md)，会用 `scripts/release_scan.py` 扫描全部文件和提交历史，所以 PR 里任何测试客户、测试环境、测试用户信息都会被拦下。

## 写场景包的几条经验

- **前置写全**：大部分「报错」都是前置没做全或少传参数。把前置写成 `check: true` 的只读步骤，AI 就能先自查。
- **证据写死**：每个写步骤在 `expect.events` 里写期望事件码，或者加一个回读步骤；只有 code=0 的步骤会被标成「未验证」。
- **不改已有单据**：执行规格只操作新建的、带 `DEMO_` 前缀的测试数据。
- **标注可信度**：自己在测试环境复现过的写 `trust: 实测`，并写清 `version_tested`；没复现的写 `待验证`。

## 其他贡献

- Bug / 新需求：开 issue，附上工具返回的 `status`、`error`（先脱敏）。
- 代码：保持零依赖（只用 Python 标准库）、兼容 Python 3.8+。
- 新的产品线（其他 ERP / MES）：照 [docs/CONTRACT.md](docs/CONTRACT.md) 新建一个产品包目录。

## PR 流程

1. Fork → 新分支 `scenario/SP-<模块>-<序号>` 或 `fix/<简述>`。
2. 提交时用清楚的中文或英文说明做了什么。
3. 开 PR，按模板填写，附脱敏证据。
4. 维护者会在测试环境复核（能复核的话），通过后合并。

提交即表示你同意你的贡献以本项目的 [MIT 许可](LICENSE) 发布，并确认其中不含你无权公开的内容。
