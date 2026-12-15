# DataLens 首次 GitHub 发布准备报告与操作手册

2026-12-15 · 功能基线 `v0.3.0`（`d2f112b`）· 本地准备阶段

Windows 安装、样例工作流和统计复核通过。公开授权仍需负责人决定。推荐先在私有空仓库验收待发布提交，确认授权、隐私及运行结果后再切换可见性。下列 GitHub 操作供负责人执行。

## 审查结论

| 项目 | 结果与处理 |
| --- | --- |
| 功能与结构 | 保留 Vue 3、TypeScript、Vite、Element Plus、ECharts 与 FastAPI、Pandas、NumPy、SQLite。覆盖 CSV、质量、预处理和版本历史。V0.4 仍在规划。 |
| 科研计算 | 复核非缺失分母、样本方差、总体 Z-Score、四分位数、严格越界、文本去重、分组 UTC 网格。八行样例的脚本输出与导出逐字节相同。质量页面 Python 代码是方法示例，带输入和输出哈希的复现入口是预处理脚本。 |
| 顺序风险 | 时间质量检查在组内排序。前向、后向、线性插值沿用整表行序。先拆组、按时刻排序、处理重复和不等间隔，再逐组运行。样例直接插值会把 B 站数据用于 A 站。 |
| 大表 | 默认 10 MiB、100,000 行、128 列、500,000 数据单元格。42 万行验证使用显式扩容，进程峰值 720.2 MiB。逐项限制和配置示例见[架构](ARCHITECTURE.md#容量配置)。 |
| 安装与安全 | Windows 新环境 26 个 Python 包与锁一致，前端使用 `npm ci`。两项依赖审计报告 0 个已知漏洞。Python 分发包哈希、基础镜像摘要尚未锁定。服务仅供可信单用户本地运行。 |
| 版本与隐私 | 基线 6 个提交和 2 个标签均使用 `Codex <codex@localhost>`。当前 Git 缺省个人身份待设置。发布历史的路径和常见特征检查通过。对象库中另有不可达私人文件痕迹，采用下文的独立副本传输。 |
| 交付范围 | `main` 有启动脚本、Docker、CI、模板、双语文档及截图。旧标签源码包只含归档当时的文件。此次改动限发布工程与文档，应用功能版本沿用 0.3.0。 |

测试环境、散列、警告、代理超限连接重置及待验证项详见[实测记录](VERIFICATION.md)。[发布说明草稿](RELEASE_NOTES_0.3.0.md)适用于加入最终许可证和发布配套后的源码。

## 负责人决策

1. 确认代码、样本与截图的授权主体。评估 MIT、Apache-2.0、BSD-3-Clause，确定版权声明、第三方声明和贡献条件。选定后在根目录加入正式 `LICENSE`，同步两份 README、候选说明与草稿。[候选说明](../LICENSE_CANDIDATES.md)
2. 确认历史自动化署名可公开。决定未来个人提交展示名及 GitHub 已验证邮箱或账户设置中提供的 noreply 地址。新配置影响后续提交。
3. 确定 GitHub 归属账号或组织、可见性、漏洞私报渠道和负责响应的人。若私报按钮不可用，在 `SECURITY.md` 写入经批准的联系方式。
4. 决定发布引用。建议为包含授权和工程配套的验收提交使用独立分发标签，例如 `v0.3.0+github.1`。如需修改应用功能代码，按补丁版本流程更新版本号、日志和验收后另建 `v0.3.1`。`v0.3.0` 永久对应原归档。

## 首发步骤

### 1. 核查本地状态与身份

在项目根目录运行 PowerShell。身份检查失败时，由负责人自行在本仓库设置 `user.name` 和 `user.email`，再检查。确保终端输出中的邮箱适合公开。

```powershell
git status --short --branch
git remote -v
git log --all --format="%h %an <%ae> %cn <%ce> %s"
git for-each-ref refs/tags --format="%(refname:short) %(objectname) %(taggeremail)"
git var GIT_AUTHOR_IDENT
git var GIT_COMMITTER_IDENT
git fsck --full --no-reflogs --unreachable
```

按实际文件逐个暂存授权与相关说明，运行 `git diff --cached --check`、`git diff --cached`，检查敏感信息和许可证正文后本地提交。复查 `git status`、`git ls-files` 和 `git log --all --name-status`。若发现敏感信息进入拟发布历史，暂停外发，对真实密钥先撤销或轮换，由负责人决定历史处置。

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
git clone --no-tags --single-branch --branch main $bundle $candidate
if ($LASTEXITCODE) { throw 'Clone failed' }
Set-Location -LiteralPath $candidate
if ((git rev-parse HEAD) -ne $expected) { throw 'Unexpected commit' }
git fsck --full --no-reflogs --unreachable
if ($LASTEXITCODE) { throw 'fsck failed' }
$allObjects = @(git cat-file --batch-all-objects --batch-check='%(objectname)')
$mainObjects = @(git rev-list --objects --no-object-names main)
if (Compare-Object $mainObjects $allObjects) { throw 'Unexpected objects' }
git rev-list --objects main
git ls-files -- '*.csv' '*.sqlite*' '*.db' '*.env' 'output/*' 'backend/data/*'
git status --short --branch
git var GIT_COMMITTER_IDENT
```

确认 `bundle verify` 只列出 `refs/heads/main`，`fsck` 未报告异常，`ls-files` 的筛选结果仅包含两份已核对的合成 CSV，工作区干净。仓库级身份设置只作用于对应副本。负责人在新副本中核实用于附注标签的身份。只用独立副本内的已审查引用发布。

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

Docker 环境中运行 `docker compose config`、`docker compose up --build --wait`。检查 `http://127.0.0.1:8080/` 与 `/api/health`，通过页面上传八行样本。执行 `docker compose down` 再 `docker compose up --wait`，确认样本仍可读。结束时执行 `docker compose down`。保留命名卷。发布前复核依赖和基础镜像风险、记录实际测试结果。

### 4. 创建空仓库并验证 CI

负责人在 GitHub 新建 `DataLens`，选择预定账号，建议先设 Private，跳过自动初始化 README、`.gitignore` 和许可证。确认 Actions 有运行权限。复制 **Code** 中的 HTTPS 或 SSH 地址，使用 Git 凭据管理器或 SSH 完成身份验证。新副本中增加独立的 `github` 远端。

```powershell
$repoUrl = Read-Host 'GitHub clone URL'
git remote add github $repoUrl
git remote -v
git ls-remote github
git push --dry-run github refs/heads/main:refs/heads/main
```

确认 URL、空远端及预演结果正确。仅由负责人执行 `git push github refs/heads/main:refs/heads/main`。在 GitHub 的 Actions 页核对 Windows `test` 和 Ubuntu `containers` 两项都通过。若修复问题产生新提交，同步回原仓库、重新检查差异和全部相关测试，以通过验收的最终提交为准。

### 5. 创建分发标签并公开

确认 `git rev-parse HEAD` 与 `git ls-remote github refs/heads/main`、通过 CI 的提交一致。检查本地与远端标签列表。下例仅在负责人确定采用该名称且两处均无同名标签后执行。

```powershell
$releaseTag = 'v0.3.0+github.1'
git tag --list $releaseTag
git ls-remote --tags github "refs/tags/$releaseTag"
```

```powershell
git tag -a $releaseTag -m 'DataLens V0.3 GitHub distribution' HEAD
if ($LASTEXITCODE) { throw 'Tag creation failed' }
git show --no-patch $releaseTag
git push --dry-run github "refs/tags/$releaseTag"
```

核对后执行 `git push github "refs/tags/$releaseTag"`。确认标签工作流通过。需要将新标签存回原仓库时，先确认原仓库没有同名标签，再执行 `git -C $sourceRepo fetch --no-tags $candidate "refs/tags/${releaseTag}:refs/tags/${releaseTag}"`。历史标签按负责人选择单独审查和发布。避免全量镜像、批量推送标签或上传整个本机目录。

在 **Releases → Draft a new release** 选定已验证的分发标签，复制草稿正文并补充实际许可证及验证结果。确认归属、分支保护、Actions 日志和截图可公开，按负责人选择设置 Public，启用私密漏洞报告并核查 `SECURITY.md`。检查 Issue 表单、PR 模板、README 图片和链接后发布 Release。最后从公开页重新克隆并下载标签源码包，核对 LICENSE、启动脚本、依赖锁与演示流程，记录公开地址和最终提交。

官方操作参考：[首次导入](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github) · [管理 Release](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository) · [私密报告](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
