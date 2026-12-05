"""Self-contained HTML report (no external assets, no JS; light/dark aware, prints cleanly)."""
from __future__ import annotations
from html import escape

METHOD_LABEL = {"A_plain_split_conformal": "A. Plain split conformal",
                "B_normalised": "B. Normalised (scale model)",
                "C_normalised_mondrian": "C. Normalised + Mondrian (ours)"}
METHOD_VAR = {"A_plain_split_conformal": "--a", "B_normalised": "--b", "C_normalised_mondrian": "--c"}


def _f(x, d=3):
    return "" if x is None else format(x, f".{d}f")


def _axes(W, H, L, B, T, R, xt, yt, xl, yl, sx, sy):
    g = [f'<line x1="{L}" y1="{H-B}" x2="{W-R}" y2="{H-B}" class="ax"/><line x1="{L}" y1="{T}" x2="{L}" y2="{H-B}" class="ax"/>']
    for v in xt:
        g.append(f'<line x1="{sx(v):.1f}" y1="{H-B}" x2="{sx(v):.1f}" y2="{H-B+4}" class="ax"/>'
                 f'<text x="{sx(v):.1f}" y="{H-B+16}" text-anchor="middle">{v:g}</text>')
    for v in yt:
        g.append(f'<line x1="{L}" y1="{sy(v):.1f}" x2="{W-R}" y2="{sy(v):.1f}" class="grid"/>'
                 f'<text x="{L-6}" y="{sy(v)+4:.1f}" text-anchor="end">{v:g}</text>')
    g.append(f'<text x="{(L+W-R)/2:.0f}" y="{H-4}" text-anchor="middle">{escape(xl)}</text>'
             f'<text transform="translate(12 {(T+H-B)/2:.0f}) rotate(-90)" text-anchor="middle">{escape(yl)}</text>')
    return "".join(g)


def _curve_svg(pts):
    W, H, L, B, T, R = 360, 300, 46, 40, 12, 12
    sx = lambda v: L + (v - 0.5) / 0.5 * (W - L - R)
    sy = lambda v: H - B - (v - 0.5) / 0.5 * (H - B - T)
    line = " ".join(f"{sx(p['nominal']):.1f},{sy(p['empirical']):.1f}" for p in pts)
    ticks = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
    return (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Calibration curve: empirical versus nominal coverage">'
            + _axes(W, H, L, B, T, R, ticks, ticks, "nominal coverage", "empirical coverage", sx, sy)
            + f'<line x1="{sx(.5)}" y1="{sy(.5)}" x2="{sx(1)}" y2="{sy(1)}" class="ideal"/>'
            f'<polyline points="{line}" fill="none" stroke="var(--c)" stroke-width="2.5"/>'
            + "".join(f'<circle cx="{sx(p["nominal"]):.1f}" cy="{sy(p["empirical"]):.1f}" r="2.5" fill="var(--c)"/>' for p in pts)
            + "</svg>")


def _shift_svg(rows):
    W, H, L, B, T, R = 420, 300, 46, 40, 12, 12
    lo_y = min(0.7, min(r[k] for r in rows for k in METHOD_LABEL) - 0.02)
    sx = lambda v: L + v * (W - L - R)
    sy = lambda v: H - B - (v - lo_y) / (1.0 - lo_y) * (H - B - T)
    yt = [round(lo_y + i * (1 - lo_y) / 5, 2) for i in range(6)]
    g = [_axes(W, H, L, B, T, R, (0, 0.25, 0.5, 0.75, 1.0), yt, "share of illiquid bonds in the book",
               "coverage at 90% nominal", sx, sy),
         f'<line x1="{L}" y1="{sy(.9):.1f}" x2="{W-R}" y2="{sy(.9):.1f}" class="ideal"/>']
    for k, var in METHOD_VAR.items():
        pts = " ".join(f"{sx(r['illiquid_share']):.1f},{sy(r[k]):.1f}" for r in rows)
        g.append(f'<polyline points="{pts}" fill="none" stroke="var({var})" stroke-width="2.5"/>')
        g += [f'<circle cx="{sx(r["illiquid_share"]):.1f}" cy="{sy(r[k]):.1f}" r="3" fill="var({var})"/>' for r in rows]
    return f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Coverage as the illiquid share of the book grows">{"".join(g)}</svg>'


