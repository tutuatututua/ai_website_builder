from __future__ import annotations

import argparse
import csv
import html
import json
import statistics
import re
from dataclasses import dataclass
from pathlib import Path


LOG_PREFIX_RE = re.compile(
    r"^(?:docker:\s+)?\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z\s+"
)
SVG_WIDTH = 1200
SVG_HEIGHT = 980


@dataclass(frozen=True)
class LLMCallMetric:
    index: int
    timestamp: str
    node: str
    input_tokens: int
    output_tokens: int
    elapsed_seconds: float


def decode_log_text(log_path: Path) -> str:
    data = log_path.read_bytes()

    for encoding in ("utf-8-sig", "utf-16", "utf-16-le", "utf-16-be"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue

    return data.decode("latin-1")


def iter_log_records(text: str):
    current: list[str] = []

    for raw_line in text.replace("\r\n", "\n").split("\n"):
        line = raw_line.rstrip("\r")
        if LOG_PREFIX_RE.match(line):
            if current:
                yield "\n".join(current)
            current = [line]
        elif current:
            current.append(line)

    if current:
        yield "\n".join(current)


def parse_llm_metric(record: str, index: int) -> LLMCallMetric | None:
    json_start = record.find("{")
    json_end = record.rfind("}")
    if json_start == -1 or json_end == -1 or json_end <= json_start:
        return None

    try:
        payload = json.loads(record[json_start : json_end + 1])
    except json.JSONDecodeError:
        return None

    if payload.get("event") != "llm_invoke_done":
        return None

    input_tokens = int(payload.get("prompt_tokens") or payload.get("input_tokens") or 0)
    output_tokens = int(payload.get("completion_tokens") or payload.get("output_tokens") or 0)
    elapsed_seconds = float(payload.get("elapsed_seconds") or 0.0)

    return LLMCallMetric(
        index=index,
        timestamp=str(payload.get("timestamp") or ""),
        node=str(payload.get("node") or ""),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        elapsed_seconds=elapsed_seconds,
    )


def collect_metrics(log_path: Path) -> list[LLMCallMetric]:
    text = decode_log_text(log_path)
    metrics: list[LLMCallMetric] = []

    for record in iter_log_records(text):
        metric = parse_llm_metric(record, len(metrics) + 1)
        if metric is not None:
            metrics.append(metric)

    return metrics


def collect_metrics_from_csv(csv_path: Path) -> list[LLMCallMetric]:
    metrics: list[LLMCallMetric] = []

    with csv_path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            metrics.append(
                LLMCallMetric(
                    index=int(row["call_index"]),
                    timestamp=row.get("timestamp", ""),
                    node=row.get("node", ""),
                    input_tokens=int(row.get("input_tokens", 0) or 0),
                    output_tokens=int(row.get("output_tokens", 0) or 0),
                    elapsed_seconds=float(row.get("elapsed_seconds", 0.0) or 0.0),
                )
            )

    return metrics


def load_metrics(input_path: Path) -> list[LLMCallMetric]:
    if input_path.suffix.lower() == ".csv":
        return collect_metrics_from_csv(input_path)
    return collect_metrics(input_path)


def format_duration(seconds: float) -> str:
    if seconds >= 60:
        minutes = seconds / 60
        return f"{minutes:.1f} min"
    return f"{seconds:.1f} s"


def build_summary(metrics: list[LLMCallMetric]) -> dict[str, str]:
    input_tokens = [metric.input_tokens for metric in metrics]
    output_tokens = [metric.output_tokens for metric in metrics]
    elapsed = [metric.elapsed_seconds for metric in metrics]

    p95_elapsed = statistics.quantiles(elapsed, n=20, method="inclusive")[18] if len(elapsed) > 1 else elapsed[0]

    return {
        "Total LLM calls": str(len(metrics)),
        "Total input tokens": f"{sum(input_tokens):,}",
        "Total output tokens": f"{sum(output_tokens):,}",
        "Average duration": format_duration(statistics.mean(elapsed)),
        "P95 duration": format_duration(p95_elapsed),
        "Slowest node": max(metrics, key=lambda metric: metric.elapsed_seconds).node or "n/a",
    }


def scale_points(values: list[float], left: float, top: float, width: float, height: float) -> tuple[list[tuple[float, float]], float]:
    max_value = max(values) if values else 0.0
    upper = max_value * 1.1 if max_value > 0 else 1.0
    points: list[tuple[float, float]] = []

    for index, value in enumerate(values):
        if len(values) == 1:
            x_pos = left + width / 2
        else:
            x_pos = left + (index / (len(values) - 1)) * width
        y_pos = top + height - (value / upper) * height
        points.append((x_pos, y_pos))

    return points, upper


def build_chart_svg(
    metrics: list[LLMCallMetric],
    title: str,
    values: list[float],
    color: str,
    x: float,
    y: float,
    width: float,
    height: float,
) -> str:
    outer = [f'<g transform="translate({x},{y})">']
    outer.append(f'<text x="0" y="-12" font-size="20" font-weight="700" fill="#172554">{html.escape(title)}</text>')
    outer.append(f'<rect x="0" y="0" width="{width}" height="{height}" rx="18" fill="#ffffff" stroke="#cbd5e1" />')

    plot_left = 64
    plot_top = 24
    plot_width = width - 92
    plot_height = height - 72

    points, upper = scale_points(values, plot_left, plot_top, plot_width, plot_height)

    for tick_index in range(5):
        value = upper * (4 - tick_index) / 4
        line_y = plot_top + (tick_index / 4) * plot_height
        outer.append(
            f'<line x1="{plot_left}" y1="{line_y:.2f}" x2="{plot_left + plot_width}" y2="{line_y:.2f}" stroke="#e2e8f0" stroke-width="1" />'
        )
        outer.append(
            f'<text x="{plot_left - 10}" y="{line_y + 5:.2f}" text-anchor="end" font-size="12" fill="#475569">{value:,.0f}</text>'
        )

    outer.append(
        f'<line x1="{plot_left}" y1="{plot_top + plot_height}" x2="{plot_left + plot_width}" y2="{plot_top + plot_height}" stroke="#64748b" stroke-width="1.5" />'
    )
    outer.append(
        f'<line x1="{plot_left}" y1="{plot_top}" x2="{plot_left}" y2="{plot_top + plot_height}" stroke="#64748b" stroke-width="1.5" />'
    )

    tick_count = min(len(metrics), 10)
    if tick_count:
        tick_indexes = sorted({
            int(round(i * (len(metrics) - 1) / max(tick_count - 1, 1))) for i in range(tick_count)
        })
        for tick_index in tick_indexes:
            if len(metrics) == 1:
                tick_x = plot_left + plot_width / 2
            else:
                tick_x = plot_left + (tick_index / (len(metrics) - 1)) * plot_width
            outer.append(
                f'<line x1="{tick_x:.2f}" y1="{plot_top + plot_height}" x2="{tick_x:.2f}" y2="{plot_top + plot_height + 6}" stroke="#64748b" stroke-width="1" />'
            )
            outer.append(
                f'<text x="{tick_x:.2f}" y="{plot_top + plot_height + 24}" text-anchor="middle" font-size="12" fill="#475569">{tick_index + 1}</text>'
            )

    if points:
        path = " ".join(f"{point_x:.2f},{point_y:.2f}" for point_x, point_y in points)
        outer.append(
            f'<polyline fill="none" stroke="{color}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round" points="{path}" />'
        )
        for metric, (point_x, point_y), value in zip(metrics, points, values):
            label = html.escape(
                f"Call {metric.index} | {metric.node} | value={value:,.2f} | time={metric.elapsed_seconds:.2f}s"
            )
            outer.append(
                f'<circle cx="{point_x:.2f}" cy="{point_y:.2f}" r="4.5" fill="{color}"><title>{label}</title></circle>'
            )

    outer.append(
        f'<text x="{plot_left + plot_width / 2:.2f}" y="{height - 10}" text-anchor="middle" font-size="13" fill="#475569">LLM call index</text>'
    )
    outer.append("</g>")
    return "\n".join(outer)


def build_html_report(metrics: list[LLMCallMetric], source_log: Path) -> str:
    summary = build_summary(metrics)
    summary_cards = "\n".join(
        (
            '<div class="card">'
            f'<div class="card-label">{html.escape(label)}</div>'
            f'<div class="card-value">{html.escape(value)}</div>'
            '</div>'
        )
        for label, value in summary.items()
    )

    input_svg = build_chart_svg(
        metrics,
        title="Input Tokens per Call",
        values=[float(metric.input_tokens) for metric in metrics],
        color="#2563eb",
        x=36,
        y=72,
        width=SVG_WIDTH - 72,
        height=250,
    )
    output_svg = build_chart_svg(
        metrics,
        title="Output Tokens per Call",
        values=[float(metric.output_tokens) for metric in metrics],
        color="#ea580c",
        x=36,
        y=360,
        width=SVG_WIDTH - 72,
        height=250,
    )
    elapsed_svg = build_chart_svg(
        metrics,
        title="Elapsed Time per Call (seconds)",
        values=[metric.elapsed_seconds for metric in metrics],
        color="#059669",
        x=36,
        y=648,
        width=SVG_WIDTH - 72,
        height=250,
    )

    rows = "\n".join(
        (
            "<tr>"
            f"<td>{metric.index}</td>"
            f"<td>{html.escape(metric.node)}</td>"
            f"<td>{metric.input_tokens:,}</td>"
            f"<td>{metric.output_tokens:,}</td>"
            f"<td>{metric.elapsed_seconds:.3f}</td>"
            f"<td>{html.escape(metric.timestamp)}</td>"
            "</tr>"
        )
        for metric in metrics
    )

    return f"""<!doctype html>
<html lang=\"en\">
<head>
  <meta charset=\"utf-8\">
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
  <title>LLM Metrics Report</title>
  <style>
    :root {{
      color-scheme: light;
      --bg: #f8fafc;
      --panel: #ffffff;
      --text: #0f172a;
      --muted: #475569;
      --line: #cbd5e1;
      --shadow: 0 18px 45px rgba(15, 23, 42, 0.08);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Segoe UI", Tahoma, Geneva, Verdana, sans-serif;
      color: var(--text);
      background:
        radial-gradient(circle at top left, rgba(37, 99, 235, 0.12), transparent 30%),
        radial-gradient(circle at top right, rgba(234, 88, 12, 0.1), transparent 24%),
        linear-gradient(180deg, #f8fafc 0%, #eef2ff 100%);
    }}
    main {{
      width: min(1280px, calc(100vw - 32px));
      margin: 0 auto;
      padding: 32px 0 48px;
    }}
    .hero {{
      display: grid;
      gap: 14px;
      margin-bottom: 20px;
    }}
    h1 {{
      margin: 0;
      font-size: clamp(2rem, 4vw, 3.2rem);
      line-height: 1;
    }}
    p {{ margin: 0; color: var(--muted); }}
    .cards {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 14px;
      margin: 20px 0 24px;
    }}
    .card, .panel {{
      background: rgba(255, 255, 255, 0.92);
      border: 1px solid rgba(203, 213, 225, 0.9);
      border-radius: 18px;
      box-shadow: var(--shadow);
      backdrop-filter: blur(8px);
    }}
    .card {{ padding: 16px 18px; }}
    .card-label {{ font-size: 0.86rem; color: var(--muted); margin-bottom: 8px; }}
    .card-value {{ font-size: 1.55rem; font-weight: 700; }}
    .panel {{ padding: 18px; overflow: auto; }}
    svg {{ width: 100%; height: auto; display: block; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid var(--line); text-align: left; }}
    th {{ font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }}
    @media (max-width: 720px) {{
      main {{ width: min(100vw - 20px, 1280px); padding-top: 20px; }}
      .panel {{ padding: 10px; }}
    }}
  </style>
</head>
<body>
  <main>
    <section class=\"hero\">
      <p>Source log: {html.escape(str(source_log))}</p>
      <h1>LLM Token and Duration Report</h1>
      <p>The x-axis is the chronological LLM call index extracted from each <code>llm_invoke_done</code> log event.</p>
    </section>
    <section class=\"cards\">{summary_cards}</section>
    <section class=\"panel\">
      <svg viewBox=\"0 0 {SVG_WIDTH} {SVG_HEIGHT}\" role=\"img\" aria-label=\"LLM metrics charts\">
        {input_svg}
        {output_svg}
        {elapsed_svg}
      </svg>
    </section>
    <section class=\"panel\" style=\"margin-top: 20px;\">
      <table>
        <thead>
          <tr>
            <th>Call</th>
            <th>Node</th>
            <th>Input Tokens</th>
            <th>Output Tokens</th>
            <th>Seconds</th>
            <th>Timestamp</th>
          </tr>
        </thead>
        <tbody>
          {rows}
        </tbody>
      </table>
    </section>
  </main>
</body>
</html>
"""


def write_png(metrics: list[LLMCallMetric], png_path: Path, source_path: Path) -> None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        from matplotlib import pyplot as plt
    except ImportError as exc:
        raise SystemExit(
            "PNG export requires matplotlib. Install it with: pip install matplotlib"
        ) from exc

    calls = [metric.index for metric in metrics]
    input_tokens = [metric.input_tokens for metric in metrics]
    output_tokens = [metric.output_tokens for metric in metrics]
    elapsed = [metric.elapsed_seconds for metric in metrics]

    figure, axes = plt.subplots(3, 1, figsize=(16, 12), sharex=True)
    figure.patch.set_facecolor("#f8fafc")
    figure.suptitle("LLM Token and Duration Report", fontsize=20, fontweight="bold", color="#0f172a")
    figure.text(0.5, 0.965, f"Source: {source_path}", ha="center", fontsize=10, color="#475569")

    chart_specs = [
        (axes[0], input_tokens, "Input Tokens per Call", "#2563eb"),
        (axes[1], output_tokens, "Output Tokens per Call", "#ea580c"),
        (axes[2], elapsed, "Elapsed Time per Call (seconds)", "#059669"),
    ]

    for axis, values, title, color in chart_specs:
        axis.set_facecolor("#ffffff")
        axis.plot(calls, values, color=color, linewidth=2.5, marker="o", markersize=5)
        axis.fill_between(calls, values, color=color, alpha=0.12)
        axis.set_title(title, loc="left", fontsize=13, fontweight="bold", color="#172554")
        axis.grid(True, color="#e2e8f0", linewidth=1)
        axis.spines["top"].set_visible(False)
        axis.spines["right"].set_visible(False)
        axis.spines["left"].set_color("#94a3b8")
        axis.spines["bottom"].set_color("#94a3b8")
        axis.tick_params(colors="#475569")

    axes[2].set_xlabel("LLM call index", color="#334155")
    axes[2].set_xticks(calls)

    summary = build_summary(metrics)
    summary_text = " | ".join(f"{label}: {value}" for label, value in summary.items())
    figure.text(0.5, 0.02, summary_text, ha="center", fontsize=9, color="#475569")

    figure.tight_layout(rect=(0.03, 0.05, 0.97, 0.94))
    figure.savefig(png_path, dpi=180, bbox_inches="tight", facecolor=figure.get_facecolor())
    plt.close(figure)


def write_csv(metrics: list[LLMCallMetric], csv_path: Path) -> None:
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["call_index", "timestamp", "node", "input_tokens", "output_tokens", "elapsed_seconds"])
        for metric in metrics:
            writer.writerow(
                [
                    metric.index,
                    metric.timestamp,
                    metric.node,
                    metric.input_tokens,
                    metric.output_tokens,
                    f"{metric.elapsed_seconds:.3f}",
                ]
            )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Parse a log or CSV metrics file and build token/time reports."
    )
    parser.add_argument(
        "input_path",
        nargs="?",
        default="logs2.txt",
        help="Path to the source log file or llm_metrics.csv file.",
    )
    parser.add_argument(
        "--html-output",
        default="llm_metrics_report.html",
        help="Output HTML report path.",
    )
    parser.add_argument(
        "--csv-output",
        default="llm_metrics.csv",
        help="Output CSV path for the extracted metrics.",
    )
    parser.add_argument(
        "--png-output",
        help="Optional PNG output path. Works with either log or CSV input.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    input_path = Path(args.input_path)
    html_output = Path(args.html_output)
    csv_output = Path(args.csv_output)
    png_output = Path(args.png_output) if args.png_output else None

    if not input_path.exists():
        raise SystemExit(f"Input file not found: {input_path}")

    metrics = load_metrics(input_path)
    if not metrics:
        raise SystemExit("No LLM metrics were found in the input file.")

    html_output.write_text(build_html_report(metrics, input_path), encoding="utf-8")

    if input_path.suffix.lower() != ".csv" or csv_output != input_path:
        write_csv(metrics, csv_output)

    if png_output is not None:
        write_png(metrics, png_output, input_path)

    total_input = sum(metric.input_tokens for metric in metrics)
    total_output = sum(metric.output_tokens for metric in metrics)
    avg_seconds = statistics.mean(metric.elapsed_seconds for metric in metrics)

    print(f"Parsed {len(metrics)} LLM calls from {input_path}")
    print(f"Input tokens: {total_input:,}")
    print(f"Output tokens: {total_output:,}")
    print(f"Average duration: {avg_seconds:.3f} seconds")
    print(f"HTML report: {html_output}")
    if input_path.suffix.lower() != ".csv" or csv_output != input_path:
        print(f"CSV export: {csv_output}")
    if png_output is not None:
        print(f"PNG export: {png_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())