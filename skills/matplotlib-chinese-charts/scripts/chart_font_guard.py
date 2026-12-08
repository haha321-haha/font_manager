#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Unified Matplotlib Chinese & Anti-Freeze Chart Guard.

Combines the user's `font_manager` (v1.1.0 cross-platform + emoji fallback +
WordCloud path) and `2025-08-09` `fontmanager_robust.py` (Agg non-GUI backend,
memory-safe figure cleanup, gc.collect, and caching) into a single dependency-
light module that works in any Python environment with matplotlib installed.
"""

from __future__ import annotations

import argparse
import gc
import os
import platform
import signal
import sys
import time
import warnings
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

# Force non-GUI Agg backend BEFORE importing pyplot to prevent GUI hangs.
import matplotlib

if "matplotlib.pyplot" not in sys.modules:
    matplotlib.use("Agg")

import matplotlib.font_manager as fm
import matplotlib.pyplot as plt

# Preferred Chinese font candidates per OS, ordered by glyph coverage & crispness.
PLATFORM_CHINESE_FONTS: Dict[str, List[str]] = {
    "Darwin": [
        "Hiragino Sans GB",
        "PingFang SC",
        "PingFang HK",
        "STHeiti",
        "Heiti SC",
        "Heiti TC",
        "Source Han Sans CN",
        "Source Han Sans SC",
        "Noto Sans CJK SC",
        "Arial Unicode MS",
        "Songti SC",
        "Kaiti SC",
        "STFangsong",
    ],
    "Windows": [
        "Microsoft YaHei",
        "SimHei",
        "DengXian",
        "Noto Sans CJK SC",
        "Source Han Sans SC",
        "SimSun",
        "KaiTi",
        "FangSong",
        "Arial Unicode MS",
    ],
    "Linux": [
        "Noto Sans CJK SC",
        "Source Han Sans SC",
        "Source Han Sans CN",
        "WenQuanYi Micro Hei",
        "WenQuanYi Zen Hei",
        "Droid Sans Fallback",
        "SimHei",
        "Arial Unicode MS",
    ],
}

# Common style aliases so callers can request "黑体" / "宋体" / "楷体" naturally.
FONT_STYLE_ALIASES: Dict[str, List[str]] = {
    "sans": ["Hiragino Sans GB", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", "SimHei"],
    "hei": ["Hiragino Sans GB", "STHeiti", "SimHei", "Microsoft YaHei", "WenQuanYi Micro Hei"],
    "song": ["Songti SC", "SimSong", "LiSong Pro", "SimSun", "STSong"],
    "kai": ["Kaiti SC", "KaiTi", "STKaiti"],
    "fangsong": ["STFangsong", "FangSong"],
}

EMOJI_MONO_FONTS: List[str] = ["Noto Emoji", "Segoe UI Emoji", "Symbola", "Apple Symbols"]
EMOJI_COLOR_FONTS: List[str] = ["Apple Color Emoji", "Noto Color Emoji", "Segoe UI Emoji", "Noto Emoji"]
LATIN_FALLBACKS: List[str] = ["DejaVu Sans", "Arial", "Liberation Sans", "sans-serif"]


@dataclass
class ChartFontResult:
    success: bool
    primary_font: Optional[str] = None
    font_path: Optional[str] = None
    fallback_fonts: List[str] = field(default_factory=list)
    emoji_fonts: List[str] = field(default_factory=list)
    backend: str = ""
    cached: bool = False
    setup_seconds: float = 0.0
    warnings: List[str] = field(default_factory=list)


_STATE: Dict[str, Any] = {
    "initialized": False,
    "key": None,
    "result": None,
    "font_index": None,
}


def _build_font_index(force_rescan: bool = False) -> Dict[str, str]:
    """Return {lowercase_font_name: (canonical_name, file_path)} from matplotlib."""
    if _STATE["font_index"] is not None and not force_rescan:
        return _STATE["font_index"]

    if force_rescan:
        try:
            fm._load_fontmanager(try_read_cache=False)
        except Exception:
            pass

    index: Dict[str, Tuple[str, str]] = {}
    for font in fm.fontManager.ttflist:
        key = font.name.strip().lower()
        if key and key not in index:
            index[key] = (font.name, font.fname)
    _STATE["font_index"] = index
    return index


def _resolve_candidates(candidates: Sequence[str], index: Dict[str, Tuple[str, str]]) -> List[Tuple[str, str]]:
    """Resolve ordered candidate names against installed matplotlib fonts."""
    resolved: List[Tuple[str, str]] = []
    seen = set()
    for name in candidates:
        hit = index.get(name.strip().lower())
        if hit and hit[0] not in seen:
            resolved.append(hit)
            seen.add(hit[0])
    return resolved


def setup_chinese_charts(
    preferred_font: Optional[str] = None,
    emoji_fallback: bool = False,
    emoji_prefer_color: bool = False,
    matplotlib_style: Optional[str] = None,
    seaborn_theme: Optional[str] = None,
    force_refresh: bool = False,
    quiet_warnings: bool = True,
) -> ChartFontResult:
    """
    Configure matplotlib/seaborn for Chinese (+ optional Emoji) and non-GUI Agg safety.

    Note: Apply `matplotlib_style` or `seaborn_theme` via parameters (or BEFORE
    calling this function), because theme calls overwrite `plt.rcParams['font.sans-serif']`.
    """
    t0 = time.perf_counter()

    if quiet_warnings:
        warnings.filterwarnings("ignore", category=UserWarning, module="matplotlib")

    # Ensure Agg when matplotlib hasn't drawn to a GUI window yet.
    current_backend = matplotlib.get_backend()
    if "agg" not in current_backend.lower() and "mplcairo" not in current_backend.lower():
        try:
            matplotlib.use("Agg", force=True)
            current_backend = matplotlib.get_backend()
        except Exception:
            pass

    # Apply requested styles BEFORE setting Chinese fonts so styles don't clobber fonts.
    if matplotlib_style:
        plt.style.use(matplotlib_style)
    if seaborn_theme:
        import seaborn as sns

        sns.set_theme(style=seaborn_theme)

    cache_key = (preferred_font, emoji_fallback, emoji_prefer_color, matplotlib_style, seaborn_theme)
    if _STATE["initialized"] and not force_refresh and _STATE["key"] == cache_key and not matplotlib_style and not seaborn_theme:
        cached_res: ChartFontResult = _STATE["result"]
        return ChartFontResult(
            success=cached_res.success,
            primary_font=cached_res.primary_font,
            font_path=cached_res.font_path,
            fallback_fonts=list(cached_res.fallback_fonts),
            emoji_fonts=list(cached_res.emoji_fonts),
            backend=current_backend,
            cached=True,
            setup_seconds=time.perf_counter() - t0,
            warnings=list(cached_res.warnings),
        )

    index = _build_font_index(force_rescan=force_refresh)
    os_name = platform.system()

    candidates: List[str] = []
    if preferred_font:
        alias_list = FONT_STYLE_ALIASES.get(preferred_font.strip().lower())
        if alias_list:
            candidates.extend(alias_list)
        else:
            candidates.append(preferred_font)

    candidates.extend(PLATFORM_CHINESE_FONTS.get(os_name, []))
    # Cross-platform safety tail
    for group in PLATFORM_CHINESE_FONTS.values():
        candidates.extend(group)

    matched_cn = _resolve_candidates(candidates, index)
    result_warnings: List[str] = []

    if not matched_cn:
        result_warnings.append(f"No CJK font found in matplotlib fontManager on {os_name}; falling back to defaults.")
        font_chain = list(LATIN_FALLBACKS)
        primary_name = None
        primary_path = None
        success = False
    else:
        primary_name, primary_path = matched_cn[0]
        if preferred_font and preferred_font.strip().lower() not in FONT_STYLE_ALIASES:
            if primary_name.lower() != preferred_font.strip().lower():
                result_warnings.append(f"Requested font '{preferred_font}' not found; using '{primary_name}'.")
        font_chain = [name for name, _ in matched_cn[:5]]
        success = True

    # Env overrides matching original font_manager v1.1.0 conventions
    env_emoji = os.getenv("FM_EMOJI_FALLBACK", "").strip().lower()
    if env_emoji in {"1", "true", "on", "yes"}:
        emoji_fallback = True
    elif env_emoji in {"0", "false", "off", "no"}:
        emoji_fallback = False

    env_color = os.getenv("FM_EMOJI_COLOR", "").strip().lower()
    if env_color in {"1", "true", "on", "yes"}:
        emoji_prefer_color = True
    elif env_color in {"0", "false", "off", "no"}:
        emoji_prefer_color = False

    emoji_names: List[str] = []
    if emoji_fallback:
        emoji_candidates = EMOJI_COLOR_FONTS if emoji_prefer_color else EMOJI_MONO_FONTS
        matched_emoji = _resolve_candidates(emoji_candidates, index)
        emoji_names = [name for name, _ in matched_emoji]
        if not emoji_names:
            result_warnings.append("emoji_fallback=True, but no supported emoji font was detected.")
        else:
            font_chain.extend(emoji_names)

    for fallback in LATIN_FALLBACKS:
        if fallback == "sans-serif" or fallback.lower() in index:
            if fallback not in font_chain:
                font_chain.append(fallback)

    plt.rcParams.update(
        {
            # Passing a list to font.family enables true per-glyph fallback in Matplotlib 3.6+
            # (crucial for mixing Chinese fonts with Noto Emoji / Latin fallbacks without tofu boxes).
            "font.family": font_chain,
            "font.sans-serif": font_chain,
            "axes.unicode_minus": False,
            "figure.max_open_warning": 0,
        }
    )

    res = ChartFontResult(
        success=success,
        primary_font=primary_name,
        font_path=primary_path,
        fallback_fonts=[name for name, _ in matched_cn[1:5]],
        emoji_fonts=emoji_names,
        backend=matplotlib.get_backend(),
        cached=False,
        setup_seconds=time.perf_counter() - t0,
        warnings=result_warnings,
    )
    _STATE["initialized"] = True
    _STATE["key"] = cache_key
    _STATE["result"] = res
    return res


def get_chinese_font_path(preferred_font: Optional[str] = None) -> Optional[str]:
    """Return filesystem path to the best Chinese font (useful for WordCloud/Pillow)."""
    res = setup_chinese_charts(preferred_font=preferred_font)
    return res.font_path


@contextmanager
def safe_figure(*args: Any, **kwargs: Any) -> Iterator[plt.Figure]:
    """Context manager that always closes the Figure and runs gc.collect() to prevent leaks."""
    fig: Optional[plt.Figure] = None
    try:
        fig = plt.figure(*args, **kwargs)
        yield fig
    finally:
        if fig is not None:
            plt.close(fig)
            del fig
        gc.collect()


@contextmanager
def safe_subplots(*args: Any, **kwargs: Any) -> Iterator[Tuple[plt.Figure, Any]]:
    """Context manager wrapping plt.subplots() with guaranteed figure cleanup."""
    fig: Optional[plt.Figure] = None
    try:
        fig, ax = plt.subplots(*args, **kwargs)
        yield fig, ax
    finally:
        if fig is not None:
            plt.close(fig)
            del fig
        gc.collect()


def save_figure(
    fig: plt.Figure,
    output_path: str | Path,
    dpi: int = 200,
    bbox_inches: str = "tight",
    close: bool = True,
) -> Path:
    """Save figure safely, creating parent directories and optionally closing it."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fig.savefig(path, dpi=dpi, bbox_inches=bbox_inches)
    finally:
        if close:
            plt.close(fig)
            gc.collect()
    return path


