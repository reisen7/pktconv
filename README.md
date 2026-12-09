# pktconv — Cisco Packet Tracer 版本转换器

[English README](README_EN.md)

把 **PT 7.x / 8.x / 9.x** 保存的 `.pkt` / `.pka` 文件转换为 **Packet Tracer 6.2** 能正常打开的文件。

纯 Python、零依赖、单文件秒级转换；转换规则全部来自对 PT 6.2 二进制加载器的**控制变量实测**（见 [docs/CONVERSION_RULES.md](docs/CONVERSION_RULES.md)），不是猜测。

![实测打开证据](docs/proof_opened.png)

## 为什么需要它

PT 高版本保存的文件在低版本里直接打不开，弹 "is not compatible with this version of Packet Tracer"。原因是低版本加载器会**拒绝**高版本文件里的新结构（不是忽略，是拒绝整个文件）：

| 高版本文件里的东西 | PT 6.2 的行为 |
|---|---|
| 连线里的 `<FUNCTIONAL>` 字段 | 整个文件拒载 |
| `save-ref-id:NNN` 设备引用格式 | 整个文件拒载 |
| IoT 设备型号（如 Power Distribution Device） | 整个文件拒载 |
| 串口线 `DCEDEV` 未转换 | 整个文件拒载 |
| Hub 端口名 `FastEthernetN`（6.2 要求 `Port N`） | 整个文件拒载 |
| PC 的 RS-232 console 线 | 6.2 的 PC **物理上没有这个端口** |

pktconv 自动处理以上全部问题，其余内容**原样保留**（设备配置、IP、VLAN、位置坐标、注释、物理工作区等）。

## 安装与使用

Python 3.8+，零第三方依赖：

```bash
git clone https://github.com/reisen7/pktconv.git
cd pktconv
pip install .          # 或者免安装：export PYTHONPATH=src（Windows: set PYTHONPATH=src 的绝对路径）
```

```bash
pktconv convert input.pkt                 # 输出 input_pt62.pkt
pktconv convert input.pkt -o out.pkt      # 指定输出
pktconv convert ./家庭作业文件夹/ --output-dir ./转换结果/   # 批量目录
pktconv info input.pkt                    # 只体检不转换：版本/设备数/不兼容项
```

输出示例：

```
test.pkt -> test_pt62.pkt
version: 8.0.0.0212 -> 6.2.0.0052
devices kept: 37, links kept: 28
hub port names rewritten: 3
dropped (4):
  - device 'Power Distribution Device1': model does not exist in Packet Tracer 6.2 (Power Distribution Device)
  - device 'Power Distribution Device2': model does not exist in Packet Tracer 6.2 (Power Distribution Device)
  - link 'RS 232/Console': RS-232 console links impossible in 6.2 — host devices have no RS-232 port
```

辅助命令：

```bash
pktconv decompile input.pkt -o output.xml   # 拆出 XML 供研究
pktconv compile output.xml -o output.pkt    # 把 XML 重新打包
```

## 不可避免的丢失（物理限制，任何工具都救不回来）

1. **RS-232 console 线**：PT 6.2 的 PC/Laptop 没有 RS232 端口（PT 7.x 才加）。这些线会被丢弃并在报告中列出。补救：用网线 + telnet/ssh 管理设备。
2. **IoT/IoE 设备**：Power Distribution Device、MCU、传感器、智能家居设备等全系 7.x+ 设备在 6.2 里不存在，只能丢弃（报告列出）。
3. 指向被丢设备的连线随设备一起丢弃。

除此之外，**设备配置（running-config）、IP 地址、VLAN、路由、位置布局全部保留**。转换后的文件在 PT 8.x 里也能打开（新版本向后兼容），但在 6.2 里另存前请保留一份原档。

## 进阶选项

```
--drop-unknown          严格模式：连"无法证实 6.2 存在"的型号也一并丢弃
--keep-console-links    保留 console 线（实验性；6.2 里无法工作）
--target-version X      自定义写入的版本号（默认 6.2.0.0052）
```

## Python API

```python
from pktconv import convert_file, convert_bytes, convert_xml

out_path, report = convert_file("input.pkt")
print(report.render_text())

# 字节级
out_bytes, report = convert_bytes(open("input.pkt", "rb").read())

# XML 级（自己控制容器层）
from pktconv.crypto import PktPipeline
pipe = PktPipeline()
xml = pipe.decompile(open("input.pkt", "rb").read())
new_xml, report = convert_xml(xml)
open("out.pkt", "wb").write(pipe.compile(new_xml))
```

## 验证你的转换结果

如果你本机装了 PT 6.2，可以用自带的实测工具做"真机验证"（自动拉起 PT 6.2、判读窗口状态）：

```powershell
python tools/pt_open_check.py --pt-exe "C:\path\to\PacketTracer6.exe" output_pt62.pkt
```

## 项目结构

```
pktconv/
├── src/pktconv/            # 包本体
│   ├── convert.py          #   转换引擎（全部规则集中在此）
│   ├── api.py              #   文件/字节级 API
│   ├── __main__.py         #   CLI
│   └── crypto/             #   .pkt 容器加解密（vendor 自 pktforge, MIT）
├── tests/                  # pytest，无需 PT 环境即可全跑
├── tools/pt_open_check.py  # Windows 真机打开验证器
├── docs/
│   ├── FORMAT.md           #   容器格式逆向文档
│   ├── CONVERSION_RULES.md #   每条转换规则的实测证据
│   └── RESEARCH_LOG.md     #   研究过程（如何二分出这些规则）
└── examples/
```

## 原理一句话

`.pkt` 容器从 PT 5.3.3 到 9.x 用的是**同一套**加密格式（Twofish-EAX + 双层位置 XOR + Qt zlib），版本差异全部体现在内部 XML 的结构上。所以转换 = 解密容器 → 原地改写 XML 的不兼容结构 → 原样重新加密。不需要模拟旧版本行为，只要让 XML 符合 6.2 加载器的验收条件。

## 致谢与许可

MIT License。加密管线 vendor 自 [pktforge](https://github.com/)（I Nyoman Widiyasa Jayananda, MIT）；Twofish 实现来自 Bjorn Edstrom / Dr Brian Gladman。详见 [NOTICE](NOTICE)。

Cisco Packet Tracer 是 Cisco Systems 的商标。本项目与 Cisco 无任何隶属关系，仅供学习互操作用途。
