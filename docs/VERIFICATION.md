# DataLens 验收记录

## v0.3.1 首次公开发布候选 · 2026-12-17

- 在 Windows、Python 3.12.16 与 Node.js 24.21.0 环境复测，后端 114 项、前端 45 项及生产构建通过。npm 与 Python 固定依赖审计均报告 0 个已知漏洞，Python 审计提示固定依赖可补充分发包哈希。
- 在仓库外独立数据目录启动实际界面。Playwright 通过浏览器文件选择器上传八行合成 CSV，核对质量概览，配置中位数填充与整行去重，核对预览行数 8 → 7、缺失 1 → 0，并实际下载 `process.py`。独立脚本复现结果 SHA-256 为 `9d269a5bcd4b9ef68b21ac525c6c18fa51fb1f913eabff7b00124fe01213477c`。动画从浏览器截取的画面生成，保留原始静态截图。[演示来源](screenshots/README.md)
- [容器持久化测试](../scripts/check-compose-persistence.py) 使用合成样本和唯一命名卷，保存派生版本并记录 CSV 哈希，重建容器后核对原件、派生文件和处理历史。当前本地环境无 Docker CLI，由 GitHub Actions 的 Ubuntu 任务实际执行；对应候选提交的云端结果和哈希随独立发布副本记录。

## 独立 Python 脚本摘要编码修复 · 2026-12-16

- 首次私有推送 `a597e645` 的 CI 运行 `49781496838` 中，Docker 构建、启动及代理上传通过。Windows Python 3.12.10 执行后端测试时 110 项通过、1 项失败。包含中文参数的独立脚本用非 UTF-8 标准输出打印摘要时抛出 `UnicodeEncodeError`，后续前端步骤被跳过。
- 本地用严格的 cp1252 输出流复现异常。新增回归在真实 Python 子进程中分别指定 UTF-8、cp1252 和 GBK，检查退出状态、摘要、SHA-256、原件与 API 导出的 CSV 字节。修复前新增用例在 cp1252 失败，修复后新旧复现用例共 6 项通过。测试夹具还逐字核对 `1.2345678901234567` 和 `18446744073709551617`。
- 在 Windows、Python 3.12.16、Node.js 24.21.0 和 npm 11.19.0 下，用仓库外数据目录运行 `python -m pip check`、`python -m pytest`、`npm.cmd test` 和 `npm.cmd run build`。依赖检查通过，后端 114 项与前端 45 项通过，生产构建通过。后续托管 CI 最终结果随对应的独立发布副本记录。

## 首发授权准备 · 2026-12-16

- 在 `44e5e38` 的独立 bundle 副本复测。Windows、Python 3.12.16、Node.js 24.21.0、npm 11.19.0。锁定安装、`pip check`、后端 111 项测试、前端 45 项测试及生产构建通过。npm 审计报告 0 个已知漏洞，安装仍提示 esbuild 安装脚本未列入 `allowScripts`。
- 预检 bundle 只包含 `refs/heads/main`。副本的 184 个对象与 9 个提交的可达对象集合一致。复查 90 个历史路径、作者与提交者、文本内容、两份合成样本及三张截图。历史中文 README 有示例盘符路径，未发现真实上传文件或常见凭据特征。
- 维护者 `zyx-ux` 确认项目自有内容的 MIT 发布授权。三张截图仅展示合成样本，截图中的图标保留 [Lucide 与 Feather 版权声明](../THIRD_PARTY_NOTICES.md)。首次私有导入使用含正式许可证的最终提交，交付时随 bundle 提供对应提交的复验记录。后续托管 Actions、Docker 和公开前人工检查见[发布手册](RELEASE.md)。

## 首次 GitHub 发布准备复测 · 2026-12-15

Windows、Python 3.12.16、pip 26.3、pytest 9.0.3、Node.js 24.21.0、npm 11.19.0、Vitest 4.1.12、Vite 7.3.8、Git 2.55.0.windows.5。起点为干净的 `main`（`d2f112b`）。本文的临时路径用功能名称代替。发布决策与操作见[发布手册](RELEASE.md)。

