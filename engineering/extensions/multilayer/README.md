# 多层电路设计与复核 0.6.0

这是 NRTS（NeRd's Terminal System，工程工作台）的独立源码扩展。输入为 SysML v2（Systems Modeling Language Version 2，系统建模语言第二版）电路模型，输出为原理图、网络表、逐层板图和结构化回执。模型同时描述电路设计、层叠、器件知识和 DRC（Design Rule Check，设计规则检查）判据。

**公开版用于设计比较。** 六个算例均为合成电路，焊盘和外框采用独立定义的简化几何。预留的地平面尚未重铺。即使预检和几何复核通过，也需要另外完成原生编辑器重读、铺铜、工艺与设计审查。扩展不写工程库，不替换宿主的签收清单。

## 五分钟试跑

以下命令从仓库根目录执行。使用 Python 3.12，基础路径只需要标准库。每次运行都会要求新的输出目录，避免覆盖旧证据。先在 PowerShell 中看一份无需编译的原理图。

```powershell
$ext = "engineering/extensions/multilayer"
$out = Join-Path ([System.IO.Path]::GetTempPath()) ("nrts-multilayer-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $out | Out-Null
python -B -X utf8 "$ext/run.py" --model "$ext/examples/A02.sysml" --inspect --out "$out/sheet"
Start-Process "$out/sheet/index.html"
```

要运行布线，在已配置 g++ 编译器的终端编译 [router.cpp](router.cpp)。Windows 下使用以下命令。程序只向布线进程的标准输入传递数值。

```powershell
$env:NRTS_ROUTER = Join-Path $out "router.exe"
g++ -std=c++17 -O3 -Wall -Wextra -static "$ext/router.cpp" -o $env:NRTS_ROUTER
python -B -X utf8 "$ext/run.py" --model "$ext/examples/H12.sysml" --stack G6 --via-study --out "$out/board"
Start-Process "$out/board/index.html"
```

在图纸上用滚轮缩放、拖动平移、按位号或网络名查找。选择“定位”可放大器件或过孔。若找到了可行的单孔试改，可以在相同视野下切换基线和试改。网页完全离线，打开时保留整个输出目录即可访问关联证据。

在具有 C++17 工具链的其他系统中，可将同一布线程序编译到临时目录。以下为常规命令，本文实测环境为 Windows。

```sh
ext=engineering/extensions/multilayer
out=$(mktemp -d)
export NRTS_ROUTER="$out/router"
g++ -std=c++17 -O3 -Wall -Wextra "$ext/router.cpp" -o "$NRTS_ROUTER"
python3 -B "$ext/run.py" --model "$ext/examples/B100.sysml" --out "$out/grid"
```

## 复核与比较

单独重读修改后的电路模型和板图即可复核几何。新进程不依赖布线器，也不读取上一次的几何结论。它重新生成焊盘和器件外框，检查锁定点、层号、禁区、线宽、间距、钻孔、物理连通和总长。检查结果只覆盖输入的模型与布线数据。

```powershell
python -B -X utf8 "$ext/run.py" --model "$out/board/Circuit.sysml" --recheck "$out/board/board.json" --out "$out/recheck"
python -B -X utf8 "$ext/run.py" --model "$ext/examples/B144.sysml" --matrix S4 G6 G8 G10 G12 --out "$out/comparison"
```

若生成了 `revision/board.json`，使用同一份 `Circuit.sysml` 独立复核它。试移只改变一个过孔、缩短一条直线并在另一层接回原点。每一步都在副本上重新检查。提议的中心距取自 [ViaStudy.sysml](knowledge/ViaStudy.sysml)，仅用于本项试验。过孔间距的改善不能证明参考铜面的连续性。

| 算例 | 器件 | 已接引脚 | 网络 | 主要覆盖 |
| --- | ---: | ---: | ---: | --- |
| [A02](examples/A02.sysml) | 4 | 8 | 3 | 电阻电容低通、原理图与双层布线 |
| [B100](examples/B100.sysml) | 15 | 204 | 100 | 一百触点阵列的扇出与贯通过孔 |
| [B144](examples/B144.sysml) | 15 | 292 | 144 | 一百四十四触点阵列的布线密度 |
| [W96](examples/W96.sysml) | 14 | 196 | 96 | 交叉转接、密集通孔与换层 |
| [M16](examples/M16.sysml) | 72 | 192 | 42 | 十六路采集、四组总线与本地旁路 |
| [H12](examples/H12.sysml) | 93 | 423 | 136 | 十二路采集、两级放大、逻辑校验与阵列共同布线 |

`--matrix` 固定首轮器件布局，每个层叠只使用该布局并在模型给定的预算内重试布线。单独运行一个方案则允许重新搜索布局。两种方式的结果可能不同。搜索失败会在比较页保留原因。

