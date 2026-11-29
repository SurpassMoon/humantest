---
name: humantest
description: 用 YAML 动作 + Playwright/Chromium 做确定性网页测试。用于页面验收、回归重跑、陌生站点探索和快速搭用例。触发词：网页测试、页面验收、回归、跑用例、web test、browser test、playwright、UI test。
---

# humantest 网页测试

humantest 把网页测试分成两层：**动作**（YAML 写的原子业务动作，如 login / search / add_to_cart）和**用例**（用动作组合出的流程）。Playwright + Chromium 负责确定性执行，产出逐步截图、`trace.zip` 和 `report.html`。

AI 的职责是写用例、修选择器；执行本身必须可复现，不要让 AI 逐步决定点哪里。

## 什么时候用

- **页面验收**：需要证据证明一条真实用户流程能走通（截图 + trace + 报告）。
- **回归**：动作或页面改动后重跑已有用例。
- **陌生站点探索**：先摸清可操作元素，写成临时动作，跑通后再固化。
- 需要确定性执行，而不是人工点点点。

**不适用**：压力测试、像素级视觉比对、验证码/反爬绕过、真实支付或删除生产数据的操作。

## 开跑前必须确认

1. **目标不是生产环境。** 用户未明确授权时，只跑 `localhost`、`127.0.0.1` 或专用测试环境。远程地址必须由发起人确认；`run-case.ps1` 默认拒绝非本机地址，确认后加 `-AllowNonLocal`。
2. **不做破坏性操作。** 不真实付款、不删除业务数据、不群发消息；用演示数据。
3. **报告可能含敏感信息。** `trace.zip` 和截图会记录页面内容，外发前先审核。
4. **CI 或追求稳定时用 `--fast`**；体验/拟人测试才用默认的 `--human`。

## 项目位置

默认仓库：`C:\Users\Administrator.DESKTOP-42SPS5B\Documents\project\humanqa`

辅助脚本按下列顺序定位仓库：
1. 环境变量 `HUMANTEST_HOME`
2. 上面的默认路径
3. 当前目录（若 `pyproject.toml` 中 `name = "humantest"`）

都找不到就**停下来报告缺什么**，不要另建一套 runner。

下文用 `$repo` 表示仓库根目录，`$humantest = "$repo\.venv\Scripts\humantest.exe"`。

## 环境准备（首次）

辅助脚本与本 SKILL.md 同级的 `scripts/` 下：

```powershell
pwsh -NoProfile -File <skill目录>/scripts/setup.ps1
```

等价的手工命令（可重复执行）：

```powershell
Set-Location $repo
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -e '.[test]'
& ./.venv/Scripts/python.exe -m playwright install chromium
```

要求 Python 3.11+，在 Windows 本机可直接运行。

## 跑一条已有用例

本机没有现成目标时，用自带示例商店（脚本会自动起 demo 站、跑用例、关站、打印结论）：

```powershell
pwsh -NoProfile -File <skill目录>/scripts/run-demo-case.ps1 -Case cases/login.yaml
```

示例账号是 `demo` / `demo123`（脚本已设置）。输出末尾给出退出码和 `Report:` 路径。

对已有目标手动执行：

```powershell
Set-Location $repo
$env:QA_USER = '<账号>'
$env:QA_PASS = '<密码>'
& $humantest run cases/login.yaml --url https://staging.example.com/ --fast
```

或用带安全保护的封装（非本机目标需显式确认）：

```powershell
pwsh -NoProfile -File <skill目录>/scripts/run-case.ps1 `
  -Case cases/login.yaml -Url https://staging.example.com/ -Fast -AllowNonLocal
```

动作目录默认是仓库的 `actions/`；换站点时用 `--actions-dir <目录>`。

## 生成新用例

先看当前动作和输入：

```powershell
& $humantest actions list
```

模型走 OpenAI 兼容接口，三项都可配置：

```powershell
$env:HUMANTEST_BASE_URL = 'https://your-provider.example/v1'
$env:HUMANTEST_MODEL    = 'your-model'
$env:HUMANTEST_API_KEY  = '<key>'
& $humantest gen '登录后搜索机械键盘，加入购物车并结账' -o cases/generated.yaml
```

没有 API key 时 `run` 仍按 YAML 确定性执行，`gen` 会提示缺少配置。**生成的 YAML 先人工过一遍再跑**，不要直接当成已验收的用例。

## 编写动作和用例（摘要）

完整规则见仓库 `README.md` 的“编写动作和用例”，这里只放最小结构。

动作（`actions/<name>.yaml`）：

```yaml
name: search
inputs:
  keyword: {required: true}