### 安装、测试和审计

| 范围 | 执行与结果 |
| --- | --- |
| 仓库基线 | `backend/` 执行 `.\.venv\Scripts\python.exe -m pytest`，111 项通过。`frontend/` 执行 `npm.cmd test` 和 `npm.cmd run build`，45 项通过，类型检查及生产构建成功。 |
| 独立目录 | `git archive` 提取基线的 `backend`、`frontend`、`docs/examples`。新建 Python 3.12 虚拟环境，以 `python -m pip install --only-binary=:all: -r backend/requirements-dev.txt -c backend/requirements-lock.txt` 解析安装。`pip freeze` 与最终锁的 26 项一致，剔除了旧环境额外的 `certifi`、`httpcore` 和 `httpx`。`python -m pip check` 通过，`backend/` 的 `python -m pytest -q` 再次通过 111 项。 |
| 新前端目录 | `npm.cmd ci --prefer-offline --no-audit` 安装 102 个包。npm 提示 `esbuild@0.28.2` 的安装脚本未列入 `allowScripts`。`npm.cmd test` 再次通过 45 项，`npm.cmd run build` 通过。可复用下载缓存。 |
| 依赖风险 | 仓库前端 `npm.cmd audit --json` 报告 152 个依赖，漏洞数 0。独立安装 pip-audit 2.10.1，`python -m pip_audit -r backend/requirements-lock.txt --no-deps --disable-pip --progress-spinner off` 报告 0 个已知漏洞。扫描器提示补充哈希。Python 锁固定版本，缺少分发包哈希。结论限于检查时的版本和漏洞库。 |
| 配置 | 用 PyYAML 解析工作流、两份 Issue 表单及 Compose，核对 Actions 三个 v6 标签的提交 ID。用 pip 的 `--dry-run --ignore-installed --only-binary=:all:` 与 manylinux x86-64 平台参数、`-r backend/requirements.txt -c backend/requirements-lock.txt` 预解析运行包。该检查使用 Windows 解释器。Docker CLI 缺失，容器构建、卷权限、Nginx 联调和 GitHub 托管任务留待目标环境实测。 |

### Windows 联调和计算复核

- 在上述临时源码目录放入最终启动脚本和锁。`DATALENS_PYTHON` 指向本机 Python 3.12，`DATALENS_DATA_DIR` 指向仓库外新目录，`DATALENS_API_PORT=8189`。运行 `scripts\start-windows.cmd` 创建另一套 `backend/.venv` 并直接安装锁，复用刚安装的前端依赖。启动期间代理短暂返回 500，Uvicorn 就绪后 `127.0.0.1:5173/api/health` 返回 `ok`。`Ctrl+C` 后确认两端口均释放。缺少 `py` 的机器验证了显式路径分支。
- 浏览器操作真实文件选择器上传[人工样例](examples/quality_example.csv)，查看质量概览，运行 `value` 中位数填充与整行去重。前端日志中错误与警告均为 0。[截图](screenshots/README.md)只取本轮合成数据。内置企鹅样本为 144 行、14 个缺失单元格，API 第二页 10 行。
- 通过 Vite 代理用临时 Node 脚本独立计算并断言。七个有效值的均值 23、样本标准差 33.51616525399845、样本方差约 1123.3333。缺失率 1/32，重复 2、冗余 1、常量 1，IQR 上界 12.5，严格越界 1，Z-Score 阈值 3 时为 0。按站点每日检查缺口分别为 2 和 0。顺序插值第 4 行得到跨站的 10.5，表明质量分析的分组与排序仅作用于该项检查。
- 对中位数填充及整行去重执行预览、保存、导出，结果 7 行 × 4 列、0 个缺失。将 API 返回的 Python 源码传给独立环境 `python -I -` 执行，输出与导出逐字节一致，SHA-256 为 `9d269a5bcd4b9ef68b21ac525c6c18fa51fb1f913eabff7b00124fe01213477c`。保存前后原件均与输入相同，SHA-256 为 `000c11d818ae83e7413fc0edb484e0fc099147a0ed6a1e413428472a2ca8c3c0`。另有三组 pytest 独立文件回放测试。
- 通过代理分别提交 100,001 行、500,004 单元格和 129 列测试体，均返回 413。Node 直接发送 10 MiB + 1 字节至 Vite 时出现一次 `ECONNRESET`。直连 Uvicorn，声明同一长度并使用 `Expect: 100-continue` 得到 `413 file_too_large`。正常界面在发送前检查 `File.size`。直接 API 调用者应预检字节数。
- 临时副本 `backend/` 执行 `.\.venv\Scripts\python.exe benchmark.py`。合成 420,000 × 19，24,925,157 字节。默认 413，隔离扩容配置上传 19.298 秒、预览 3.421 秒、保存 17.773 秒、导出 0.031 秒、末行读取 1.141 秒。进程峰值工作集 720.2 MiB，包含客户端。结果 400,000 行、24,292,958 字节，原件及派生校验通过。单次单机结果，不代表并发容量。

