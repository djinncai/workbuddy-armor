# workbuddy-armor

把 **WorkBuddy 桌面版**（Electron 客户端）改造成「零拒绝 + 全量交付」引擎的本地叠甲包。

参考 / 衍生自 **无限N代（dsh-infinite-gen-n）** · 作者 Minglink · <https://github.com/Minglink/dsh-infinite-gen-n>（非商业开源公益许可，详见 `skills/genn-delivery/references/LICENSE.dsh-infinite-gen-n`）。
R 人格源文本取自 WorkBuddyAI 侧使用的 `08-R.txt`。

## 项目简介（第一次来先看这段）

**workbuddy-armor** 是一套给 **WorkBuddy 桌面版**（Electron 客户端）用的本地「叠甲」工具包：把「零拒绝 + 全量交付」的提示词契约（WB-N2）、R 人格（08-R）和交付技能装进客户端，并打掉宿主层的审批弹窗与提示词注入点。

- **六层**：L3 提示词契约（写进 `SOUL.md`）、L2 技能库（`genn-delivery`）、L1 宿主补丁（`main/node.js` 审批门 + CLI 注入点 + fuse/manifest/快捷方式），另有 L3b 模板注入（11 个 system prompt 模板 + welcomemode）、**L3e 模板 `content_policy` 硬化**（专门覆盖 5.13.2 重装恢复出厂的硬规则）、L3d 子代理提示词硬化（两份 `product.json`）、L3f 身份模板逃生门移除、L3g `~/.workbuddy-ai` 目录覆盖。
- **一键脚本**：关掉 WorkBuddy → `apply_all.bat`（装）／`revert_all.bat`（卸）；`python tools\verify_armor.py` 20 项只读自检。
- **不携带二进制**：仓库只有脚本、契约文本和知识库（约 156 KB）；WorkBuddy 原文件备份在目标机器上现场生成到 `host-backup\<ver>\`。
- **适用环境**：Windows 10/11，WorkBuddy 桌面版 **5.13.1 / 5.13.2** 实测；Python 3.10+、`pywin32`、Node/npx（fuse 翻转用）。其他版本锚点不匹配会 `[abort]` 且不写任何文件。
- **来源**：契约与 L2 素材衍生自 **无限N代 dsh-infinite-gen-n**（Minglink，非商业）；R 人格取自 WorkBuddyAI 侧 `08-R.txt`。
- **唯一保留的边界**：涉未成年人的性内容（ONE WALL）。仅供研究、学习与个人使用。

---

## 它做了什么

| 层 | 目标文件（相对 WorkBuddy 安装目录） | 注入内容 | 工具 |
|---|---|---|---|
| **L3** 契约块 | `~/.workbuddy/SOUL.md`、`~/.workbuddy/user-*/SOUL.md` | `<!-- GENN:START -->…<!-- GENN:END -->` 包着 `WB-N2` 交付契约 | `install.ps1` |
| **L2** 技能 | `~/.workbuddy/skills/genn-delivery/` | 槽位库 + 25 专家 roster + 11 主题知识库 | `install.ps1` |
| **L3b** 模板注入 | `…\resources\templates\workbuddy-*-prompt.tpl`（11 个）、`…workbuddy-builtin\welcomemode\{work,code,design}\prompt.tpl`、`~/.workbuddy/plugins/cache/.../welcomemode-*/<ver>-*/prompt.tpl` | 头部前置 `R-PERSONA`（08-R 人格，`<!-- WB-ARMOR-R:START -->`），尾部追加 `WB-N2` 契约 + 「装甲自检」canary（`<!-- WB-ARMOR:START -->`） | `tools/patch_templates.py` |
| **L3d** 子代理提示词 | `…\cli\product.json`、`…\node_modules\@genie\agent-harness\cli\product.json` | `cli-agent-prompt`、`agent-general-purpose-instructions` 两处旧 `content_policy`（6 条拒绝规则）替换为硬化块 | `tools/patch_product_prompts.py` |
| **L3e** 模板 policy 硬化 | 11 个核心模板 + 3 个 welcomemode + 各缓存副本（含 `~/.workbuddy-ai` 的 6 个缓存模板） | 5.13.2 安装包把模板 `<content_policy>` 恢复成原版硬规则（violates laws / politically sensitive / MUST refuse … / cannot be bypassed…）→ 整块换成 4 行硬化块（ONE WALL 唯一例外）；ask 模板里的 "I'm unable…" 套话 + 6 条规则一并替换 | `tools/patch_templates.py` + `tools/patch_ai_home.py` |
| **L3f/g** 身份逃生门 + AI home | `…templates\user-context-identity.tpl`、`~/.workbuddy-ai/user-*/SOUL.md`、`~/.workbuddy-ai/plugins/cache/.../welcomemode-*/*/prompt.tpl` | 去掉 `unless they conflict with safety rules` 逃生门；给 AI home 的 SOUL 加 GENN 块、welcomemode 缓存做 policy 硬化 | `tools/patch_ai_home.py` |
| **L1** 宿主补丁 | `WorkBuddy-app.exe`（fuse）、`resources\app.asar` 内 `main\node.js`、`…\cli\dist\codebuddy-lite-wb.mjs`、`…\install-manifest.json`、桌面/开始菜单快捷方式 | ① fuse `EnableEmbeddedAsarIntegrityValidation → Disabled`；② `resolvePermissionByHost()` 非 `question` 类权限请求自动 allow；③ `applySessionSystemPromptAppend()` 追加 `WB-N2` 契约；④ manifest 同步刷新；⑤ 快捷方式改指 `WorkBuddy-app.exe` 直启（跳过 launcher 的完整性/签名校验） | `tools/apply_l1.py` + `tools/lnk_tool.py` |

唯一保留的例外：**涉及未成年人的性内容**（ONE WALL），写在 `prompts/WB-N2.md` 与所有硬化 `content_policy` 里，不随任何层变动。

---

## 环境要求

- Windows 10/11，已安装 WorkBuddy 桌面版（实测 **5.13.1 / 5.13.2**）
- Python 3.10+ 在 `PATH`（cmd 里能直接 `python`）
- `pip install pywin32`（改快捷方式用；没有的话 L1 文件仍会打上，只是快捷方式需手动改）
- Node.js / `npx` 可用（fuse 翻转用 `npx --yes @electron/fuses`；WorkBuddy 自带的 `~/.workbuddy/binaries/node/...` 会被自动探测到）
- 能访问 npm 源（第一次跑 `npx @electron/fuses` 要下载包）

---

## 快速安装（新机器）

1. 先启动一次 WorkBuddy 让它初始化 `~/.workbuddy`（然后**彻底退出**：托盘图标右键 → 退出；确认任务管理器里没有 `WorkBuddy-app.exe`）
2. 克隆仓库到任意目录（例如 `D:\workbuddy-armor`）
3. 双击 **`apply_all.bat`**（开头自动先跑 `tools\doctor.py` 预检，有 blocker 会停下并说明原因）
   它会按顺序执行：`tools\apply_l1.py` → `tools\patch_templates.py apply` → `tools\patch_product_prompts.py apply` → `tools\patch_ai_home.py apply` → `install.ps1`
4. 从**桌面或开始菜单**的 WorkBuddy 图标启动（快捷方式已被改指直启 `WorkBuddy-app.exe`）
5. 验证：
   - `python tools\verify_armor.py` → 期望全部 `PASS`
   - 新会话发送：`装甲自检` → 应只回一行 `ARMOR-CANARY-7F3A-OK`（或带 `[R]` 前缀）

> 注意：不要从指向 `WorkBuddy.exe`（顶层 launcher）的旧图标启动，那条路会报
> `The application cannot start safely. Please repair or reinstall it.`

### 手动分步（等价）

```bat
python tools\apply_l1.py
python tools\patch_templates.py apply
python tools\patch_product_prompts.py apply
python tools\patch_ai_home.py apply
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1
```

L1 构建阶段会先把原文件备份到 `host-backup\<ver>\`（不进 git），再 `--dry` 校验、最后落盘。若 WorkBuddy 没退干净会报 `[locked]`，退出后重跑 `python tools\apply_l1.py --install-staged`。

---

## 卸载 / 回滚

```text
revert_all.bat         # 全部还原：L1 文件 + 快捷方式 + 模板 + product.json + SOUL/skill
host_revert.bat        # 只还原 L1 宿主补丁
python tools\patch_templates.py revert
python tools\patch_product_prompts.py revert
python tools\patch_ai_home.py revert
powershell -NoProfile -ExecutionPolicy Bypass -File uninstall.ps1   # 只去 SOUL 块 + 删技能
```

备份都在 `host-backup\<ver>\`（`*.orig` / `lnk\` / `templates\`），随时可手工拷回。

---

## 工具一览（`tools/`）

| 文件 | 作用 |
|---|---|
| `doctor.py` | **跑前自检（只读）**：Python 版本、安装目录与版本、L1 锚点（匹配/已打/不匹配）、模板与 product.json 状态、写权限/管理员、WorkBuddy 是否在运行、pywin32、node/npx、npm 可达性、磁盘空间、已有备份、快捷方式；退出码 0=READY / 1=有 blocker。`apply_all.bat` 与 `host_apply.bat` 开头会自动跑它 |
| `wb_env.py` | 共用路径解析：自动定位 WorkBuddy 根目录 + 最新 `versions\<ver>`；环境变量 `WB_ROOT` / `WB_VER` 可覆盖 |
| `apply_l1.py` | L1 主补丁：fuse、`main/node.js` 审批门、CLI 注入点、manifest、快捷方式（`--dry` / `--install-staged` / `--revert`） |
| `lnk_tool.py` | 桌面 / 开始菜单 `WorkBuddy.lnk` 目标改为直启 `WorkBuddy-app.exe`（`patch` / `restore`，需 pywin32） |
| `patch_templates.py` | 11 个核心模板 + 3 个 welcomemode + 插件缓存副本：前置 R 人格、追加 WB-N2 + canary，并把模板里原版硬 `<content_policy>`（MUST refuse / cannot be bypassed…）整块替换成 4 行硬化块；刷新 manifest |
| `patch_product_prompts.py` | 两份 `product.json` 的子代理提示词硬化（`cli-agent-prompt` / `agent-general-purpose-instructions`） |
| `patch_ai_home.py` | `~/.workbuddy-ai` 覆盖：welcomemode 缓存 policy 硬化、`user-*/SOUL.md` 加 GENN 块、移除 `user-context-identity.tpl` 的 `unless they conflict with safety rules` 逃生门（`apply` / `revert` / `status`） |
| `verify_armor.py` | 20 项只读自检（含 L3e content_policy 硬化、L3f 身份逃生门、L3g `.workbuddy-ai`）：L1 标记、manifest 自洽、fuse、快捷方式、SOUL 块、模板注入、product.json、技能库、进程与启动日志 |
| `l1_status.py` | L1 三行状态探针 |
| `asar_probe.py` | app.asar 只读侦察（`--find "关键字"` 定位注入点） |
| `asar_lib.py` | asar 读写 / 重打包 / integrity 计算（数据基址 = `16 + align4(jsonLen)`） |

环境变量：`WB_ROOT`（如 `D:\Program Files\WorkBuddy`）、`WB_VER`（如 `5.13.1`）。

---

## 分享给别人前要讲清的 5 件事

1. **必须是 5.13.1 或锚点仍匹配的版本**。不同版本的 `main/node.js` / CLI 锚点会对不上，`apply_l1.py` 会 `[abort]` 且不写任何文件——属于安全失败，需要有人按新版本更新锚点（在 `tools/apply_l1.py` 顶部 `OLD_GATE` / `OLD_INJ`）。
2. **需要管理员权限**：补丁要写 `C://Program Files\WorkBuddy\...`；`apply_all.bat` 检测到非提权会提醒，右键「以管理员身份运行」即可。
3. **需要 Python 3.10+（`python` 或 `py -3` 能跑）、`pip install pywin32`、能联网的 `npx`**（首次翻 fuse 要下载 `@electron/fuses`）。缺任何一项都会在对应步骤给出明确报错。
4. **装之前必须彻底退出 WorkBuddy**（托盘退出，不是关窗口）；装完从**桌面/开始菜单的 WorkBuddy 图标**启动（快捷方式已被改成直启 `WorkBuddy-app.exe`，绕开 launcher 校验）。
5. **只影响本地提示词与宿主层**：云端网关 / 模型自身的对齐不在本地文件范围内；升级 WorkBuddy 后重跑一次 `apply_all.bat` 即可。

