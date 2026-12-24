# knowledge/ 知识库目录

MCP 的「知识」类工具（`pangus_search_kb`、`pangus_read_kb`、`pangus_lookup_error`、`pangus_find_menu`、`pangus_list_scenarios`、`pangus_get_scenario`）只读这个目录，不连系统。
仓库里只放**空白模板和演示示例**；真实的场景包、报错码由社区按 [CONTRIBUTING.md](../CONTRIBUTING.md) 一包一包贡献进来。

```
knowledge/
  scenarios/
    00_index.md            场景包目录（pangus_list_scenarios 读这张表）
    _TEMPLATE.md           场景包说明模板（复制改名为 SP-<模块>-<序号>_<名称>.md）
    SP-DEMO-01_*.md        演示场景包（假数据，配合离线评测）
    exec/
      _TEMPLATE.json       执行规格模板（让 AI 能做前置检查和自动执行）
      SP-DEMO-01.json      演示执行规格
  errors/
    error_codes.md         报错码手册：报错码 → 原文 → 根因 → 处置
    misjudgments.md        误判对照：看起来像平台缺陷、其实是少传参数/前置没做全
  menus/
    README.md              菜单表怎么从自己的环境导出
    menus.example.json     菜单表格式示例
```

## 用你自己的知识库

不想用仓库里的目录？在 `mcp_config.json` 里改路径即可（相对 `kb_dir`）：

| 配置项 | 默认 | 说明 |
|---|---|---|
| `kb_dir` | `knowledge` | 知识库根目录，可以是绝对路径 |
| `scenario_dir` / `scenario_exec_subdir` / `scenario_index` | `scenarios` / `exec` / `00_index.md` | 场景包位置 |
| `error_sources` | `["errors/error_codes.md"]` | 报错码手册，可多份 |
| `misjudgment_sources` | `["errors/misjudgments.md"]` | 误判对照（三列表格），可多份 |
| `menus_file` / `pda_routes_file` | `menus/menus.json` / `menus/pda_routes.json` | 菜单表、PDA 路由（可选） |
| `kb_exclude_prefixes` | `[]` | 搜索时跳过的子目录，如 `["90 归档"]` |

### 用环境变量指定知识库

环境变量 `PANGUS_KB_DIR` 优先于 `kb_dir`（Claude 桌面扩展设置里的「知识库文件夹」就是它）。
如果这个目录是「编号目录」布局，没在 `mcp_config.json` 里改过的子路径会自动换成下表右列：

| 配置项 | 仓库布局（默认） | 编号目录布局 |
|---|---|---|
| `scenario_dir` / `scenario_exec_subdir` / `scenario_index` | `scenarios` / `exec` / `00_index.md` | `11 场景包` / `执行` / `00_场景包目录.md` |
| `error_sources` | `errors/error_codes.md` | `03 实测经验/报错码手册.md` |
| `misjudgment_sources` | `errors/misjudgments.md` | `03 实测经验/误判死结对照.md` |
| `menus_file` | `menus/menus.json` | `07 路由与依赖/menus.json` |
| `pda_routes_file` | `menus/pda_routes.json` | `../../60_工具/pangu/scripts/pda_routes.json` |
| `draft_dir` | `_草稿` | `03 实测经验/_草稿` |

判断依据：`<知识库>/11 场景包/00_场景包目录.md` 存在。

### 草稿（待审核）

`pangus_kb_draft` 把实测中的新报错、误判、做法写进 `<知识库>/_草稿/`（编号目录布局为 `03 实测经验/_草稿/`；配置项 `draft_dir`），一条一个文件。
草稿不进 `pangus_search_kb` 的搜索；人工审核后把内容合并进 `merge_into` 指向的正式文档，再删除草稿。

## 写知识时的红线

- 不写客户名称、真实单号、真实物料编码、人名、IP、账号、截图里的水印。统一用 `DEMO_`、`<组织编码>` 这类占位。
- 不粘贴原厂受版权保护的手册、课件原文；用自己的话写「怎么做、为什么」。
- 每条结论要有出处：自己复现过的写「实测」，听说的写「待验证」。
