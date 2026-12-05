"""Self-contained HTML report (no external assets; light/dark aware)."""
from __future__ import annotations
from html import escape


def _curve_svg(pts):
    W = H = 240
    xy = lambda p: (30 + (p["nominal"] - 0.5) / 0.5 * (W - 40), H - 25 - (p["empirical"] - 0.5) / 0.5 * (H - 40))
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in map(xy, pts))
    return (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Calibration curve"><line x1="30" y1="{H-25}" x2="{W-10}" y2="15" '
            f'stroke="var(--mut)" stroke-dasharray="4"/><polyline points="{line}" fill="none" stroke="var(--acc)" stroke-width="2.5"/>'
            f'<text x="30" y="{H-6}" fill="var(--mut)" font-size="10">nominal coverage 0.5 to 1.0</text></svg>')


def write_html(rep, lat, path):
    cov = rep["coverage"]
    rows = "".join(
        f"<tr><td>{escape(n)}</td>" + "".join(
            f"<td>{r[a]['overall']:.3f}</td><td>{r[a]['illiquid_shift']:.3f}</td><td>{r[a]['by_bucket']['illiquid']:.3f} / {r[a]['by_bucket']['mid']:.3f} / {r[a]['by_bucket']['liquid']:.3f}</td><td>{r[a]['avg_price_width']:.2f}</td>"
            for a in ["0.1"]) + "</tr>" for n, r in cov.items())
    cards = ""
    for c in rep["showcase"]:
        tag = f'<b class="bad">ABSTAIN: {escape(c["reason"])}</b>' if c["abstain"] else '<b class="ok">PRICED</b>'
        rng = "n/a" if c["lo"] != c["lo"] else f'{c["lo"]:.2f} to {c["hi"]:.2f}'
        tp = "" if c["true_price"] is None else f' | realised {c["true_price"]:.2f}'
        comp = "".join(f"<li>{escape(x)}</li>" for x in c["comparables"]) or "<li>none within support</li>"
        cards += (f'<div class="card"><div>{escape(c["label"])}</div>{tag}<div class="big">{c["price"]:.2f}</div>'
                  f'<div>90% interval: {rng}{tp}</div><div class="mut">z-spread {c["spread_bps"]:.0f} bps | coupon {c["coupon"]*100:.2f}%</div>'
                  f'<ul>{comp}</ul></div>')
    ab = "".join(f"<tr><td>{r['max_width']}</td><td>{r['accept_rate']:.3f}</td><td>{'' if r['coverage_on_accepted'] is None else format(r['coverage_on_accepted'], '.3f')}</td>"
                 f"<td>{'' if r['MAE_accepted'] is None else format(r['MAE_accepted'], '.3f')}</td><td>{'' if r['MAE_abstained'] is None else format(r['MAE_abstained'], '.3f')}</td></tr>" for r in rep["abstain"])
    p = rep["point"]
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Illiquid Bond Valuation Report</title><style>
:root{{--bg:#fafaf7;--fg:#1c1c1a;--mut:#6b6b66;--acc:#0b6e4f;--card:#fff;--bd:#dcdcd4;--bad:#b3261e}}
@media(prefers-color-scheme:dark){{:root{{--bg:#151513;--fg:#ececE6;--mut:#9a9a92;--acc:#4fd1a1;--card:#1e1e1b;--bd:#34342f;--bad:#ff8a80}}}}
body{{margin:0;padding:24px;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;max-width:1000px;margin-inline:auto}}
h1{{font-size:22px}}h2{{font-size:16px;margin-top:28px}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}}
.card{{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:12px}}.big{{font-size:28px;font-weight:600}}
.mut{{color:var(--mut);font-size:13px}}.ok{{color:var(--acc)}}.bad{{color:var(--bad)}}ul{{margin:6px 0 0;padding-left:18px;font-size:13px}}
.scroll{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:13px}}td,th{{border-bottom:1px solid var(--bd);padding:6px 8px;text-align:left}}svg{{max-width:100%;height:auto}}
</style></head><body><h1>Illiquid Bond Valuation: point estimate, calibrated interval, abstain gate</h1>
<p class="mut">seed {rep['env']['seed']} | {rep['env']['n_bonds']} synthetic bonds | split {rep['env']['split']} | settle {rep['env']['settle']}</p>
<h2>Sample valuations</h2><div class="grid">{cards}</div>
<h2>Point accuracy (price points vs realised fair price)</h2>
<p>Model MAE <b>{p['model_price_MAE']:.3f}</b> vs rating&times;sector baseline <b>{p['baseline_rating_sector_MAE']:.3f}</b>. Spread MAE {p['model_spread_MAE_bps']:.1f} vs {p['baseline_spread_MAE_bps']:.1f} bps.</p>
<h2>Coverage at 90% nominal (test set)</h2><div class="scroll"><table><tr><th>method</th><th>overall</th><th>illiquid shift</th><th>illiquid / mid / liquid</th><th>avg width (pts)</th></tr>{rows}</table></div>
<h2>Calibration curve (method C)</h2>{_curve_svg(rep['calibration_curve'])}
<h2>Abstain gate trade-off at 90%</h2><div class="scroll"><table><tr><th>max width (pts)</th><th>accept rate</th><th>coverage on accepted</th><th>MAE accepted</th><th>MAE abstained</th></tr>{ab}</table></div>
<h2>Latency</h2><p>single valuation p50 {lat['single_us_p50']:.0f} us, p95 {lat['single_us_p95']:.0f} us, p99 {lat['single_us_p99']:.0f} us | batch {lat['batch_per_sec']:.0f} valuations/s</p>
</body></html>"""
    path.write_text(html, encoding="utf-8")