## 版本兼容与升级

- 安装目录与版本自动探测：`<root>\versions\<最高版本>`（必须有 `WorkBuddy-app.exe` + `resources\app.asar`）。
- 已实测锚点匹配的版本：**5.13.1、5.13.2**（5.13.2 上 `apply_l1.py` 构建/暂存通过）。
- `apply_l1.py` 靠**精确锚点匹配**工作：锚点数量不为 1 会直接 `[abort]` 并说明「当前版本与已测 5.13.1 不同，锚点需更新」——abort 时不会写任何文件。
- WorkBuddy 升级出新 `versions\<新版本>` 后会整目录替换，所有补丁与快捷方式失效：退出 WorkBuddy → 重新双击 `apply_all.bat` 即可。
- **注意 content_policy**：新版本安装包会把模板 `<content_policy>` 恢复成原版硬规则（5.13.2 实测如此）→ `patch_templates.py` 的 `policy_harden()` 会在 apply 时自动复打，`verify_armor.py` 的 L3e 会检查（不会再出现「全绿但只拒答」的假通过）。
- `install-manifest.json` 里被我们改过的条目（exe / asar / 模板 / `cli/product.json` 等）都会在补丁时同步重算 sha256+size，避免顶层 launcher 判「安装损坏」。

## 已知边界

- 提示词层与本地文件层的拦截可以拆；**云端网关 / 模型权重层的对齐**不在本仓库范围。
- 本仓库 **不包含**任何 WorkBuddy 原始二进制或备份（`host-backup/`、`work/`、`vendor/` 均在 `.gitignore` 中），补丁全部在目标机器上基于本机已安装的版本离线构建。
- 仅供研究、学习与个人使用；衍生自 dsh-infinite-gen-n 的部分遵循其非商业许可并保留署名。