steps:
  - op: type
    target: {role: searchbox, name: 搜索商品}
    value: '${inputs.keyword}'
success:
  - op: visible
    target: {role: button, name: '加入购物车：${inputs.keyword}'}
outputs:
  product: '${inputs.keyword}'
evidence: {screenshot: true, trace: true}
```

用例（`cases/<name>.yaml`）：

```yaml
name: 搜索加购
steps:
  - use: login
    with: {user: '${QA_USER}', password: '${QA_PASS}'}
  - use: search
    with: {keyword: 机械键盘}
  - use: add_to_cart
    with: {product: '${outputs.search.product}'}
```

约定：

- 按业务语义切动作（login、search、add_to_cart、checkout），不按点击次数切。
- 定位优先 `role` + 精确 `name`，其次 `label`，再 `text`；不要用脆弱的 CSS/XPath。
- 动作之间只用 `inputs` / `outputs` 传值，不共享全局状态。
- 密码等密钥用 `${ENV_NAME}`，由执行进程从环境变量读取。
- AI 自愈只在单个动作内部修选择器，不改用例、不重放已执行的操作。

## 失败时怎么定位

退出码：`0` 通过，`1` 运行失败，`2` 参数/配置/文件错误。

控制台每行是 `PASS|FAIL <标签> (<耗时>)`，标签形如：

```text
FAIL case step 2 / add_to_cart step 3 (click) (5.01s)
```

读法：`case step 2` 是用例里的第 2 个动作，`add_to_cart` 是动作名，`step 3 (click)` 是该动作的第 3 个执行步骤；`success N (...)` 是第 N 条成功断言，`inputs` / `outputs` 是传值环节。

报告路径是控制台最后一行的 `Report: ...`。打开 trace：

```powershell
& $repo\.venv\Scripts\python.exe -m playwright show-trace "$repo\reports\<run-id>\trace.zip"
```

`report.html` 每行对应一个步骤，列为 Step / Time / Result / Details / Screenshot。找第一条 `FAIL`：

- **Details**：Playwright 原始错误、断言差异，或 `environment variable X is unavailable`。
- **Screenshot**：失败瞬间的页面，确认是选择器不对、页面没加载，还是状态没到。

常见原因：

| 现象 | 多半是 | 处理 |
|---|---|---|
| `waiting for locator ...` 超时 | role/name 与页面不符，或元素不可见 | 打开页面核对可访问名称，改 `target` |
| `environment variable QA_USER is unavailable` | 运行进程没设环境变量 | 先设置变量再跑 |
| `unavailable output outputs.x.y` | 前序动作没成功或没声明 outputs | 先修前序动作，或补 `outputs` |
| `success ...` 失败 | 业务结果没出现 | 看截图确认流程是否真的走通 |
| `--url requires an absolute HTTP or HTTPS URL` | URL 不是绝对地址 | 补全协议和主机 |

配置了模型时，非密钥的 click/type 超时可能触发选择器自愈，Details 会写 `Selector repair: 旧 → 新`。自愈只修当次定位，YAML 不会变；稳定后应把新选择器写回动作文件。

## 交付格式

跑完至少写清：

- 用例名、目标 URL、执行模式（`--fast` 还是默认拟人）
- 退出码与结论
- 失败时：第一个失败步骤标签 + 原因
- 报告路径 `reports/<run-id>/report.html`；需要时把 `report.html` 或关键截图作为附件

## 约束

- 本 skill 只封装调用约定；runner 实现在 `src/humantest/`，不要在这里重写。
- 不改 runner 核心逻辑。发现 runner 的 bug 或缺失能力，另开 issue，不要在本任务里顺手改。
- 不动 `reports/` 之外的用户数据。
