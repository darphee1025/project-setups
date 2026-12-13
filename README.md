# project-setups

数字 IC / RTL 工程起始模板，包含 `hdl/`、`doc/`、`sim/`、`model/`、`fpga/` 和 `syn/` 的组织结构，以及接口表、寄存器表和验证流程指引。

## 环境

- macOS 或 Linux，Python 3 和 Git。
- 使用 SSH 克隆时，需要先配置可访问 GitHub 的 SSH key。公开仓库也可以通过 HTTPS 克隆。
- 运行仿真时还需要按项目选择 Verilator、Cocotb、pyuvm 或其他工具；生成文档的额外依赖见 `template/doc/scripts/README.md`。

## 安装

```sh
git clone git@github.com:darphee1025/project-setups.git
cd project-setups
./install.sh
```

若无需 SSH，也可先运行 `git clone https://github.com/darphee1025/project-setups.git`，再进入目录执行 `./install.sh`。

安装脚本会将模板复制到 `~/.local/share/rtl-project-template/`，并建立 `~/.local/bin/project-setups` 软链接。如果这两个位置有任一已存在，脚本会停止，不会覆盖现有安装；先自行备份或移动旧版本，再运行安装。

如终端找不到命令，请将 `~/.local/bin` 加入 `PATH`，例如在 zsh 中：

```sh
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
```

## 创建工程

```sh
project-setups my_chip
cd my_chip
source setup.sh
make help
```

也可以指定一个**尚不存在**的目标目录：

```sh
project-setups my_chip /path/to/my_chip
```

创建脚本不会覆盖已有目录；生成的文件和目录默认权限为 `755`。当前仿真 Makefile 不支持源路径包含空格。

## 工程目录结构

[![生成工程的三栏目录树](docs/template-tree.png)](docs/template-tree.png)

点击图片查看高清原图。图中保留空目录，省略 `.gitkeep` 和缓存文件。

运行 `project-setups my_chip` 后，`template/` 的内容直接放在 `my_chip/` 下。下图展示前两级目录和根目录的三个常用文件。

```text
my_chip/
├── Makefile       # 工程命令入口
├── project.mk     # 工程名称
├── setup.sh       # 环境初始化
├── doc            # 设计文档与生成脚本
│   ├── inputs
│   ├── outputs
│   ├── reference
│   └── scripts
├── env            # 环境配置
├── filelist       # RTL 文件清单
├── fpga           # FPGA 适配
│   └── rtl
├── hdl            # 设计 RTL
│   ├── common
│   ├── cru
│   └── top
├── model          # 仿真模型
├── sim            # 验证环境
│   ├── bin
│   ├── cocotb
│   ├── formal
│   ├── pattern
│   ├── pyuvm
│   └── src
└── syn            # 综合与实现配置
    ├── config
    ├── dc
    ├── fm
    ├── tmax
    └── vivado
```

## 模板内容

- 根目录 `AGENTS.md`：项目工作原则、skill 和交付路径。
- `doc/`：输入 demo、项目资料、输出和生成脚本；具体来源与使用方式见 `doc/AGENTS.md`。
- `hdl/`：设计指引以及 `top/`、`cru/`、`common/` 目录；不包含设计顶层 RTL。
- `sim/`：Cocotb、pyuvm 和 SystemVerilog 验证示例，具体运行方法见 `sim/README.md`。
- `fpga/`、`model/`、`syn/`：按项目填充的板级适配、模型和实现目录。

新工程应自行提供项目规格、设计 RTL、模型和实现约束。默认示例指向 `hdl/top/dig_top.sv`；提供项目 RTL 并适配测试之前，仿真入口会提示缺少源文件。demo 只用于参考格式，不应把示例数据当作项目需求；部分复制的生成脚本含原项目默认值，使用前必须检查和适配。

仓库不包含仿真运行结果、竞品原始资料或第三方 IP 模型。示例表格和签核模板的实际适用范围以文件及项目授权为准。
