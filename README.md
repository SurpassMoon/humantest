# humantest

用 YAML 组合网页测试用例，使用 Playwright 和 Chromium 执行。四个自带动作在本地示例商店覆盖登录、搜索、加购和下单。

## 在 Windows PowerShell 跑通示例

在解压后的项目根目录执行。需要 Python 3.11 或更新版本。

1. 安装项目、测试依赖和 Chromium。

   ```powershell
   python -m venv .venv
   & ./.venv/Scripts/python.exe -m pip install -e '.[test]'
   & ./.venv/Scripts/python.exe -m playwright install chromium
   ```

2. 在第一个 PowerShell 窗口启动示例站。

   ```powershell
   & ./.venv/Scripts/humantest.exe demo --port 8080
   ```

3. 在第二个 PowerShell 窗口进入项目根目录，设置示例账号并运行三个用例。

   ```powershell
   $env:QA_USER = 'demo'
   $env:QA_PASS = 'demo123'
   foreach ($case in 'login', 'search-and-cart', 'checkout') {
       & ./.venv/Scripts/humantest.exe run "cases/$case.yaml" --url http://127.0.0.1:8080/ --fast
       if ($LASTEXITCODE -ne 0) { throw "用例失败 $case" }
   }
   ```

运行全部自动化测试时，pytest 会自行启动本地示例站。

```powershell
& ./.venv/Scripts/python.exe -m pytest -q
```

## 执行和报告

默认 `--human` 使用带抖动的鼠标曲线、逐字输入、偶发输错后退格、步骤间停顿和减速滚动。用 `--fast` 关闭这些策略，用 `--headed` 显示 Chromium 窗口。操作超时默认 5000 毫秒，可用 `--timeout-ms` 修改。

控制台显示动作、步骤或断言编号及失败原因。每次浏览器运行写入独立的 `reports/<run-id>/`，包含 `report.html`、逐步截图和 `trace.zip`。用下列命令打开 trace，将示例路径替换为报告中的实际路径。

```powershell
& ./.venv/Scripts/python.exe -m playwright show-trace 'reports/<run-id>/trace.zip'
```

用例以退出码 0 表示通过，1 表示运行失败，2 表示参数、配置或文件错误。截图会遮盖 `input` 元素。Playwright trace 会保存浏览器操作、网络和页面快照，其中可能包含敏感数据，分享前应先审核。

## 编写动作和用例

在 `actions/` 中为每个业务动作建立一个 YAML 文件。运行 `humantest actions list` 查看已加载的动作和输入。以下是搜索动作的写法。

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

- `inputs` 支持必填、字符串默认值和 `secret: true`。密钥输入必须使用 `${ENV_NAME}`，值由执行进程从环境变量读取。
- `steps` 支持 `goto`（相对或绝对 HTTP URL）、`click`、`type`、`press`（Playwright 键名）和 `scroll`（整数 `pixels`）。定位器使用精确的角色及名称、label 或可见文本。唯一的角色可省略名称。
- `success` 支持 `visible`、`text`（包含指定文本）和 `url`（对完整 URL 做 glob 匹配）。动作通过全部断言后才发布 `outputs`。
- `evidence.screenshot` 控制通过步骤的逐步截图，失败时总会尝试截图。`evidence.trace` 控制该动作在全局 trace 中是否单独分组。两项默认开启。

用例仅组合动作。后续动作通过 `${outputs.<action>.<key>}` 获取此前同名动作最近一次成功执行的输出。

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

指向自己的测试站时，准备与目标站匹配的动作和用例。用 `--url` 设置起始地址，用 `--actions-dir` 指定该站的动作目录，例如 `humantest run cases/smoke.yaml --actions-dir my-actions --url http://localhost:3000/ --fast`。

## 模型配置

在当前 PowerShell 会话中通过环境变量设置 OpenAI 兼容接口。

```powershell
$env:HUMANTEST_BASE_URL = 'https://your-provider.example/v1'
$env:HUMANTEST_MODEL = 'your-model'
$env:HUMANTEST_API_KEY = 'your-api-key'
& ./.venv/Scripts/humantest.exe gen '登录后搜索机械键盘，加入购物车并结账' -o cases/generated.yaml
```

`gen` 会根据动作目录生成并校验 YAML。输出路径需要是新文件。没有 API key 时，`run` 继续按 YAML 确定性执行，`gen` 会提示缺少配置。

配置模型后，runner 可以在非密钥输入的点击或输入操作等待目标超时时，将当前定位器和经过已知密钥值过滤的页面无障碍快照发给模型。只有替换定位器通过可操作性检查才继续执行，并在报告中记录替换。已执行的用户操作不会重放，YAML 文件保持原样。

## 作为智能体技能使用

`skills/humantest/` 是给 Multica 智能体直接调用本工具的 skill，包含了什么时候用、开跑前的安全检查、命令模板、动作编写摘要和失败定位方法。它只封装调用约定，runner 仍以本仓库为准。

`scripts/` 下的辅助脚本可按需使用：

```powershell
# 首次准备环境（建 venv、装依赖和 Chromium），可重复执行
pwsh -NoProfile -File ./skills/humantest/scripts/setup.ps1
# 起示例站、跑一条用例、关站并打印结论
pwsh -NoProfile -File ./skills/humantest/scripts/run-demo-case.ps1 -Case cases/login.yaml
# 对已有目标跑用例；非本机地址需确认后显式加 -AllowNonLocal
pwsh -NoProfile -File ./skills/humantest/scripts/run-case.ps1 -Case cases/login.yaml -Url https://staging.example.com/ -Fast -AllowNonLocal
```

把 skill 导入 Multica 工作区时，把目录打成 zip 再导入：

```powershell
Compress-Archive -Path ./skills/humantest/* -DestinationPath ./humantest-skill.zip -Force
& "$env:MULTICA_CLI_PATH" skill import --file ./humantest-skill.zip --output json
```

## 目录

- `actions/` 放可复用的业务动作。
- `cases/` 放基于动作组合的示例用例。
- `skills/humantest/` 是封装本工具的智能体 skill，含 `SKILL.md` 和 `scripts/` 辅助脚本。
- `src/humantest/` 包含 CLI、runner、模型适配和 `site/` 静态示例站。
- `tests/` 包含 YAML、参数、输出传递、断言、错误证据和本地浏览器测试。