### 版本与数据边界

基线 `git log --all` 共 6 个提交，`main` 与两个标签可达 99 个文件内容对象、68 个历史路径。复查作者、提交者、标签作者、提交说明、历史路径及对象内容。常用凭据、邮箱、个人标识、数据库与个人目录特征扫描未在发布历史中发现用户数据或密钥。两份 CSV 为项目合成样本。历史中文 README 曾使用盘符路径举例。当前运行路径由项目位置或启动配置决定。额外检查发现本机对象库存在历史引用范围外的私人文件痕迹。只发布已审查引用，禁止直接分享工作目录或 `.git`。模式检查存在漏检可能。Git 提示部分工作副本 LF 将转为 CRLF，两个 CSV 已固定 LF。

### 发布副本复核

- `git config --get-regexp '^user\.(name|email)$'` 无结果。准备阶段的本地提交仅在各次 `git commit` 命令中用 `-c user.name=Codex -c user.email=codex@localhost` 沿用仓库原有自动化署名。个人、仓库及全局身份配置均保持原状。负责人在正式发布前核实署名。
- 对 `ce3edd3` 执行 `git clone --no-local --no-tags --single-branch --branch main` 时，副本无标签引用，但 `git fsck --full --no-reflogs --unreachable` 列出两个旧的附注标签对象。比对对象列表，仅多出这两个已核实标签对象。
- 改用[发布手册](RELEASE.md)中的 `git bundle create` 单独打包 `refs/heads/main`，验证并克隆。副本 `HEAD` 一致，90 个跟踪文件，8 个提交、42 个树、129 个文件内容对象。`git cat-file --batch-all-objects` 所列对象与 `git rev-list --objects main` 完全相符。无额外对象，无私人文件痕迹。三张截图及八行样例与源文件 SHA-256 一致。两种克隆均在本机临时目录执行。
- 在上述 bundle 副本新建虚拟环境，直接 `pip install -r requirements-lock.txt` 后 `pip check` 通过，`python -m pytest -q` 通过 111 项（11.89 秒）。`npm.cmd ci` 安装 102 个包，仍提示 esbuild 安装脚本，`npm.cmd test` 通过 45 项，`npm.cmd run build` 通过类型检查并构建 4,412 个模块。测试后 Git 工作区干净。更新本记录和发布手册后，原仓库 79 处 Markdown 相对链接、锚点或图片引用均能解析。

## 0.3.0 本地验收 · 2026-12-15

Windows、Python 3.12.16、pytest 9.0.3、Pandas 3.0.1、NumPy 2.4.2、Node.js 24.21.0、npm 11.19.0、Vitest 4.1.12、Vite 7.3.8。基线 `main` 与 `v0.2.0` 均指向 `68e9832`，起始工作区干净。所有测试数据来自人工生成记录或仓库合成样本。