def _interval_bar(c):
    """Interval [lo, hi] with point estimate (dot) and realised price (tick), on a padded local scale."""
    lo, hi, pt, tr = c["lo"], c["hi"], c["price"], c["true_price"]
    xs = [lo, hi, pt] + ([tr] if tr is not None else [])
    a, b = min(xs), max(xs)
    pad = max((b - a) * 0.15, 0.25)
    a, b = a - pad, b + pad
    X = lambda v: 8 + (v - a) / (b - a) * 224
    s = (f'<svg viewBox="0 0 240 34" class="bar" role="img" aria-label="interval {lo:.2f} to {hi:.2f}">'
         f'<line x1="{X(lo):.1f}" y1="14" x2="{X(hi):.1f}" y2="14" stroke="var(--c)" stroke-width="7" stroke-linecap="round" opacity=".35"/>'
         f'<circle cx="{X(pt):.1f}" cy="14" r="5" fill="var(--c)"/>'
         f'<text x="{X(lo):.1f}" y="32" text-anchor="middle">{lo:.2f}</text><text x="{X(hi):.1f}" y="32" text-anchor="middle">{hi:.2f}</text>')
    if tr is not None:
        s += f'<line x1="{X(tr):.1f}" y1="4" x2="{X(tr):.1f}" y2="24" stroke="var(--fg)" stroke-width="2"/>'
    return s + "</svg>"


def _card(c):
    drivers = "".join(f'<span class="chip">{escape(d["feature"])} &times;{d["spread_factor"]:.2f}</span>' for d in c.get("drivers", []))
    comp = "".join(f"<li>{escape(x)}</li>" for x in c["comparables"]) or "<li>none: no training bond close enough</li>"
    head = f'<div class="lbl">{escape(c["label"])}</div>'
    meta = f'<div class="mut">coupon {c["coupon"]*100:.2f}% | model z-spread {c["spread_bps"]:.0f} bps</div>'
    if c["abstain"]:
        width = "" if c["lo"] != c["lo"] else f'<div class="mut">90% interval would span {c["hi"]-c["lo"]:.1f} pts</div>'
        return (f'<div class="card abst">{head}<b class="bad">ABSTAIN: {escape(c["reason"].replace("_", " "))}</b>'
                f'<div class="big noq">NO QUOTE</div>{width}'
                f'<div class="mut">indicative mid {c["price"]:.2f} (kept for audit, never released as a price)</div>'
                f'{meta}<div class="chips">{drivers}</div><ul>{comp}</ul></div>')
    tp = "" if c["true_price"] is None else f' | realised <b>{c["true_price"]:.2f}</b>'
    return (f'<div class="card">{head}<b class="ok">PRICED</b><div class="big">{c["price"]:.2f}</div>'
            f'{_interval_bar(c)}<div>90% interval {c["lo"]:.2f} to {c["hi"]:.2f}{tp}</div>{meta}'
            f'<div class="chips">{drivers}</div><ul>{comp}</ul></div>')


def _robustness(rob):
    if not rob:
        return ('<p class="mut">Run <code>python -m yubi_p2.robustness</code> (or <code>make robustness</code>) '
                'to add the 25-market generalisation study here.</p>')
    s = rob["summary"]
    row = lambda k, lab: (f"<tr><td>{lab}</td><td>{_f(s[k]['min'])}</td><td>{_f(s[k]['median'])}</td>"
                          f"<td>{_f(s[k]['max'])}</td><td>{_f(s[k]['mean'])}</td></tr>")
    return (f'<p>{s["markets"]} unseen markets (seeds {rob["markets"][0]["seed"]} to {rob["markets"][-1]["seed"]}, '
            f'n = {s["n_range"][0]:,} to {s["n_range"][1]:,}); model, alpha and policy unchanged. '
            f'Worst single bucket in any market: <b>{_f(s["worst_bucket_coverage"])}</b>.</p>'
            '<div class="scroll"><table><tr><th>metric (90% nominal)</th><th>min</th><th>median</th><th>max</th><th>mean</th></tr>'
            + row("coverage", "coverage, overall (C)") + row("coverage_illiquid", "coverage, illiquid bucket (C)")
            + row("coverage_mid", "coverage, mid bucket (C)") + row("coverage_liquid", "coverage, liquid bucket (C)")
            + row("plain_coverage_illiquid", "coverage, illiquid bucket (A, plain)")
            + row("accept_rate", f"accept rate at {rob['max_width']:g}-pt policy")
            + row("coverage_on_accepted", "coverage on accepted bonds")
            + row("MAE_accepted", "price MAE, accepted (pts)") + row("MAE_abstained", "price MAE, abstained (pts)")
            + "</table></div>")


def _ex_row(e):
    ok = e["theory_lo"] - 3 * e["mc_std_err"] <= e["mean_coverage"] <= e["theory_hi"] + 3 * e["mc_std_err"]
    verdict = '<b class="ok">inside</b>' if ok else '<b class="bad">outside</b>'
    return (f"<tr><td>{e['bucket']}</td><td>{e['n_cal']}</td><td>{_f(e['mean_coverage'], 4)} &plusmn; {_f(2 * e['mc_std_err'], 4)}</td>"
            f"<td>[{_f(e['theory_lo'], 4)}, {_f(e['theory_hi'], 4)}]</td><td>{verdict}</td></tr>")