| [层叠代号](knowledge/Stackup.sysml) | 铜层数 | 预留的地平面位置，从顶层算起 |
| --- | --- | --- |
| S2、S4、S6、S8、S10、S12 | 2 至 12 的偶数 | 无 |
| G4 | 4 | 第 2 层 |
| G6 | 6 | 第 2、5 层 |
| G8 | 8 | 第 2、7 层 |
| G10 | 10 | 第 2、9 层 |
| G12 | 12 | 第 2、5、8、11 层 |

## 可选的双内核电气预检

基础模式会解析模型、验证接点约束，并对求解出的几何进行检查。运行电气试验和独立内核复算需要显式加 `--preflight`。在单独进程中加载仓库的 [接收端](../../lab/src/v2/nrts/electronics/runtime.py) 和 [规则执行器](../../lab/src/v2/nrts/unified_drc/model.py)。缺少依赖或版本核对失败会终止该次检查。

| 环境变量 | 指向的本机文件或目录 |
| --- | --- |
| `NRTS_SYSML` | sysml-toolkit 0.13.1 的模型工具 |
| `NRTS_OPENSYSML` | OpenSysML 0.14.1 的接收端程序 |
| `NRTS_LIB` | 对应的标准模型库目录 |
| `NRTS_NGSPICE` | 本机配套的 ngspice 47 控制台程序，[执行器](bench.py) 核对文件摘要 |
| `NRTS_ROUTER` | 从本目录编译的布线器，亦可通过 `--router` 指定 |

两个模型内核的安装说明见 [工程管理开发文档](../../DEVELOPMENT.md)。仿真器和编辑器不随源码分发。以下两条命令分别执行正常设计和超限试验。

```powershell
python -B -X utf8 "$ext/run.py" --model "$ext/examples/H12.sysml" --preflight --via-study --out "$out/checked"
python -B -X utf8 "$ext/run.py" --model "$ext/examples/H12.sysml" --preflight --set R40=20k --out "$out/rejected"
```

第二次把反馈电阻从 30 千欧改为 20 千欧并保留目标范围。预期在布线前拦截，回执中可查看超限测量。运行 `--inspect --preflight` 只复算接点和电气目标。仿真覆盖所声明的低压试验模型，不能代替器件全工况验证与实物测试。

## 模型与工程管理接口

- [器件](knowledge/Components.sysml)、[引脚角色](knowledge/ContactRoles.sysml)、[焊盘组](knowledge/PackageGeometry.sysml) 和 [行为网络](knowledge/BehaviorNetwork.sysml) 描述器件及其简化模型。本版有 41 种器件定义和 24 组几何定义。
- [接线判据](knowledge/WiringChecks.sysml)、[物理策略](knowledge/PhysicalPolicy.sysml)、[检查计划](knowledge/ReviewPlan.sysml) 和 [放行规则](knowledge/EvidencePolicy.sysml) 规定需要观察什么、采用哪些限值。可执行模型采用受限语法。未知语句、重复接点、失配的知识版本会被拒绝。
- [执行路径](workflow.py) 重读输入并写出规范化的 `Circuit.sysml`。每次替换层叠或标称值后，再次解析并对比。使用 `--preflight` 时，两个内核首先对照端口与测量，布线后再复算几何及电气证据。
- 对接方应在独立进程中调用 [run.py](run.py)，以新目录中的 `report.json` 为准。单版使用 `nrts.multilayer.preview.v1`，对照组使用 `nrts.multilayer.comparison.v1`。用 `inputHash`、`modelHash`、`knowledgeId` 和 `placementHash` 分别核对原始输入、规范化模型、知识库和布局。普通预览的 `files` 记录各项产物的内容摘要。几何复核另记录 `boardHash`。
- `preflight=not-run` 表示未执行双内核预检。预留地层对应 `planes=pending`。本入口始终保持 `nativeChecked`、`eligible`、`writeAllowed` 和 `releaseAllowed` 为假，不可据此签收或写入原件。宿主已签收组件仍由[原入口](../README.md)独立管理。
- 正常预览、检查完成或整组通过时返回 0。输入或运行环境异常返回 2。设计被拦截或有子方案未通过时返回 3。若进程被中断、目录已存在或回执缺失，调用方必须视为未完成，不能复用旧结果。

## 回归

```powershell
python -B -X utf8 -m unittest discover -s "$ext" -v
```

未配置布线器或电气工具时，对应测试会明确跳过。覆盖范围和复现记录见 [验收说明](ACCEPTANCE.md)。将试验输出留在仓库外，避免连带发布本机模型、原生工程、仿真结果或可执行文件。
