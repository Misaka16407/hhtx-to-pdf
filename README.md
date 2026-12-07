# hhtx-to-pdf

把鸿合白板（HiteVision）的 `.hhtx` 板书文件转换成矢量 PDF 的命令行小工具。

不需要安装鸿合白板软件，直接读取文件内部的 XML 数据重绘笔迹，输出可任意缩放的矢量 PDF。

## 功能特性

- **纯手写板书的忠实还原**：保留背景色（深色板 / 白板）、笔迹颜色、压感触控的粗细变化
- **矢量输出**：PDF 内为矢量路径，放大不模糊，文件体积小
- **批量转换**：支持单个文件、整个文件夹批量处理
- **Windows 拖拽转换**：把 `.hhtx` 文件或文件夹直接拖到 `hhtx2pdf.bat` 上即可
- **自适应画布**：鸿合白板是无限画布，笔迹可能超出 1920×1080 可视区域，工具会自动扩展页面，不裁切内容
- **不覆盖原文件**：目标位置已有同名 PDF（例如官方导出的参考文件）时，自动改名为 `xxx_hhtx.pdf`

## ⚠️ 验证范围声明

**本项目仅在「纯手写板书」类型的 `.hhtx` 文件上验证通过。**

- 验证样本：43 个 `.hhtx` 文件、共 159 页，内容均为手写笔迹（`stroke`）以及少量内置几何图形（圆、线段、圆弧、角标记）
- 验证方式：全部样本可正常转换；并与鸿合白板官方导出的 PDF 抽样逐页比对（如 `0102`、`速度选择器` 等），笔迹位置、颜色、粗细一致
- **未验证**：文件中插入的图片 / 照片、文本框、公式编辑器对象、表格、动画与切换效果、封面层、锁定层等复杂元素。这些元素会被跳过：不会导致报错，但转换结果中会缺失
- 如果你的文件包含上述内容，转换结果可能不完整，建议先用官方软件导出 PDF 进行比对

已知限制详见下文。

## 安装

要求 Python 3.8 及以上。

```bash
pip install -r requirements.txt
```

或手动安装依赖：

```bash
pip install pymupdf
```

## 使用

### 命令行

```bash
# 转换单个文件（PDF 输出到同目录）
python hhtx2pdf.py 板书.hhtx

# 转换整个文件夹
python hhtx2pdf.py D:\某目录

# 指定输出目录，并允许覆盖同名 PDF
python hhtx2pdf.py D:\某目录 -o D:\输出目录 --force
```

### Windows 拖拽

把 `.hhtx` 文件或包含 `.hhtx` 的文件夹直接拖到 `hhtx2pdf.bat` 上，松手即可转换。

### 参数说明

| 参数 | 说明 |
| --- | --- |
| `paths` | 一个或多个 `.hhtx` 文件 / 文件夹路径 |
| `-o, --out-dir` | 输出目录，默认与源文件同目录 |
| `-f, --force` | 覆盖同名已存在的 PDF |

### 输出策略

1. 默认输出到源文件所在目录，文件名为 `<原名>.pdf`
2. 若同名 PDF 已存在，则自动输出为 `<原名>_hhtx.pdf`，避免覆盖鸿合官方导出的参考文件
3. 使用 `--force` 时直接覆盖

## 工作原理

`.hhtx` 本质上是一个 zip 压缩包：

```
main.xml            # 画布尺寸、页面顺序
slides/*.xml        # 每一页的板书内容
```

每页板书由一个个笔画（`stroke`）组成，坐标采用「首点绝对坐标 + 后续累积增量」的紧凑编码，并附带逐点压感线宽系数。工具按绘制顺序把这些数据重绘为带圆头的可变宽度多边形，再写入 PDF。

完整的格式分析与字段说明见 [docs/FORMAT.md](docs/FORMAT.md)。

## 已知限制

- 只渲染 `stroke`（手写笔迹）与 `discipline` 中的 4 类 2D 图形：`Math:2dcircle`、`Math:2dsegment`、`Math:2dnewarc`、`Math:2dangle`
- 不支持插入的图片、文本、公式、表格、动画、封面层等元素（见上方验证范围声明）
- 动画与切换效果不还原，只输出每页的最终状态
- 样本中所有元素的旋转角度均为 0、未使用水平 / 垂直翻转，因此这两项未做支持
- 页面尺寸按内容自适应（保持 16:9），不保证固定 A4 / 16:9 打印尺寸；超宽画布会等比缩小以适应页面宽度上限
- 仅提供命令行与批处理入口，无图形界面

## 免责声明

- 本项目为非官方工具，与鸿合科技无关，仅用于文件格式互操作与个人备份
- 请遵守所在地区的法律法规与软件许可协议，不要将本工具用于绕过版权保护
- 转换前请备份原始 `.hhtx` 文件

## License

[GPL-3.0](LICENSE)

---

## English

`hhtx-to-pdf` converts HiteVision interactive whiteboard `.hhtx` files into vector PDFs without the official software.

It has **only been verified on handwriting-only boards** (pen strokes plus a few built-in 2D shapes). Files containing inserted images, text boxes, formulas, animations or cover layers are not supported and those objects will be skipped.

```bash
pip install -r requirements.txt
python hhtx2pdf.py your_board.hhtx
```

The `.hhtx` file is a zip archive containing `main.xml` and `slides/*.xml`; see [docs/FORMAT.md](docs/FORMAT.md) for the reverse-engineered format.