def write_html(rep, lat, path, rob=None):
    cov = rep["coverage"]
    c90 = cov["C_normalised_mondrian"]["0.1"]
    rows = "".join(
        f"<tr><td><span class='dot' style='background:var({METHOD_VAR[n]})'></span>{escape(METHOD_LABEL[n])}</td>"
        + "".join(f"<td>{_f(r[a]['overall'])}</td>" for a in ("0.2", "0.1", "0.05"))
        + f"<td>{_f(r['0.1']['by_bucket']['illiquid'])} / {_f(r['0.1']['by_bucket']['mid'])} / {_f(r['0.1']['by_bucket']['liquid'])}</td>"
        f"<td>{r['0.1']['avg_price_width']:.2f}</td></tr>" for n, r in cov.items())
    shift_rows = "".join(f"<tr><td>{r['illiquid_share']:.0%}</td>" + "".join(f"<td>{_f(r[k])}</td>" for k in METHOD_LABEL) + "</tr>"
                         for r in rep["shift"])
    ex_rows = "".join(_ex_row(e) for e in rep["exchangeability"])
    ab = "".join(f"<tr{' class=hl' if r['max_width'] == 4.0 else ''}><td>{r['max_width']}</td><td>{_f(r['accept_rate'])}</td>"
                 f"<td>{_f(r['coverage_on_accepted'])}</td><td>{_f(r['MAE_accepted'])}</td><td>{_f(r['MAE_abstained'])}</td></tr>"
                 for r in rep["abstain"])
    p, env = rep["point"], rep["env"]
    acc4 = next(r for r in rep["abstain"] if r["max_width"] == 4.0)
    worst = min(c90["by_bucket"].values())
    kpi = lambda v, l: f'<div class="kpi"><div class="kv">{v}</div><div class="mut">{l}</div></div>'
    legend = "".join(f"<span><span class='dot' style='background:var({v})'></span>{escape(METHOD_LABEL[k])}</span>"
                     for k, v in METHOD_VAR.items())
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Illiquid Bond Valuation Report</title><style>
:root{{--bg:#fafaf7;--fg:#1c1c1a;--mut:#62625c;--card:#fff;--bd:#dcdcd4;--bad:#b3261e;--ok:#0b6e4f;
--a:#c2410c;--b:#a16207;--c:#0b6e4f;--hl:#eef6f1}}
@media(prefers-color-scheme:dark){{:root{{--bg:#141412;--fg:#ececE6;--mut:#a3a39a;--card:#1d1d1a;--bd:#34342f;--bad:#ff8a80;--ok:#4fd1a1;
--a:#fb923c;--b:#facc15;--c:#4fd1a1;--hl:#1c2b24}}}}
*{{box-sizing:border-box}}body{{margin:0 auto;padding:28px 22px 60px;background:var(--bg);color:var(--fg);font:15px/1.55 system-ui,-apple-system,Segoe UI,sans-serif;max-width:1040px}}
h1{{font-size:24px;margin:0 0 4px}}h2{{font-size:17px;margin:34px 0 8px;padding-top:12px;border-top:1px solid var(--bd)}}p{{margin:6px 0 10px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}}
.card{{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:14px}}.card.abst{{border-style:dashed}}
.lbl{{font-weight:600;font-size:14px;margin-bottom:2px}}.big{{font-size:30px;font-weight:650;font-variant-numeric:tabular-nums}}.noq{{color:var(--bad);font-size:24px;letter-spacing:.04em}}
.mut{{color:var(--mut);font-size:13px}}.ok{{color:var(--ok)}}.bad{{color:var(--bad)}}ul{{margin:6px 0 0;padding-left:18px;font-size:12.5px}}
.chips{{margin-top:6px;display:flex;flex-wrap:wrap;gap:4px}}.chip{{font-size:11.5px;border:1px solid var(--bd);border-radius:99px;padding:1px 8px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:16px 0}}.kpi{{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:12px}}
.kv{{font-size:24px;font-weight:650;font-variant-numeric:tabular-nums}}
.scroll{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}}td,th{{border-bottom:1px solid var(--bd);padding:6px 8px;text-align:left}}
tr.hl td{{background:var(--hl)}}.dot{{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:7px}}
svg{{max-width:100%;height:auto}}svg text{{fill:var(--mut);font-size:11px}}svg .ax{{stroke:var(--mut)}}svg .grid{{stroke:var(--bd)}}svg .ideal{{stroke:var(--mut);stroke-dasharray:4 4}}
svg.bar{{width:240px;display:block;margin:4px 0}}.two{{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:18px;align-items:start}}
.legend span{{margin-right:14px;font-size:13px}}code{{font-size:12.5px}}.note{{border-left:3px solid var(--bd);padding:4px 12px;color:var(--mut);font-size:13px}}
</style></head><body>
<h1>Illiquid Bond Valuation: price, calibrated interval, or a reasoned refusal</h1>
<p class="mut">seed {env['seed']} | {env['n_bonds']:,} synthetic bonds | train / calibration / test {env['split'][0]:,} / {env['split'][1]:,} / {env['split'][2]:,} | settle {env['settle']} | ridge &lambda; {env['ridge_lambda']:g}</p>
<div class="kpis">{kpi(_f(c90['overall']), "coverage at 90% nominal (test)")}{kpi(_f(worst), "worst liquidity bucket at 90%")}
{kpi(f"{p['model_price_MAE']:.2f} <span class=mut>vs {p['baseline_rating_sector_MAE']:.2f}</span>", "price MAE (pts) vs rating&times;sector baseline")}
{kpi(f"{acc4['accept_rate']:.0%}", f"priced under the 4-pt policy; MAE {acc4['MAE_accepted']:.2f} priced vs {acc4['MAE_abstained']:.2f} refused")}</div>

<h2>Sample valuations</h2>
<p class="mut">Bar: 90% interval; dot: point estimate; black tick: realised fair price (known only because the data are synthetic). Chips: exact multiplicative effect of each feature on the median spread versus an average training bond.</p>
<div class="grid">{"".join(_card(c) for c in rep['showcase'])}</div>

<h2>Coverage by method (held-out test set)</h2>
<div class="scroll"><table><tr><th>method</th><th>80%</th><th>90%</th><th>95%</th><th>90%: illiquid / mid / liquid</th><th>90% avg width (pts)</th></tr>{rows}</table></div>
<p class="note">Marginal coverage looks fine for every method. Only the per-bucket view shows plain conformal under-covering illiquid bonds, the bonds this engine exists for.</p>

<h2>Covariate shift: the book becomes more illiquid</h2>
<div class="two"><div>{_shift_svg(rep['shift'])}<div class="legend">{legend}</div></div>
<div><p>The test book is resampled so that a growing share of it is illiquid (200 resamples per point). Mondrian calibration guarantees coverage <i>inside each bucket</i>, so it holds for any bucket mix; pooled methods drift towards their illiquid-bucket coverage.</p>
<div class="scroll"><table><tr><th>illiquid share</th><th>A</th><th>B</th><th>C</th></tr>{shift_rows}</table></div></div></div>

<h2>Finite-sample guarantee, checked</h2>
<p>Split-conformal theory says that, with n calibration scores exchangeable with the test score, expected coverage lies in [1&minus;&alpha;, 1&minus;&alpha;+1/(n+1)]. Re-drawing the calibration/test split 400 times inside each bucket:</p>
<div class="scroll"><table><tr><th>bucket</th><th>n_cal</th><th>mean coverage &plusmn; 2 s.e.</th><th>theory band</th><th>verdict</th></tr>{ex_rows}</table></div>

<h2>Calibration curve (method C)</h2>
<div class="two"><div>{_curve_svg(rep['calibration_curve'])}</div>
<p>Empirical against nominal coverage over 25 levels from 50% to 98%. Dashed: perfect calibration. One model serves every level; the intervals are nested across &alpha; (tested).</p></div>

<h2>Abstain gate: accuracy you can buy with refusals</h2>
<div class="scroll"><table><tr><th>max width (pts)</th><th>accept rate</th><th>coverage on accepted</th><th>MAE accepted</th><th>MAE abstained</th></tr>{ab}</table></div>
<p class="note">Coverage on accepted bonds is empirical, not guaranteed: abstaining on width conditions on the interval itself. The default 4-pt policy is highlighted; it is a risk-appetite knob, not a fitted parameter.</p>

<h2>Generalisation across unseen markets</h2>{_robustness(rob)}

<h2>Latency</h2><p>single valuation p50 {lat['single_us_p50']:.0f} &micro;s, p95 {lat['single_us_p95']:.0f} &micro;s, p99 {lat['single_us_p99']:.0f} &micro;s | batch {lat['batch_per_sec']:,.0f} valuations/s <span class="mut">(machine dependent; kept out of report.json so that file stays deterministic)</span></p>
<p class="note">All numbers come from a seeded synthetic market and say nothing about real Yubi data.</p>
</body></html>
"""
    path.write_text(html, encoding="utf-8", newline="\n")
