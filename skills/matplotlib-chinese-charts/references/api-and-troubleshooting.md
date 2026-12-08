# Font Manager API 与排错速查

## 1. 两种调用方式对比

| 场景 | 推荐做法 | 原因 |
|---|---|---|
| 任意 Python / conda / venv 环境画图 | 直接导入 `scripts/chart_font_guard.py` | 零额外安装，内置 `Agg` 防堵塞、`safe_subplots`、`gc.collect()`、中文 + Emoji 回退、负号修复与主题锁字体 |
| 在 `maxunproject` 环境复用已有 `font_manager` 包 | `from font_manager import setup_matplotlib_chinese_robust` | 已安装于 `/opt/anaconda3/envs/maxunproject/.../font_manager`（`2025-08-09` 版） |

> 注意：`site-packages` 中已安装的 `font_manager`（Aug 9 版）包含 `setup_matplotlib_chinese_robust()` 与 `Agg` 强制后端，但不含源码目录 `2025-08-08` 的 `emoji_fallback` 参数；而源码目录 `GitHub上传专用文件夹/font_manager` 含 `emoji_fallback` 但未合并 `setup_matplotlib_chinese_robust`。本 skill 自带的 `scripts/chart_font_guard.py` 已将两者核心能力合二为一。

## 2. 常见卡死 / 乱码根因与修法

1. **导入顺序错误导致 GUI 卡死**
   - 错：`import matplotlib.pyplot as plt` 之后再 `matplotlib.use('Agg')`（可能触发 macOS GUI 事件循环阻塞）。
   - 对：脚本最顶部先 `import chart_font_guard` 或先 `matplotlib.use('Agg')` 再导 `pyplot`。
2. **主题 / 样式覆盖了中文字体**
   - 错：先设好中文字体，再调用 `plt.style.use('ggplot')` 或 `sns.set_theme(...)`，`rcParams['font.sans-serif']` 会被重置回英文默认字体，中文重新变方框。
   - 对：传给 `setup_chinese_charts(matplotlib_style='ggplot')` 或 `setup_chinese_charts(seaborn_theme='whitegrid')`，或在主题调用**之后**再调一次 `setup_chinese_charts()`。
3. **负号 `-` 显示为方框**
   - 必须保证 `plt.rcParams['axes.unicode_minus'] = False`（`setup_chinese_charts` 已默认锁定）。
4. **批量生成几十张图后内存暴涨或卡死**
   - 每次绘图都用 `with safe_subplots(...) as (fig, ax):`，或保存后显式 `plt.close(fig); gc.collect()`。
   - 不要连续 `plt.figure()` 不关闭。
5. **macOS 上 `PingFang SC` 找不到**
   - Matplotlib 3.10 扫描 `PingFang.ttc` 时常注册为 `PingFang HK` 而非 `PingFang SC`。实测 macOS 优先用 `Hiragino Sans GB`（冬青黑体简体）→ `STHeiti` → `Source Han Sans CN` → `Arial Unicode MS`，字形完整且无缺字警告。
6. **Emoji 在 `Agg` 后端变成方框或报警告**
   - Matplotlib 3.6+ 中，若 `font.family` 仅设为 `"sans-serif"`，只会取 `font.sans-serif` 命中的第一个字体，不会逐字符回退到后面的 Emoji 字体；必须把完整字体列表直接赋给 `plt.rcParams["font.family"]`（`chart_font_guard.py` 已自动处理）。
   - `Agg` 后端下应使用黑白矢量 Emoji 字体（如 `Noto Emoji`），传 `emoji_fallback=True, emoji_prefer_color=False`。
   - 若确实需要彩色 Emoji，需安装 `mplcairo` 并切换后端为 `module://mplcairo.backends_agg` 后再设 `emoji_prefer_color=True`。
7. **WordCloud / Pillow 中文乱码**
   - WordCloud 不读 `plt.rcParams`，必须显式传 `font_path=get_chinese_font_path()`。

## 3. 原生 `font_manager` 包常用 API（仅在已安装环境使用）

```python
# 健壮防堵塞（推荐）
from font_manager import setup_matplotlib_chinese_robust
result = setup_matplotlib_chinese_robust()
if result.success:
    print(result.font_used.name, result.font_used.quality_score)

# 验证与路径提取
from font_manager import FontManager
fm = FontManager()
res = fm.setup_matplotlib_chinese_robust()
font_path = res.font_used.path  # 可直接传给 WordCloud(font_path=font_path)
```

> 历史踩坑记录：旧文章示例里曾写过 `result.font_used.score`，实际属性名是 `result.font_used.quality_score`。