def cleanup_figures() -> None:
    """Force-close all open matplotlib figures and collect garbage."""
    plt.close("all")
    gc.collect()


@contextmanager
def render_timeout(seconds: int) -> Iterator[None]:
    """Best-effort SIGALRM timeout guard for POSIX main threads during batch rendering."""
    if not hasattr(signal, "SIGALRM") or seconds <= 0:
        yield
        return
    try:
        old_handler = signal.signal(signal.SIGALRM, _raise_timeout)
        signal.alarm(seconds)
    except ValueError:
        # Not running on main thread; skip signal alarm gracefully.
        yield
        return

    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_handler)


def _raise_timeout(signum: int, frame: Any) -> None:
    raise TimeoutError("Chart rendering timed out.")


def _run_probe() -> int:
    res = setup_chinese_charts(emoji_fallback=True, emoji_prefer_color=False)
    print(f"OS: {platform.system()} ({platform.machine()})")
    print(f"Matplotlib: {matplotlib.__version__} | Backend: {res.backend}")
    print(f"Success: {res.success} | Setup time: {res.setup_seconds:.4f}s")
    print(f"Primary Chinese font: {res.primary_font} -> {res.font_path}")
    print(f"Fallback Chinese fonts: {res.fallback_fonts}")
    print(f"Emoji fonts (mono): {res.emoji_fonts}")
    if res.warnings:
        print(f"Warnings: {res.warnings}")
    return 0 if res.success else 1


