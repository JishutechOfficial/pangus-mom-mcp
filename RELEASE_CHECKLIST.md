# 发布检查清单

每次打版本标签、发 Release 之前，逐项打勾。任何一项不过，都不发布。

## 1. 敏感信息（硬性要求）

仓库的所有文件和**全部提交历史**里，都不能出现以下信息。示例一律改用 `DEMO` / `DEMO_` 占位。

- [ ] 测试客户信息：客户名称、工厂名、组织编码、真实单号、物料编码、LPN、批次号
- [ ] 测试环境信息：公网或内网 IP、域名、端口、网关地址、截图里的地址栏和水印
- [ ] 测试用户信息：登录账号、密码、token、cookie、人名、邮箱、手机号
- [ ] 原厂受版权保护的原件：手册、课件、视频的原文或截图

检查方法：

1. 本机维护一份 `.release_denylist.txt`（已在 `.gitignore` 里，**永不提交**），逐行写上真实的测试客户名、组织编码、测试环境主机和端口、测试账号、单号前缀。
2. 运行扫描，范围是当前文件加全部提交历史：

   ```powershell
   python -X utf8 scripts/release_scan.py
   ```

   结果必须是「未发现问题」。没有黑名单文件时，扫描会直接判为不通过。
3. 如果命中出现在**历史提交**里，只改当前文件不够，要重写历史（例如用 `git filter-repo` 删除或替换后强推），并让协作者重新克隆。
4. 人工再抽查一遍新增或改动的场景包、评测用例和截图。

## 2. 质量

- [ ] `python -X utf8 evals/run_evals.py --offline` 全部通过
- [ ] `deliveryos_mcp/__init__.py` 的 `__version__`、README 的「当前版本」、CHANGELOG 最新一节，三处版本号一致
- [ ] CHANGELOG 写明本版新增、修改和修复的内容
- [ ] README 的接入步骤按当前版本实际走通一次

## 3. 仓库设置

- [ ] 维护者已确认 LICENSE、NOTICE 无需调整
- [ ] 仓库设置里已开启私密漏洞报告（Security → Private vulnerability reporting）

## 4. 发布

```powershell
git tag -a v<版本号> -m "pangus-mom-mcp v<版本号>"
git push origin main v<版本号>
```

然后在 GitHub 上用该标签新建 Release，正文复制 CHANGELOG 里对应版本那一节。
