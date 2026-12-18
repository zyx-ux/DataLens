# DataLens 首次 GitHub 发布准备报告与操作手册

2026-12-17 · 首次公开发布候选 `v0.3.1` · 私有仓库验收阶段

维护者 `zyx-ux` 已确认项目自有代码、合成样本及截图内容的发布授权。DataLens 采用 [MIT 许可证](../LICENSE)，截图中的 Lucide 与 Feather 图标沿用[上游声明](../THIRD_PARTY_NOTICES.md)。首个候选提交已导入 `zyx-ux/DataLens` 私有仓库，通过托管 CI、Docker 和人工检查后再公开。

## 审查结论

| 项目 | 结果与处理 |
| --- | --- |
| 功能与结构 | 保留 Vue 3、TypeScript、Vite、Element Plus、ECharts 与 FastAPI、Pandas、NumPy、SQLite。覆盖 CSV、质量、预处理和版本历史。V0.4 仍在规划。 |
| 科研计算 | 复核非缺失分母、样本方差、总体 Z-Score、四分位数、严格越界、文本去重、分组 UTC 网格。八行样例的脚本输出与导出逐字节相同。质量页面 Python 代码是方法示例，带输入和输出哈希的复现入口是预处理脚本。 |
| 顺序风险 | 时间质量检查在组内排序。前向、后向、线性插值沿用整表行序。先拆组、按时刻排序、处理重复和不等间隔，再逐组运行。样例直接插值会把 B 站数据用于 A 站。 |
| 大表 | 导入默认 200 MiB、100 万行、500 列、2,000 万数据单元格。预处理另有默认 64 MiB、1,000 万单元格预算。实测结果见[验收记录](VERIFICATION.md)，配置见[架构](ARCHITECTURE.md#容量配置)。 |
| 安装与安全 | Windows 新环境 26 个 Python 包与锁一致，前端使用 `npm ci`。两项依赖审计报告 0 个已知漏洞。Python 分发包哈希、基础镜像摘要尚未锁定。服务仅供可信单用户本地运行。 |
| 版本与隐私 | 历史自动化提交及两个归档标签使用 `Codex <codex@localhost>`。维护者已配置项目级身份，发布文档提交使用该身份。对象库中的本地额外引用和不可达对象通过下文的独立副本传输方案排除。 |
| 交付范围 | `main` 有启动脚本、Docker、CI、模板、双语文档、截图及独立 Python 脚本的摘要编码修复。旧标签源码包只含归档当时的文件。 |

测试环境、散列、警告、代理超限连接重置及待验证项详见[实测记录](VERIFICATION.md)。[v0.3.1 双语发布说明](RELEASE_NOTES_0.3.1.md)适用于首次公开发布候选。

## 负责人决策

1. 初始仓库使用个人账号 `zyx-ux`，名称 `DataLens`，可见性为 Private。公开前确认漏洞私报渠道和负责人。若私报按钮不可用，在 `SECURITY.md` 写入经批准的联系方式。
2. 本地保留 `v0.2.0` 和 `v0.3.0` 归档标签。首次公开发布候选为 `v0.3.1`。目标环境验收完成后，由负责人决定何时创建分发标签和 Release。

## 首发步骤

### 1. 核查本地状态与身份

在项目根目录运行 PowerShell。身份检查失败时，由负责人用 `git config --local user.name` 和 `git config --local user.email` 在当前仓库设置实际值。可使用 GitHub **Settings → Emails** 中的 noreply 地址。确认署名和邮箱适合出现在发布历史中。

```powershell
git status --short --branch
git remote -v
git log main --format="%h %an <%ae> %cn <%ce> %s"
git for-each-ref refs/tags --format="%(refname:short) %(objectname) %(taggeremail)"
git var GIT_AUTHOR_IDENT
git var GIT_COMMITTER_IDENT
```

按实际文件逐个暂存授权与相关说明，运行 `git diff --cached --check`、`git diff --cached`，检查敏感信息和许可证正文后本地提交。对拟发布的 `main` 复查最终树和可达历史中的路径、内容及提交元数据。若发现敏感信息，暂停外发，对真实密钥先撤销或轮换，由负责人决定历史处置。

### 2. 制作干净的待发布副本

仅将 `refs/heads/main` 及其完整历史写入临时 Git bundle，避开工作区运行数据、本地额外引用和不可达对象。原仓库保留本地归档标签。在新副本中操作，`origin` 初始指向本机 bundle 文件。保留同一个 PowerShell 窗口以便后面使用这些路径变量。

```powershell
$sourceRepo = git rev-parse --show-toplevel
$trial = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ('DataLens-' + [guid]::NewGuid().ToString()))
$bundle = Join-Path $trial.FullName 'main.bundle'
$candidate = Join-Path $trial.FullName 'DataLens'
$expected = git rev-parse main
git bundle create $bundle refs/heads/main
if ($LASTEXITCODE) { throw 'Bundle creation failed' }
git bundle verify $bundle
if ($LASTEXITCODE) { throw 'Bundle verification failed' }
$heads = @(git bundle list-heads $bundle)
if ($LASTEXITCODE -or $heads.Count -ne 1 -or $heads[0] -ne "$expected refs/heads/main") {
    throw 'Unexpected bundle references'
}
git clone --no-tags --single-branch --branch main $bundle $candidate
if ($LASTEXITCODE) { throw 'Clone failed' }
Set-Location -LiteralPath $candidate
if ((git rev-parse HEAD) -ne $expected) { throw 'Unexpected commit' }
$fsck = @(git fsck --full --strict --no-reflogs --unreachable)
if ($LASTEXITCODE -or $fsck.Count) { $fsck; throw 'fsck failed' }
$allObjects = @(git cat-file --batch-all-objects --batch-check='%(objectname)')
if ($LASTEXITCODE) { throw 'Object inventory failed' }
$mainObjects = @(git rev-list --objects --no-object-names main)
if ($LASTEXITCODE -or (Compare-Object $mainObjects $allObjects)) { throw 'Unexpected objects' }
git rev-list --objects main
git ls-files -- '*.csv' '*.sqlite*' '*.db' '*.env' 'output/*' 'backend/data/*'
git status --short --branch
```

确认 `bundle verify` 只列出 `refs/heads/main`，`fsck` 未报告异常，`ls-files` 的筛选结果仅包含两份已核对的合成 CSV，工作区干净。可从同一 bundle 另建副本执行测试，以保持交付副本只含跟踪文件和 Git 元数据。最终验收记录随交付 bundle 保存在仓库外，注明提交 ID 与 bundle 的 SHA-256。仓库级身份设置只作用于对应副本，创建附注标签前需在执行操作的副本中核实身份。

### 3. 在候选提交验收

按照 [Windows 安装说明](../README_zh.md) 建立环境。若缺少 `py`，使用已核实的 Python 3.12 可执行文件。独立目录中运行

```powershell
Set-Location .\backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest
Set-Location ..\frontend
npm.cmd ci
npm.cmd test
npm.cmd run build
npm.cmd audit
Set-Location ..
$env:DATALENS_DATA_DIR = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
.\scripts\start-windows.cmd
```

用独立工具环境执行 `pip-audit -r backend/requirements-lock.txt --no-deps --disable-pip`。浏览器核对工作台、质量概览和[两步处理](PRODUCT.md#数据预处理与数据版本管理)，保存派生、导出 CSV、下载脚本。传入相同父文件和新输出路径运行脚本，比较 `Get-FileHash` 的 SHA-256。停止后重启，核对原件及派生历史。

在端口 8080 空闲的 Docker Compose 环境中，从仓库根目录运行 `python3 scripts/check-compose-persistence.py`。脚本创建唯一项目和命名卷，通过回环代理上传八行样本、执行中位数填充与整行去重，保存并记录原件与派生 CSV 的 SHA-256。关闭和移除容器后保留卷，再启动并核对两份文件、摘要与同源历史。GitHub Actions 的 `containers` 任务运行同一脚本。发布前复核依赖和基础镜像风险并记录实际结果。

### 4. 创建空仓库并验证 CI

负责人在 GitHub 选择 **New repository**，将 Owner 设为 `zyx-ux`，Repository name 填 `DataLens`，Visibility 选 **Private**。关闭 **Add README**，将 **Add .gitignore** 和 **Add license** 保持为 None，然后创建空仓库。确认 Actions 有运行权限。复制 **Quick Setup** 中的 HTTPS 或 SSH 地址，使用 Git 凭据管理器或 SSH 完成身份验证。在通过验收的独立发布副本中添加 `github` 远端。

```powershell
$repoUrl = Read-Host 'GitHub clone URL'
git remote add github $repoUrl
git remote -v
$remoteRefs = @(git ls-remote --refs github)
if ($LASTEXITCODE -or $remoteRefs.Count) { throw 'Expected an empty, accessible repository' }
git push --dry-run --no-follow-tags github refs/heads/main:refs/heads/main
```

确认 URL、首次导入时的空远端及预演结果正确。获得发布授权后执行 `git push --no-follow-tags github refs/heads/main:refs/heads/main`。在 GitHub 的 Actions 页核对 Windows `test` 和 Ubuntu `containers` 两项都通过。

后续修复在原始开发仓库提交并复测，再从该仓库的 `main` 生成新的独立 bundle 与干净副本。推送前核对私有仓库仍指向上次验收的提交，并确认该提交是本地候选提交的祖先。预演显示为快进后推送 `main`，记录新提交的两项 CI 结果。

### 5. 创建分发标签并公开

确认 `git rev-parse HEAD` 与 `git ls-remote github refs/heads/main`、通过 CI 的提交一致。检查本地与远端标签列表。下例仅在负责人确定采用该名称且两处均无同名标签后执行。

```powershell
$releaseTag = 'v0.3.1'
git tag --list $releaseTag
git ls-remote --tags github "refs/tags/$releaseTag"
```

```powershell
git tag -a $releaseTag -m 'DataLens v0.3.1' HEAD
if ($LASTEXITCODE) { throw 'Tag creation failed' }
git show --no-patch $releaseTag
git push --dry-run github "refs/tags/$releaseTag"
```

核对后执行 `git push github "refs/tags/$releaseTag"`。确认标签工作流通过。需要将新标签存回原仓库时，先确认原仓库没有同名标签，再执行 `git -C $sourceRepo fetch --no-tags $candidate "refs/tags/${releaseTag}:refs/tags/${releaseTag}"`。历史标签按负责人选择单独审查和发布。避免全量镜像、批量推送标签或上传整个本机目录。

在 **Releases → Draft a new release** 选定已验证的分发标签，复制草稿正文并补充实际许可证及验证结果。确认归属、分支保护、Actions 日志和截图可公开，按负责人选择设置 Public，启用私密漏洞报告并核查 `SECURITY.md`。检查 Issue 表单、PR 模板、README 图片和链接后发布 Release。最后从公开页重新克隆并下载标签源码包，核对 LICENSE、启动脚本、依赖锁与演示流程，记录公开地址和最终提交。

### 维护者公开前确认

- [ ] 在 GitHub 的两个 README 中检查语言导航、截图、功能演示、徽章和手机端可读性。动态 CI 徽章的公开访问在变更可见性后复核。
- [ ] 在拟发布提交上亲自走一遍合成样本流程，核对质量概览、预处理、保存、导出和 Python 脚本复现。
- [ ] 核对 GitHub Actions 的 Windows 与 Docker 任务对应同一提交，复核日志和媒体可公开，确认私密漏洞报告渠道和负责响应的人。
- [ ] 核对分发标签名称、双语发布说明、许可证、第三方声明及源码打包内容，确认仓库归属、分支保护和公开时间。

官方操作参考：[首次导入](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github) · [管理 Release](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository) · [私密报告](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