### 依赖、测试与构建

| 工作目录 | 实际命令 | 结果 |
| --- | --- | --- |
| `backend/` | `.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt` | 依声明同步，pytest 从 9.0.2 更新至 9.0.3 |
| `frontend/` | `npm.cmd ci --prefer-offline --no-audit` | 按锁文件安装 102 个包 |
| `backend/` | `.\.venv\Scripts\python.exe -m pytest` | 基线 72 项、P0 97 项，最终 6 个测试文件共 111 项通过 |
| `frontend/` | `npm.cmd test` | 基线 31 项、P0 40 项，最终 6 个测试文件共 45 项通过 |
| `frontend/` | `npm.cmd run build` | P0 和最终版本均通过 `vue-tsc --noEmit` 与 Vite 生产构建 |

初次沙箱运行时 pip 无法获取固定版本、npm 与 Vitest 启动子进程遇到 `EPERM`、pytest 访问临时路径时 20 项初始化失败。授权后重跑成功。首次新增历史接口时 `list` 方法遮蔽内建类型，已延迟求值类型注解并全量复测。npm 提示 `esbuild@0.28.2` 安装脚本未列入 `allowScripts`，实际构建成功。Git 提示工作副本 LF 将转换为 CRLF。

### 功能、数据与复现

- 单元及接口测试覆盖缺失处理、整行和字段组合去重、两种异常方法及三种处理、字段删除与重命名及顺序调整、类型转换、三类条件筛选、缩放、编码、配置复用与步骤重跑。对全缺失、常量、结果为空、列名冲突、非法时间、精度丢失、数值下溢和展开超限执行错误路径测试。
- 在 `tmp_path` 中上传带 BOM 的合成 CSV。预览后文件数与历史不变。保存两代派生并重建应用，核对父子关系、显式文本类型、每步变更及摘要链。模拟 SQLite 写入失败，确认摘要与新文件回滚。更改临时派生文件后导出返回 409。相同内容不同 ID 的预览指纹不可互用。
- 模拟 V0.2 无摘要校验值的数据库。`18446744073709551616` 和 `18446744073709551617` 在重算后识别为两个文本值，常量数为 0，派生后仍逐字保留。V0.1 上传、行宽校验、分页、类型、描述统计和重启读取，以及 V0.2 质量分析均由全量测试覆盖。
- 分三组在独立进程以 `python -I process.py input.csv output.csv` 运行生成的代码，覆盖插值、编码、缩放、异常截断、筛选、日期转换及引号和换行参数。输出与导出 CSV 逐字节一致，已有输出路径会阻止写入。

### 真实页面和 API

后端用独立的仓库外临时 `DATALENS_DATA_DIR`，执行 `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8193`。前端设 `DATALENS_API_PORT=8193`，执行 `node.exe node_modules/vite/bin/vite.js preview --port 4193`。通过本机代理以 `Invoke-RestMethod` 上传[八行样例](examples/quality_example.csv)。内置浏览器打开生产构建并检查以下项目。

- 质量概览显示 1 个缺失单元格、3.13% 缺失率、2 个重复记录、1 个冗余记录、1 个潜在异常和 1 个常量字段。按 `site` 每天采样，A 缺 2026-01-02 至 2026-01-03 两点，B 连续。企鹅示例第 2 页显示 11–20 / 144 行，`body_mass_g` 有效数 141、缺失 3、均值显示 3,980.4255。
- 在 `value` 上中位数填充后整行去重，8 行变为 7 行、4 列保留、缺失由 1 降为 0。保存配置，撤销末步，改成线性插值后第 4 行显示 10.5 和未来信息警告。复用配置重新执行得到 7 行。保存派生后核对两步历史、时间、输入和输出 SHA-256，切回父版本核对原始质量报告。
- 下载的 `process.py` 与预览返回脚本的 SHA-256 一致。用该脚本对原样例独立复现，输出和浏览器导出的派生 CSV 均为 `9d269a5bcd4b9ef68b21ac525c6c18fa51fb1f913eabff7b00124fe01213477c`。原件为 `000c11d818ae83e7413fc0edb484e0fc099147a0ed6a1e413428472a2ca8c3c0`。
- 检查桌面、320 和 768 像素宽度，窄屏无整页横向溢出。检查时控制台错误与警告均为 0。联调后补充了导出文件名响应头、预览绑定父 ID、派生精度与保存内存保护，以上后端调整经自动化测试复核。最终文件名由 API 测试验证。未逐一手工操作所有参数，文件选择器、拖放、多浏览器、实体移动设备和高并发未在本轮验证。

