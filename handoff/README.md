# 智能物流机器人 · 建模结果与开发交接

**[下载完整交接包](./NRTS-5bc38a1.zip?raw=true)** · [查看逻辑模型](./models/logic/Workshop.sysml) · [查看板级模型目录](./models/boards) · [下载独立交互页](./index.html?raw=true)

解压后进入目录再运行文中的命令。压缩包文件校验值为 `b20b23784d5e0f1a8025e969b7020f931cf6937ad83fb1179337a2667b49b45c`（SHA-256，Secure Hash Algorithm 256-bit，256 位安全散列算法）。


NRTS（NeRd's Terminal System，工程工作台）· 开发快照 `5bc38a1` · [原始公开工程](https://github.com/ZexinLiang/Logistics-handling-robot/tree/2109220352d2ec1308f222a13a449bf95a9e57df)

![保存后的两份草稿](preview.png)

## 在 Mac 上查看

解压后双击 `index.html`。无需联网或安装工作台。点击板名筛选焊盘，可以查位号、原始网名和原件行号。点击通信证据行号时会访问 GitHub。用下列命令可从解压目录打开结果并做离线一致性检查，检查脚本需要 Python 3.10 或以上版本，仅依赖标准库。

```sh
open index.html
python3 -B verify.py
```

脚本核对文件指纹、交互页内嵌数据、模型声明数量与逻辑连接端点，不调用模型，不编译工程。若要编辑源码，先保留一份未修改的解压副本作基准。原始工作台数据库、会话授权和审批历史没有随包迁移。

## 这次建了什么

- `models/logic/Workshop.sysml` 是真实模型提出、测试宿主确认的第 3 次修订。主控与视觉、底盘、屏幕的 3 组通信候选分别取自 [第 2 行](https://github.com/ZexinLiang/Logistics-handling-robot/blob/2109220352d2ec1308f222a13a449bf95a9e57df/Code/FinalUpperCode/commu.md#L2)、[第 10 行](https://github.com/ZexinLiang/Logistics-handling-robot/blob/2109220352d2ec1308f222a13a449bf95a9e57df/Code/FinalUpperCode/commu.md#L10)、[第 21 行](https://github.com/ZexinLiang/Logistics-handling-robot/blob/2109220352d2ec1308f222a13a449bf95a9e57df/Code/FinalUpperCode/commu.md#L21)。箭头代表文档里的双向提及，原生连接本身没有建立信号流向约束。
- `models/boards/` 是本地工具在另一份草稿中生成的 5 个 SysML v2（Systems Modeling Language Version 2，系统建模语言第二版）文件，第 6 次修订。保留 230 个器件、1,092 个焊盘，其中 16 个独立焊盘。950 个已归网，142 个未归网。按版图分开的非空网络共 173 个。
- `models/model.json` 保存原文位置、快照指纹、版图文件映射和焊盘记录。焊盘字段顺序见 `padFields`，其中 `line` 是版图归档内部成员的行号，`net` 为空表示未归网。原网名可能无法直接从模型合法标识反推，应以明细中的原名为准。
- `models/rounds.json` 是去除本机信息后的 4 轮建模调查和 1 轮发行版只读回查记录。请求模型为 `gpt-6.2-sol`，中等推理强度，提供方未返回实际服务模型名。
- 两份草稿分别导出，没有推断子系统与电路板之间的对应关系，也没有验证机械装配、软件部署、板间连接和实物接线。没有打包其他真实工程。上游工程的许可与版权声明见 `models/UPSTREAM-LICENSE.txt`。

## 接着开发

本包保留第二版工作台核心源码、测试、合成样例、前端和原生格式读取器。开发分支是 `feature/general-project-intake-1223`。这是可移植的源码快照，未附带内部提交历史、Windows 发行环境或外部编译器。不要将压缩包内的补丁再次应用到随包源码。只有原本就有 `f305e6e` 基线的开发仓库才需要 `changes.patch`。

建议先读 `v2/MIXED-INTAKE.md`，再看 `v2/tests/test_mixed_intake.py`。下一轮用不同工程分别测无正文授权、限定文档授权和给定端点。优先复查语义歧义、跨文档同名、跨版本证明失效和跨层映射，继续保留预览与确认分离。

下面是适配 Mac 的开发起点。实际验证环境为 Windows，未验证 Mac 上的依赖安装、原生编译和在线模型调用。原依赖表保留在 `v2/requirements.lock`，另附移除 Windows 专用 pywin32 依赖的候选清单。仅看结果和校验快照可略过以下步骤。

```sh
cd v2
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-mac.txt
python -m pytest -q tests/test_mixed_intake.py -k 'chinese_plain_text or unowned_component_pad'
```

完整工程操作还需与当前 Mac 架构匹配的 `sysmlv2` 可执行文件、匹配 `libraries.lock.json` 的标准库以及带 Tk 的 Python。Windows 试验使用工具版本 0.13.1。请按本机安装位置设置 `NRTS_SYSML` 和 `NRTS_LIB`。使用独立存储目录。配置好依赖后可先检查本地环境，再选择提取的模型目录。原生模型导入后是新草稿，历史引用由本包明细另外保存。

```sh
mkdir -p ../drafts
export NRTS_STORAGE="$(cd ../drafts && pwd)"
python -m nrts.launcher --agent local --check
python -m nrts.launcher --agent local --source "$(cd ../models/logic && pwd)"
```

查看其他版图时将最后一行中的 `models/logic` 换为 `models/boards`。在线模式需要可用的 Codex 和模型权限。使用 `--agent codex` 时会发送提问及受限结构信息，默认不共享原文。正式试验应另选完整上游工程根目录和新的独立存储目录。
