# 构建和复核

## 代码入口

| 目录 | 职责 |
| --- | --- |
| [v2/nrts/engineering](v2/nrts/engineering/) | 主程序、工程版本、权限、约束、拓扑、助手和本机共享仓库 |
| [v2/nrts/engineering/web](v2/nrts/engineering/web/) | 图形工作台与 OpenSysML 面板宿主。源码直接由本机服务加载 |
| [v2/nrts](v2/nrts/) | 主程序依赖的模型校验、查询与复算内核 |
| [examples](examples/README.md) | 七个公开工程、内容清单和演练步骤 |
| [lab/src](lab/src/) · [extensions](extensions/README.md) | 独立电路模块、规则面板和适配代码。配套硬件资料按需在本机配置 |
| [tools](tools/) · [tests](tests/) | 依赖恢复、桌面验收和回归用例 |

### 源码与拓扑工作台

编辑区使用 [Monaco Editor](https://github.com/microsoft/monaco-editor) 0.55.1，分栏使用同一版本的 SplitView 和 Sash。离线文件与[许可说明](v2/nrts/engineering/web/monaco/NOTICES.txt)已随源码提交。运行工作台无需 Node.js 或外部 CDN。更新前端依赖时，维护者在 [tools/editor-deps](tools/editor-deps/) 中运行 `npm ci` 和 `npm run build`。要重建 SysML 和 KerML 关键字表，使用 `python language.py <解压后包含 package.json 的 OpenSysML 0.14.1 扩展目录>`。

[editor.py](v2/nrts/engineering/editor.py) 为每个登录会话、标签、工程版本和文件隔离本机 OpenSysML 语言服务，限量保留空闲实例。编辑请求只能同步草稿和执行列出的语言查询。图面复用现有 OpenSysML 面板，保存仍走原有的变更预览、确认和版本校验。右栏复用工程助手请求与授权。浏览器回归覆盖默认分栏和拖动，后端验证见 [test_editor.py](tests/test_editor.py)，布局规则见 [test_editor.mjs](tests/test_editor.mjs)。

### 原理图、PCB 布局与板图追线

拥有工程和电子设计资料读取权限的用户，在「视图」中可按当前版本的文件分别打开「原理图」与「PCB 布局」，也可按 Ctrl / ⌘ + K 搜索「AI EDA」。两个入口分别需要 `Circuit.sysml` 配合 `Schematic.svg` 或 `Board.svg`。每次只载入当前图纸并检查文件摘要。当前版本内切换标签会分别记住选择、缩放、平移、搜索和助手输入草稿。同名位号和网络不会触发跨图定位。状态机继续使用独立视图。

[图纸工作区](v2/nrts/engineering/web/eda-drawing.js)采用嘉立创 EDA 专业版的[基本操作](https://prodocs.lceda.cn/cn/private/designer/basic-operations.html)与[图页导航](https://prodocs.lceda.cn/cn/schematic/side-panel-left-page/)习惯。左侧工程树双击打开，顶部标签单击切换。左侧[元件列表](https://prodocs.lceda.cn/cn/pcb/side-panel-left-component/)单击选中，双击放大定位。[网络列表](https://prodocs.lceda.cn/cn/pcb/side-panel-left-net/)单击居中，双击放大。滚轮围绕指针缩放，右键拖动平移。右键点击对象打开菜单，K 适应全部。PCB 中选焊盘后按 H 高亮所在网络，Shift + H 清除。原理图选引脚后按 Shift + H 高亮，Esc 取消。列表选中是临时的，菜单与快捷键的[持续高亮](https://prodocs.lceda.cn/cn/schematic/view-highlight-net/)允许在同一张图上继续查看其他对象。按引脚名或焊盘编号搜索可直接显示命中行。

[对象索引](v2/nrts/engineering/web/eda-artwork.js)只使用存档 SVG 中带 `data-ref`、`data-pin`、`data-net` 的几何分组。底图经图像元素显示，可点击区域仅复用数值几何。无标记时仍可查阅原图，标题和相似名称不构成对象绑定依据。右侧的[属性](v2/nrts/engineering/web/eda-inspector.js)和工程助手共享一个可调宽面板。助手可引用当前文档和所选对象名称，发问须逐轮授权。

原理图中元件本体和 `Circuit.sysml` 所属对象均唯一时可查看模型属性。编辑沿用现有权限、独立方案、预演和保存确认。带 `data-ref` 和完整 `data-parameter` 键的数值文本可按已保存模型更新显示，原件标注留在属性栏。未绑定的标注仍按存档显示。模型编辑不会重新布线，也不会重写存档图片。原生图上只有文本标称值时，按原件只读展示。底部的未提交计数可定位到其他改过的元件。属性栏一次只预演当前元件，其他草稿在同一方案保存后按原参数、底值和权限重新核对。草稿保存在浏览器内存中。

有配对板图时，可在「视图 → 板图追线」核对 D00 归网。[换脚对照](v2/nrts/engineering/web/eda-canvas.js)的信号配色和前后对照借鉴 [KiCad Pilot 的 ui.html](https://github.com/Ssbullock/kicad-pilot/blob/main/ui.html)，保留 [MIT 许可](v2/nrts/engineering/web/KiCad-Pilot.LICENSE.txt)。

右栏中的工具回执按当前工程、方案、版本、文件、版图、网络和焊盘记录定位。助手文本无法创建操作。互换的两个端点按组决定，独立参数可逐项保留。只有保留项进入原有预演流程，保存须再确认。换脚会更新方案里的配对归网与模型，铜线、电气性能和存档配图需要另行核对。可单独运行 `node --test tests/test_eda.mjs` 检查[审查逻辑](tests/test_eda.mjs)。

### 运行文件

[restore.py](tools/restore.py) 按 [下载清单](tools/runtime.lock.json) 恢复 Windows 运行环境。156 个按内容去重的上游文件生成 281 份目标文件，连同仓库中的 18 份配置、许可和本机适配组件，逐项核对 [299 项摘要](runtime/checksums.json)。已通过校验的文件不会重复下载。软件包安装失败时先核对网络、代理及剩余空间，检查下载地址和文件摘要，保持校验开启。

- [OpenSysML 0.14.1](https://github.com/Open-MBEE/OpenSysML/releases/tag/v0.14.1) 提供模型工具、语言服务和视图资源。视图来源和改动范围见 [面板说明](runtime/licenses/NRTS-OpenSysML-Panel.txt)。
- [sysml-toolkit 0.13.1](https://github.com/Open-MBEE/sysml-toolkit/releases/tag/v0.13.1) 用于独立复核。[标准库](https://github.com/Systems-Modeling/SysML-v2-Pilot-Implementation/releases/tag/2025-12) 按 [十个标准包的摘要](runtime/licenses/libraries.lock.json) 固定输入。
- 共享服务采用 [Flexo 模型服务 0.3.0](https://github.com/Open-MBEE/flexo-mms-layer1-service)、[Flexo 系统模型接口 0.2.0](https://github.com/Open-MBEE/flexo-mms-sysmlv2) 和 Apache Jena Fuseki 4.6.1。保留了两个已构建的服务包、[兼容性补丁](runtime/licenses/NRTS-Flexo-0.3.0.patch)、[变更说明](runtime/licenses/NRTS-Flexo-NOTICE.txt) 与 [第三方许可材料](runtime/licenses/)。其余共享服务依赖从 Maven Central 按清单恢复。

### 复用缓存

首次联网安装后，`.cache/assets` 可在本机其他检出副本复用。已有符合 [requirements.txt](requirements.txt) 的专用虚拟环境时，可在工程目录使用以下命令离线恢复建模组件。Python 依赖需要预先安装。`setup.cmd` 会另行调用 Python 包安装器。

```powershell
.\.venv\Scripts\python.exe -I -B -X utf8 .\tools\restore.py --offline --cache .\.cache\assets
.\.venv\Scripts\python.exe -I -B -X utf8 .\tools\restore.py --check
.\start.cmd --check
```

缓存目录可包含按摘要命名的文件或原始发行文件名。离线模式遇到缺失或变更的文件会停止并指出对应项目。

## 验收

以下测试均应在本机可写目录中运行。不要将账号、工作库、访问令牌、真实工程或测试输出提交到源码库。

```powershell
.\recheck.cmd
```

- `recheck.cmd` 使用公开示例测试模型、版本、权限和工具。涉及本机私有资料的测试会显示跳过原因。
- 增加真实共享仓库的回环验收时，先在当前 PowerShell 窗口设置 `$env:NRTS_CHECK_NATIVE_LIVE = '1'`，再运行 `.\recheck.cmd`。该用例会启动独立 Java 服务并核对分支及内容回读。
- [公开副本测试](tests/test_public_checkout.py) 专门核对样本内容、来源覆盖、原件变化时的阻断、读取器权限边界、阀门导入和供电预算调整。

### 无头浏览器验收

安装 Microsoft Edge，使用已配置的专用虚拟环境。下面的图形测试依次创建七个工程，检查供电超限与修订、两组状态机、助手离线取证、拓扑、登记表复算和 Apollo 11。脚本新建临时库及随机测试口令，完成后关闭自己的工作台。不会调用在线模型。

```powershell
.\.venv\Scripts\python.exe -I -m pip install playwright==1.66.0
.\.venv\Scripts\python.exe -I -B -X utf8 .\tools\browser_smoke.py
```

浏览器测试也可在另一个安装了 Playwright 的环境中运行。用 `--python` 指定已安装工作台依赖的解释器。共享仓库回环测试与浏览器测试分别运行。

## 账号和助手

本机账号角色包括管理员、工程师、审查员和读者。授权范围按工程和区段检查。编辑权、导出权和审批权分别控制。合稿作者及提交人不能自行批准。

[身份适配器](v2/nrts/engineering/access_oidc.py) 支持 OIDC（OpenID Connect，开放身份连接协议）访问令牌验证。`--oidc-config` 从本机文件读取可信公钥、签发方、受众、客户端、专用范围和账号绑定。只映射到已有的非管理员账号。此入口不提供组织网页登录跳转。配置保存在仓库外。

[工程助手](v2/nrts/engineering/agent/) 通过受限 MCP（Model Context Protocol，模型上下文协议）工具访问当前账号可读的工程。可先选“查看助手能取到的依据”，核对对象、版本和原始行。在线模型由用户另行配置和逐轮授权。拒绝访问、模型身份不符、缺少复验或无法确认回执时，应查看工作台显示的实际状态。发布仓库不提供任何个人登录信息或模型服务凭据。


### 人机交互与离线图形库

主工作台继续由 [main.js](v2/nrts/engineering/web/main.js) 注册入口。[workbench.js](v2/nrts/engineering/web/workbench.js) 处理跨页选择、返回和本次会话的临时状态。[relation-index.js](v2/nrts/engineering/web/relation-index.js) 只读取当前版本的对象、连接端点路径、声明引用和工程判据。切换版本会丢弃待改端口和返回路径。模型动作只使用显式的先后关系，工程判据与模型需求分栏显示。

[OpenSysML](https://github.com/Open-MBEE/OpenSysML/releases/tag/v0.14.1) 的图形面板仍经原宿主加载。图元为空时，从对象详情发起的定位会留在当前视图。改接只支持唯一、单行、具名、两端路径与模型索引完全一致的连接，通过已有原文预览接口提交候选。使用原有文件摘要、分支头、权限检查和保存确认。登记表或已配对板级模型继续走各自入口。

[diagram-vendor.js](v2/nrts/engineering/web/diagram-vendor.js) 在本机运行 [d3-hierarchy 3.1.2](https://github.com/d3/d3-hierarchy/tree/v3.1.2)、[d3-shape 3.2.0](https://github.com/d3/d3-shape/tree/v3.2.0) 和 [d3-path 3.1.1](https://github.com/d3/d3-path/tree/v3.1.1)。保留各自的 ISC 许可及原始发行代码。D3 提供树布局、连接曲线和阶梯轨迹。界面无需 CDN 或 Node 环境。

[workspace.js](v2/nrts/engineering/web/workspace.js) 按工程内容和权限组织资源、菜单与搜索。[interconnect.js](v2/nrts/engineering/web/interconnect.js) 提供二维部件互连图。无法确保图元身份、端点与拓扑布局时保留原工具的视图。[inline-check.js](v2/nrts/engineering/web/inline-check.js) 把参数和当前版本的检查放在图旁。选择候选后先由服务端复算，确认保存才产生新修订。主线只读，首次预览会按界面提示创建独立方案，取消预览会保留该方案。

[design-chain.js](v2/nrts/engineering/web/design-chain.js) 通过原有模型原文接口预演需求、动作、条件与分配。直接分配记录缺失和判据不通过分别提示。[diagnosis.js](v2/nrts/engineering/web/diagnosis.js) 支持联动核对多个参数。暂存值仅在当前版本的客户端内存中有效。状态对照比较同一状态机的迁移次序，不能说明物理时间或采样信号。

板级 `traces[].terminals` 与导入检查 `ruleDraft` 均为可选响应字段。旧服务未返回这些字段时，界面保留原始端点文本，并允许手工设置数值判据。导入工程包时重新校验判据的引用和格式，候选默认未选中，导出包的检查结论和审批不会作为新工程的结论。测试见 [板级适配](tests/test_board_adapter.py) 与 [导入检查](tests/test_import_rule_drafts.py)。

前端逻辑测试可在 engineering 目录运行 `node --test tests/test_interaction.mjs tests/test_workbench.mjs tests/test_editor.mjs tests/test_eda.mjs`。本次用于验证的版本为 Node.js 24。仅在更新已打包的库时，按以下步骤从锁定的发行包重新生成。运行前保留当前版本以便比较。

```sh
npm ci --prefix tools/diagram-deps --ignore-scripts --no-audit --no-fund
node tools/diagram-vendor.cjs
git diff -- v2/nrts/engineering/web/diagram-vendor.js
```