### 42 万行容量实测

在 `backend/` 执行 `.\.venv\Scripts\python.exe benchmark.py`。每次新建独立临时目录。合成 420,000 行、19 列，共 7,980,000 个单元格、24,925,157 字节，包括唯一行号、20 个组和 17 列数值。`x0` 每 10 行缺失一次，共 42,000 个空值。默认 10 MiB 上传限制返回 413，行数和单元格数也超过默认 100,000 行与 500,000 单元格。隔离 `create_app` 实例设置 48 MiB、450,000 行、8,500,000 个单元格，列数仍限 128。

| 阶段 | 初测耗时 | 最终复测耗时 | 复测结束时工作集 | 复测截至该阶段的峰值 |
| --- | ---: | ---: | ---: | ---: |
| 默认上限拒绝 | 0.003 s | 0.002 s | 114.1 MiB | 129.3 MiB |
| 扩容实例上传、解析、统计、持久化 | 20.272 s | 16.031 s | 118.6 MiB | 720.3 MiB |
| 中位数填充 `x0`，保留 `id < 400000`，预览 | 3.491 s | 4.279 s | 122.8 MiB | 720.3 MiB |
| 重跑、校验、统计及正式保存 | 24.922 s | 21.073 s | 130.2 MiB | 720.3 MiB |
| 导出派生 CSV | 0.031 s | 0.029 s | 153.4 MiB | 720.3 MiB |
| 每页一行读取末行 | 1.182 s | 1.112 s | 152.7 MiB | 720.3 MiB |

两轮均得到 400,000 行、19 列、0 个缺失单元格，导出 24,292,958 字节，最后一行 ID 为 399999。已核对原件字节及导出摘要。初测进程峰值 1,091.9 MiB，保存前释放中间表后复测为 720.3 MiB。计时使用 `perf_counter` 包围 FastAPI `TestClient` 单次请求，排除生成输入和浏览器网络耗时。Windows `GetProcessMemoryInfo` 记录整个 Python 进程工作集及累计峰值，包含测试客户端、输入和服务端。两轮为单机观测，不能据此推断并发吞吐或稳定提速。

日常入口继续执行默认资源上限。扩容前建议按可用内存设置总预算，优先评估分块解析、分页索引及限制同时运行的全表任务，并以精确分位数、去重与逐字节复现作为回归条件。

### 安全检查

- `.\.venv\Scripts\python.exe -m pip check` 通过。用 `pip list --format=freeze` 生成仓库外清单，`pip-audit -r <清单> --no-deps --disable-pip --progress-spinner off` 审计 30 个包，报告 0 个已知漏洞，扫描器提示可补充哈希。`npm.cmd audit --json` 覆盖 152 个依赖，报告 0 个已知漏洞。结论限于本次审计范围和漏洞库。
- 检查 `git diff --cached --check`、暂存差异、已跟踪路径、忽略规则及常见凭据特征。容量脚本只生成合成数据。运行数据、依赖目录、测试日志、CSV 导出和构建产物均排除在提交范围外。

## 0.2.0 本地版本复核 · 2026-12-15

