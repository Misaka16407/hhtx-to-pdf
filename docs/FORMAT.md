# hhtx 文件格式说明（逆向整理）

> 基于鸿合白板 8.3.3（`version_app="8.3.3.20221216"`）导出的 43 个 `.hhtx` 文件分析整理。
> 仅在纯手写板书样本上验证，部分字段含义为推断，欢迎补充 PR。

## 1. 容器结构

`.hhtx` 是标准 zip 包（可直接用 7-Zip 打开），样本中的条目：

```
main.xml
slides/<slide_id>.xml
```

`slide_id` 为毫秒级时间戳字符串，与 `main.xml` 中的顺序一致。

## 2. main.xml

```xml
<?xml version='1.0' encoding='UTF-8'?>
<main width="1920" height="1080" date_modified="" id="1767332419168"
      version_app="8.3.3.20221216" date="2026-01-02 14:20:21"
      author="" version="8.3.3" title="" height="1080">
  <slides>
    <file href="slides/1767332419169.xml"/>
    <file href="slides/1767333171078.xml"/>
  </slides>
</main>
```

| 字段 | 说明 |
| --- | --- |
| `width` / `height` | 逻辑画布尺寸，样本均为 1920×1080 |
| `title` / `author` | 文档标题与作者（可能为空） |
| `version` / `version_app` | 白板软件版本 |
| `slides/file@href` | 页面文件路径，按出现顺序渲染 |

## 3. slide 文件

```xml
<slide id="1767334678038">
  <background>
    <color value="#0f261e"/>
    <picture document=""/>
  </background>
  <items>
    <stroke ...>...</stroke>
    <discipline ...>...</discipline>
    <group ...>...</group>
  </items>
  <effect time="..." direction="..." type="..."/>
</slide>
```

- `background/color@value`：背景色，`#rrggbb` 或 `#aarrggbb`，样本中有深绿板 `#0f261e` 与白板 `#ffffff`
- `background/picture@document`：背景图片引用，样本中均为空
- `items`：按顺序叠加的绘制对象
- `effect`：页面切换动画，与内容还原无关

公共属性（`stroke` / `discipline` / `group`）：

| 属性 | 样本取值 | 说明 |
| --- | --- | --- |
| `visible` | `1` / `0` | 是否可见，`0` 应跳过 |
| `locked` | `0` | 锁定状态 |
| `coverlayer` / `CoverLayerType` | `false` / `-1` | 封面层相关标记 |
| `horizonflip` / `verticalflip` | `0` | 水平 / 垂直翻转，样本未使用 |
| `uclone` | `0` | 未知 |

## 4. stroke（手写笔迹）

```xml
<stroke width="5" id="1767334733914" color="#ffffffff" type="Brush" visible="1" ...>
  <transform><rotate angle="0"/></transform>
  <data>
    <vertex points="696.5,406,-3.5,2.5,-2.5,1.75,..."/>
    <path_width points="1,1,1,1,...,0.5"/>
    <rect points="677.99,405.99,717.51,432.01"/>
  </data>
  <properties/>
</stroke>
```

### 4.1 坐标编码（关键）

`vertex@points` 为逗号分隔的数字序列：

```
x0, y0, dx1, dy1, dx2, dy2, ...
```

- 前两个数是**绝对坐标**（逻辑画布坐标系，单位与 1920×1080 对应）
- 之后每两个数是相对于**上一个点**的**增量**
- 解码示例：

```python
a = [float(t) for t in points.split(",")]
xs, ys = [a[0]], [a[1]]
i = 2
while i + 1 < len(a):
    xs.append(xs[-1] + a[i])
    ys.append(ys[-1] + a[i + 1])
    i += 2
```

解码结果与 `rect@points`（该笔画的包围盒 `minx,miny,maxx,maxy`）逐一吻合，可作为解码正确性的校验。

> 注意：坐标可以超出 1920×1080。白板是无限画布，用户可能在可视区域外书写。

### 4.2 线宽

- `stroke@width`：基准线宽（样本取值 3 ~ 30）
- `path_width@points`：逐点线宽系数（0.5 ~ 1），与顶点一一对应；个别文件长度不一致，需要重采样
- 实际线宽 ≈ `width × path_width[i]`
- 笔画末端通常出现从 1 衰减到 0.5 的系数序列，即起收笔效果

### 4.3 颜色

`stroke@color` 为 `#aarrggbb`：

| 样本值 | 颜色 |
| --- | --- |
| `#ffffffff` | 白色笔 |
| `#fffcf600` | 黄色（高亮 / 标注） |
| `#fffe1d11` | 红色 |
| `#ff179dfe` | 蓝色 |
| `#ff19df0e` | 绿色 |
| `#ff000000` | 黑色 |

## 5. discipline（几何图形）

```xml
<discipline type="Math:2dcircle" id="..." visible="1" ...>
  <properties>
    <property name="Color" value="255,255,255,255"/>
    <property name="ArtObj_Width" value="5"/>
    <property name="Be filled" value="1"/>
    <property name="Fill color" value="0,255,255,255"/>
  </properties>
  <transform><rotate angle="0"/></transform>
  <data><rect points="395.592,383.998,900.412,888.818" controlpoints="..."/></data>
</discipline>
```

样本中出现的类型：

| `type` | 数据含义 | 说明 |
| --- | --- | --- |
| `Math:2dcircle` | `rect` 为外接矩形 | `Be filled` + `Fill color` 控制填充 |
| `Math:2dsegment` | `rect` 为两端点 `x0,y0,x1,y1` | `ArtObj_ArrowType` 箭头类型（样本均为 0） |
| `Math:2dnewarc` | `rect` 为外接矩形，`StartAngle` / `SweepAngle` 为起止角（度） | 轨迹为椭圆弧 |
| `Math:2dangle` | `rect.points` 前两点为顶点，`controlpoints` 为两条射线方向 | 角度标记，含义为推断 |

颜色格式为 `a,r,g,b`（四个 0~255 整数）。

## 6. group

```xml
<group type="group" id="..." visible="1" ...>
  <transform><rotate angle="0"/></transform>
  <element/>
  <data>
    <rect points="..."/>
    <stroke ...>...</stroke>
    ...
  </data>
</group>
```

- `data` 内可直接嵌套 `stroke` / `discipline`，渲染时按顺序展开即可
- `element` 在样本中为空

## 7. 渲染建议

1. 以 `main.xml` 的 `width`/`height` 作为基准画布
2. 每页先铺背景色，再按 `items` 顺序绘制对象
3. 将每个笔画视为可变宽度折线：计算各点法线方向，向两侧偏移半线宽，闭合成多边形填充；端点补圆头
4. 页面区域可按内容包围盒自适应扩展（保持 16:9），避免无限画布上的内容被裁切
5. 半透明颜色可先与背景色混合再绘制，效果与官方导出一致

## 8. 未覆盖 / 未知

- 插入的图片、文本、公式、表格等对象的 XML 结构（样本中不存在）
- `effect` 动画回放（本项目只输出最终状态）
- `horizonflip` / `verticalflip` / `rotate` 非零时的变换语义
- `coverlayer` 封面层的显示逻辑（答题遮挡等）
- 更高版本白板软件是否有格式变化
