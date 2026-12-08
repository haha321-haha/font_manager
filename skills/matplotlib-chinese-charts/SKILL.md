---
name: matplotlib-chinese-charts
description: Guardrail and toolkit for rendering Chinese, negative signs, and Emoji cleanly in Python data visualization (matplotlib, seaborn, pandas.plot, WordCloud) without missing-glyph boxes, GUI hangs, or memory leaks. Use when generating charts in Python from CSV/Excel/analytics workflows, fixing Chinese tofu boxes (□□□) or minus-sign errors, preventing matplotlib batch rendering freezes, or configuring cross-platform Chinese fonts (macOS/Windows/Linux).
---

# Matplotlib Chinese Charts

Render Chinese data charts cleanly in Python (`matplotlib` / `seaborn` / `pandas.plot` / `WordCloud`) without tofu boxes (`□□□`), GUI deadlocks, or batch memory leaks.

## Core Rules (Always Follow)

1. **Force `Agg` before `pyplot`**: Import `scripts/chart_font_guard.py` (or call `matplotlib.use("Agg")`) at the top of any charting script so macOS/headless runs never hang on GUI event loops.
2. **Apply themes before locking fonts**: Pass `matplotlib_style` or `seaborn_theme` into `setup_chinese_charts(...)`, or re-run `setup_chinese_charts()` *after* any `plt.style.use()` / `sns.set_theme()` call, because themes reset `font.sans-serif`.
3. **Never leave figures open**: Wrap every figure in `safe_subplots(...)` / `safe_figure(...)` or call `save_figure(fig, path, close=True)` so `plt.close(fig)` and `gc.collect()` run immediately.
4. **Always fix negative signs**: Keep `axes.unicode_minus = False` enabled so negative numbers render cleanly.
5. **Visually inspect generated charts**: Open exported PNGs with the image-reading tool to verify Chinese titles, tick labels, legends, negative numbers, and non-overlapping text before delivering.

## Quick Start

Import `chart_font_guard` directly from this skill's `scripts/` directory (works in any Python environment with `matplotlib`, without requiring `font_manager` to be pip-installed):

```python
import os
import sys

# Adjust if installed into a project or another agent skills directory
sys.path.insert(0, os.path.expanduser("~/.agents/skills/matplotlib-chinese-charts/scripts"))

from chart_font_guard import setup_chinese_charts, safe_subplots, save_figure

setup_chinese_charts(
    seaborn_theme="whitegrid",   # optional; applied before locking Chinese fonts
    emoji_fallback=True,         # optional; adds Noto Emoji / Segoe UI Emoji on Agg
)

with safe_subplots(figsize=(10, 5.5), dpi=200) as (fig, ax):
    ax.plot(["1月", "2月", "3月"], [-5.2, 12.8, 24.1], marker="o")
    ax.set_title("月度数据趋势分析")
    ax.set_ylabel("环比变化 (%)")
    save_figure(fig, "output/trend.png", close=False)
```

## Common Variants

- **Specify font style or alias**:
  - `setup_chinese_charts(preferred_font="kai")` (aliases: `"sans"`, `"hei"`, `"song"`, `"kai"`, `"fangsong"`, or exact font name such as `"Hiragino Sans GB"`, `"Kaiti SC"`, `"Source Han Sans CN"`).
- **WordCloud / Pillow**:
  - Pass `font_path=get_chinese_font_path()` to `WordCloud(...)`, since WordCloud ignores `plt.rcParams`.
- **Batch rendering timeout guard** (POSIX main thread):
  - Wrap each chart step in `with render_timeout(30): ...` to prevent unexpected stalls.
- **Native `font_manager` package** (if installed via pip):
  - Can also use `from font_manager import setup_matplotlib_chinese_robust`; see [references/api-and-troubleshooting.md](references/api-and-troubleshooting.md) for API details and edge-case fixes.

## Diagnostic CLI

Run from shell to inspect system fonts or produce a self-check chart:

```bash
# Replace with your actual path
python3 ~/.agents/skills/matplotlib-chinese-charts/scripts/chart_font_guard.py --probe
python3 ~/.agents/skills/matplotlib-chinese-charts/scripts/chart_font_guard.py --test-chart /tmp/cn_chart_check.png --loops 5
```