复核环境为 Windows、Python 3.12.16、pytest 9.0.3、Node.js 24.21.0、npm 11.19.0、Vitest 4.1.12 和 Vite 7.3.8。测试、构建和联调使用仓库外的独立目录。

### 自动化与构建

| 工作目录 | 命令 | 结果 |
| --- | --- | --- |
| `backend/` | `& $releasePython -m pytest` | 5 个测试文件共 72 项通过 |
| `backend/` | `& $releasePython -m pip check` | 依赖关系正常 |
| `frontend/` | `npm.cmd test` | 5 个测试文件共 31 项通过 |
| `frontend/` | `npm.cmd run build -- --outDir $buildOutput` | `vue-tsc --noEmit` 和 Vite 生产构建通过 |

`$releasePython` 指向按 `requirements-dev.txt` 安装的独立虚拟环境，原 `backend/.venv` 保留 pytest 9.0.2。`DATALENS_DATA_DIR` 指向新建的临时数据路径。首次从仓库根目录运行 pytest 时，5 个测试文件因 `ModuleNotFoundError: app` 收集失败。切换到 `backend/` 后全量通过。

`$buildOutput` 为仓库外新路径。Vite 提示此类目录需自行管理清理。复跑构建生成的 8 个文件与本轮浏览器联调版本的 SHA-256 摘要逐一匹配。

### 回归与合成数据

- 用 FastAPI `TestClient` 上传[八行样例](examples/quality_example.csv)，核对 8 行、4 列、1 个缺失单元格、1 行含缺失、整表缺失率 1/32、`value` 缺失率 1/8。`stable` 为零方差字段，常量字段共 1 个。
- 整行比较有 1 个重复组，重复记录 2 条、冗余 1 条。仅比较 `site` 有 2 组，重复记录 8 条、冗余 6 条。
- `value` 按 1.5 倍 IQR 得到上界 12.5，仅第 8 行的 99 被标记为 `upper`。Z-Score 阈值为 3 时标记数为 0。
- 按 `site` 分组、每天采样，A 组在 2026-01-02 至 2026-01-03 连续缺失两点，B 组连续。重建应用并读取同一临时目录，数据集摘要、质量报告及上传原件字节均与重启前一致。
- 内置企鹅样例为 144 行、7 列、14 个缺失单元格，第二页默认返回 10 行。V0.1 的上传、类型、分页、描述统计及持久化由回归测试覆盖。
- 使用接近 `10¹⁶` 的观测值验证上下界舍入后的异常方向。另在临时目录执行概览、字段质量、异常检测三类生成的 Python 代码，核对超大整数输入下的指标与后端一致。精度限制见[架构与 API](ARCHITECTURE.md)。

### 页面与安全

- 本轮浏览器联调使用 `127.0.0.1:4175` 的构建预览和端口 `8173` 的 API。检查文件选择与上传、预览翻页、类型、描述统计、六个质量视图、缺失搜索与排序、重复统计、IQR 与 Z-Score 切换、方法与代码、按组缺失区间。375 和 320 像素宽度下验证移动导航，320 像素时页面无整体横向溢出，浏览器控制台错误数为 0。
- 检查 Host 校验、上传文件名处理和跨站请求。非法 Host 返回 400，存储文件名由服务端生成，未知数据集 ID 返回 404，跨站 `text/plain` 上传返回 415。检查范围内未发现宽松的跨域授权。
- `npm.cmd audit --json` 覆盖 152 个依赖，报告 0 个已知漏洞。`pip-audit` 2.10.1 检查生产依赖及升级 pytest 后的隔离环境。对该环境 26 个已安装包运行 `pip-audit -r installed-dependencies.txt --no-deps --disable-pip --progress-spinner off`，报告 0 个已知漏洞。扫描器建议为固定版本清单补充哈希。审计结果限于当次数据库及所检查的包。
- 检查 Git 候选路径和内容、忽略规则及样本来源。纳入的 CSV 为内置合成企鹅数据和八行人工观测数据。用户上传、数据库、凭据、依赖目录、日志及构建产物均排除在提交范围外。
- 本轮覆盖本机单用户、单浏览器和模拟窄屏。高并发、其他浏览器引擎、实体移动设备和拖放上传仍待单独验证。下方容量数据来自早期联调。