def _run_test_chart(output_path: str, batch_loops: int = 5) -> int:
    res = setup_chinese_charts(emoji_fallback=True, emoji_prefer_color=False)
    print(f"Font: {res.primary_font} | Emoji: {res.emoji_fonts} | Backend: {res.backend}")

    rss_after_warmup = None
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for i in range(batch_loops):
            with safe_subplots(1, 2, figsize=(11, 4.8), dpi=180) as (fig, (ax1, ax2)):
                months = ["1月", "2月", "3月", "4月", "5月", "6月"]
                growth = [-12.5, -3.2, 8.4, 15.0, 22.6, 31.8]
                colors = ["#E05A47" if v < 0 else "#2A9D8F" for v in growth]
                ax1.bar(months, growth, color=colors, alpha=0.9)
                ax1.axhline(0, color="#444444", linewidth=1, linestyle="--")
                ax1.set_title("月度环比变化（含负号测试）", fontsize=13, fontweight="bold")
                ax1.set_ylabel("增长率 (%)")
                ax1.set_ylim(min(growth) - 6, max(growth) + 6)
                ax1.grid(axis="y", alpha=0.25)
                for idx, val in enumerate(growth):
                    offset = 1.2 if val >= 0 else -2.8
                    ax1.text(idx, val + offset, f"{val:+.1f}%", ha="center", fontsize=9)

                x = [1, 2, 3, 4, 5, 6]
                reads = [320, 480, 410, 790, 1020, 1340]
                saves = [24, 39, 35, 88, 126, 174]
                ax2.plot(x, reads, marker="o", linewidth=2.2, label="阅读量")
                ax2.plot(x, saves, marker="s", linewidth=2.0, label="收藏量")
                ax2.set_title("中文图例与 Emoji 自检 ✅📊", fontsize=13, fontweight="bold")
                ax2.set_xlabel("发布批次")
                ax2.set_ylabel("次数")
                ax2.legend(loc="upper left")
                ax2.grid(True, alpha=0.25)
                ax2.annotate("转化拐点", xy=(4, 790), xytext=(2.4, 980),
                             arrowprops={"arrowstyle": "->", "color": "#E76F51"}, fontsize=10)

                fig.suptitle("Matplotlib 中文防乱码 & 防堵塞验证图", fontsize=15, fontweight="bold")
                fig.tight_layout()
                if i == batch_loops - 1:
                    save_figure(fig, output_path, dpi=180, close=False)
            if i == 0:
                rss_after_warmup = _get_rss_mb()

    rss_after = _get_rss_mb()
    glyph_warnings = [str(w.message) for w in caught if "glyph" in str(w.message).lower() or "missing from font" in str(w.message).lower()]
    if rss_after_warmup is not None and rss_after is not None:
        print(f"Steady-state batch delta (figs 2..{batch_loops}): {rss_after - rss_after_warmup:+.2f} MB")
    print(f"Missing-glyph warnings: {len(glyph_warnings)}")
    for msg in glyph_warnings[:5]:
        print("  warn:", msg)
    print(f"Saved test chart -> {output_path}")
    return 0 if (res.success and len(glyph_warnings) == 0) else 1


def _get_rss_mb() -> Optional[float]:
    try:
        import psutil

        return psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
    except Exception:
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Matplotlib Chinese font & anti-freeze helper")
    parser.add_argument("--probe", action="store_true", help="Inspect detected fonts and backend")
    parser.add_argument("--test-chart", metavar="PATH", help="Render a verification chart PNG")
    parser.add_argument("--loops", type=int, default=5, help="Batch loop count for memory check")
    args = parser.parse_args()

    if args.probe:
        return _run_probe()
    if args.test_chart:
        return _run_test_chart(args.test_chart, batch_loops=args.loops)
    return _run_probe()


if __name__ == "__main__":
    raise SystemExit(main())
