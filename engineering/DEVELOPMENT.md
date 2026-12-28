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