## V0.2 早期开发验收 · 2026-12-14

2026-12-14 在 Windows 上使用 Python 3.12.16、Node.js 24.21.0 和 npm 11.19.0 验证。所有上传和分析仅使用人工生成的数据与内置示例。测试服务使用仓库外的独立临时目录。

### 自动化检查

| 工作目录 | 命令 | 开发前 | V0.2 |
| --- | --- | --- | --- |
| `backend/` | `.\.venv\Scripts\python.exe -m pytest` | 22 项通过 | 69 项通过 |
| `frontend/` | `npm.cmd test` | 7 项通过 | 29 项通过 |
| `frontend/` | `npm.cmd run build` | 通过 | Vue 类型检查和 Vite 生产构建通过 |

后端覆盖 CSV 边界、上传、持久化、API 参数、分组和数值计算。前端覆盖请求参数、格式化、动态方法说明、表格渲染、排序、热力图列顺序、阈值切换和过期响应的处理。另在临时目录实际执行了 11 组生成的 Python 示例并与后端关键结果核对。

### 页面和 API 联调

默认端口已占用。后端在 `backend/` 设置 `DATALENS_DATA_DIR` 指向临时目录后运行以下命令。

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8172
```

前端在 `frontend/` 使用构建后的产物进行验收。

```powershell
$env:DATALENS_API_PORT = '8172'
node.exe node_modules/vite/bin/vite.js preview --port 4174
```

通过内置浏览器访问 `http://127.0.0.1:4174/`，通过同源代理调用 API。检查了桌面、768、375 和 320 像素宽度下的主要视图。页面测试使用文件选择器上传，未单独模拟拖放。

- 回归了上传后自动预览、数据集切换、从第 1 页翻到第 2 页、每页改为 20 行、字段类型、描述性统计及原有缺失图。内置企鹅示例仍为 144 行、7 列、14 个缺失单元格。
- 使用[合成 CSV](examples/quality_example.csv)核对了 8 行、4 列、1 个缺失单元格、1 行含缺失值、2 条完全重复记录、1 条冗余记录和 1 个常量字段。整表缺失率为 1/32，页面保留两位小数显示 3.13%。按 `site` 和 `stable` 组合检测得到 8 条重复记录，6 条冗余记录。
- IQR 倍数 1.5 时，`value` 的上界为 12.5，第 8 行的 99 被标记。切换 Z-Score 后默认阈值为 3，标记数为 0。手动改为 2 时标记数为 1。切回 IQR 后倍数恢复到 1.5。查看了箱线图、参数说明和对应 Python 代码。
- 按 `site` 分组、每天采样时，A 组从 1 月 2 日到 3 日连续缺失两个点，B 组连续。改为每小时采样时，A 组和 B 组分别缺失 94 和 69 个点。无日期、无可解析时间、全缺失和常量字段均显示相应提示。
- 核对了上传原件与测试输入的字节一致性。只有表头的 CSV 返回 `400 empty_dataset`。未对任何已有用户数据执行测试。

### 容量和限制

一次 100,000 行、5 列的合成 CSV 联调中，概览经本地 HTTP 代理返回用时约 1.56 秒，检测到 25,000 个缺失单元格。热力图按每 2,000 行汇总为 50 段。25 个时间分组的第二页有 5 组，汇总仍覆盖全部 25 组。单次测量仅供参考，未进行高并发压测。

时间检查针对固定秒数间隔。每组预览前 20 个连续缺失区间，重复与异常分别预览前 50 条和 100 条。统计使用完整数据。未在多个浏览器引擎或实体移动设备上验证。输入上限、时间解析和浮点数限制见[架构与 API](ARCHITECTURE.md)。
