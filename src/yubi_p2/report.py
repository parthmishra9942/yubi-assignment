"""Self-contained HTML report: no external assets, no JavaScript, dark theme with a red accent, prints cleanly."""
from __future__ import annotations
from html import escape

AUTHOR = "Parth Mishra"
AFFILIATION = "VIT Bhopal University · 23BAI10539"
REPO = "https://github.com/parthmishra9942/yubi-assignment"

METHOD_LABEL = {"A_plain_split_conformal": "A · Plain split conformal",
                "B_normalised": "B · Normalised (scale model)",
                "C_normalised_mondrian": "C · Normalised + Mondrian (ours)"}
METHOD_VAR = {"A_plain_split_conformal": "--a", "B_normalised": "--b", "C_normalised_mondrian": "--c"}
SECTIONS = [("valuations", "Sample valuations"), ("coverage", "Coverage by method"), ("shift", "Covariate shift"),
            ("theorem", "Finite-sample guarantee"), ("calibration", "Calibration curve"), ("abstain", "Abstain gate"),
            ("robustness", "Unseen markets"), ("runtime", "Latency & reproducibility")]


def _f(x, d=3):
    return "" if x is None else format(x, f".{d}f")


def _axes(W, H, L, B, T, R, xt, yt, xl, yl, sx, sy, xfmt="{:g}"):
    g = [f'<line x1="{L}" y1="{H-B}" x2="{W-R}" y2="{H-B}" class="ax"/>']
    for v in xt:
        g.append(f'<text x="{sx(v):.1f}" y="{H-B+17}" text-anchor="middle">{xfmt.format(v)}</text>')
    for v in yt:
        g.append(f'<line x1="{L}" y1="{sy(v):.1f}" x2="{W-R}" y2="{sy(v):.1f}" class="gl"/>'
                 f'<text x="{L-8}" y="{sy(v)+4:.1f}" text-anchor="end">{v:.2f}</text>')
    g.append(f'<text x="{(L+W-R)/2:.0f}" y="{H-4}" text-anchor="middle" class="axl">{escape(xl)}</text>'
             f'<text transform="translate(13 {(T+H-B)/2:.0f}) rotate(-90)" text-anchor="middle" class="axl">{escape(yl)}</text>')
    return "".join(g)


def _curve_svg(pts):
    W, H, L, B, T, R = 420, 320, 50, 42, 14, 14
    sx = lambda v: L + (v - 0.5) / 0.5 * (W - L - R)
    sy = lambda v: H - B - (v - 0.5) / 0.5 * (H - B - T)
    ticks = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
    line = " ".join(f"{sx(p['nominal']):.1f},{sy(p['empirical']):.1f}" for p in pts)
    area = f"{sx(pts[0]['nominal']):.1f},{sy(0.5):.1f} {line} {sx(pts[-1]['nominal']):.1f},{sy(0.5):.1f}"
    return (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Calibration curve: empirical versus nominal coverage">'
            '<defs><linearGradient id="cg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--c)" stop-opacity=".28"/>'
            '<stop offset="1" stop-color="var(--c)" stop-opacity="0"/></linearGradient></defs>'
            + _axes(W, H, L, B, T, R, ticks, ticks, "nominal coverage", "empirical coverage", sx, sy, "{:.0%}")
            + f'<polygon points="{area}" fill="url(#cg)"/>'
            f'<line x1="{sx(.5)}" y1="{sy(.5)}" x2="{sx(1)}" y2="{sy(1)}" class="ideal"/>'
            f'<polyline points="{line}" fill="none" stroke="var(--c)" stroke-width="2.5" stroke-linejoin="round"/>'
            + "".join(f'<circle cx="{sx(p["nominal"]):.1f}" cy="{sy(p["empirical"]):.1f}" r="2.6" fill="var(--bg)" stroke="var(--c)" stroke-width="1.6"/>' for p in pts)
            + "</svg>")


def _shift_svg(rows):
    W, H, L, B, T, R = 460, 320, 50, 42, 14, 14
    lo_y = min(0.75, min(r[k] for r in rows for k in METHOD_LABEL) - 0.02)
    sx = lambda v: L + v * (W - L - R)
    sy = lambda v: H - B - (v - lo_y) / (1.0 - lo_y) * (H - B - T)
    yt = [lo_y + i * (1 - lo_y) / 5 for i in range(6)]
    g = [_axes(W, H, L, B, T, R, (0, 0.25, 0.5, 0.75, 1.0), yt, "share of illiquid bonds in the book",
               "coverage at 90% nominal", sx, sy, "{:.0%}"),
         f'<line x1="{L}" y1="{sy(.9):.1f}" x2="{W-R}" y2="{sy(.9):.1f}" class="ideal"/>'
         f'<text x="{W-R-4}" y="{sy(.9)-6:.1f}" text-anchor="end" class="tgt">90% target</text>']
    for k, var in METHOD_VAR.items():
        pts = " ".join(f"{sx(r['illiquid_share']):.1f},{sy(r[k]):.1f}" for r in rows)
        wdt = 3.2 if k.startswith("C") else 2
        dash = ' stroke-dasharray="6 4"' if k.startswith("B") else ""
        g.append(f'<polyline points="{pts}" fill="none" stroke="var({var})" stroke-width="{wdt}" stroke-linejoin="round"{dash}/>')
        g += [f'<circle cx="{sx(r["illiquid_share"]):.1f}" cy="{sy(r[k]):.1f}" r="3.4" fill="var({var})"/>' for r in rows]
    return f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Coverage as the illiquid share of the book grows">{"".join(g)}</svg>'


def _interval_bar(c):
    """Interval [lo, hi] with point estimate (dot) and realised price (tick), on a padded local scale."""
    lo, hi, pt, tr = c["lo"], c["hi"], c["price"], c["true_price"]
    xs = [lo, hi, pt] + ([tr] if tr is not None else [])
    a, b = min(xs), max(xs)
    pad = max((b - a) * 0.12, 0.25)
    a, b = a - pad, b + pad
    X = lambda v: 10 + (v - a) / (b - a) * 240
    s = (f'<svg viewBox="0 0 260 38" class="bar" role="img" aria-label="90% interval {lo:.2f} to {hi:.2f}">'
         f'<line x1="10" y1="15" x2="250" y2="15" stroke="var(--line)" stroke-width="2"/>'
         f'<line x1="{X(lo):.1f}" y1="15" x2="{X(hi):.1f}" y2="15" stroke="var(--c)" stroke-width="8" stroke-linecap="round" opacity=".45"/>'
         f'<circle cx="{X(pt):.1f}" cy="15" r="5.5" fill="var(--c)"/>'
         f'<text x="{X(lo):.1f}" y="35" text-anchor="middle">{lo:.2f}</text><text x="{X(hi):.1f}" y="35" text-anchor="middle">{hi:.2f}</text>')
    if tr is not None:
        s += f'<line x1="{X(tr):.1f}" y1="4" x2="{X(tr):.1f}" y2="26" stroke="var(--fg)" stroke-width="2"/>'
    return s + "</svg>"


def _card(c):
    drivers = "".join(f'<span class="chip">{escape(d["feature"])} <b>×{d["spread_factor"]:.2f}</b></span>' for d in c.get("drivers", []))
    comp = "".join(f"<li>{escape(x)}</li>" for x in c["comparables"]) or "<li>none: no training bond is close enough</li>"
    head = f'<div class="lbl">{escape(c["label"])}</div>'
    meta = (f'<dl class="kv"><dt>coupon</dt><dd>{c["coupon"]*100:.2f}%</dd>'
            f'<dt>model z-spread</dt><dd>{c["spread_bps"]:.0f} bps</dd>')
    foot = f'<div class="sub">Spread drivers</div><div class="chips">{drivers}</div><div class="sub">Comparables</div><ul>{comp}</ul>'
    if c["abstain"]:
        width = "" if c["lo"] != c["lo"] else f'<dt>90% interval would span</dt><dd>{c["hi"]-c["lo"]:.1f} pts</dd>'
        return (f'<article class="card refuse"><div class="tag tag-r">ABSTAIN · {escape(c["reason"].replace("_", " "))}</div>{head}'
                f'<div class="big noq">NO QUOTE</div>{meta}{width}'
                f'<dt>indicative mid</dt><dd>{c["price"]:.2f} <span class="mut">(audit)</span></dd></dl>{foot}</article>')
    tp = "" if c["true_price"] is None else f'<dt>realised fair price</dt><dd>{c["true_price"]:.2f}</dd>'
    return (f'<article class="card"><div class="tag">PRICED · 90% interval</div>{head}<div class="big">{c["price"]:.2f}</div>'
            f'{_interval_bar(c)}{meta}<dt>interval</dt><dd>{c["lo"]:.2f} – {c["hi"]:.2f}</dd>{tp}</dl>{foot}</article>')


def _robustness(rob):
    if not rob:
        return ('<p class="mut">Run <code>make robustness</code> (or <code>python -m yubi_p2.robustness</code>) '
                'to add the 25-market generalisation study here.</p>')
    s = rob["summary"]
    row = lambda k, lab, cls="": (f"<tr{cls}><td>{lab}</td><td>{_f(s[k]['min'])}</td><td>{_f(s[k]['median'])}</td>"
                                  f"<td>{_f(s[k]['max'])}</td><td>{_f(s[k]['mean'])}</td></tr>")
    return (f'<div class="stats"><div><b>{s["markets"]}</b><span>unseen markets</span></div>'
            f'<div><b>{s["n_range"][0]:,}–{s["n_range"][1]:,}</b><span>bonds per market</span></div>'
            f'<div><b>{_f(s["coverage"]["mean"])}</b><span>mean coverage at 90%</span></div>'
            f'<div><b>{_f(s["worst_bucket_coverage"])}</b><span>worst bucket, any market</span></div></div>'
            f'<p class="mut">Seeds {rob["markets"][0]["seed"]}–{rob["markets"][-1]["seed"]}, disjoint from the main run and the tests. '
            'Model, α and policy are unchanged; nothing is tuned per market.</p>'
            '<div class="panel scroll"><table><thead><tr><th>metric at 90% nominal</th><th>min</th><th>median</th><th>max</th><th>mean</th></tr></thead><tbody>'
            + row("coverage", "coverage · overall (C)", " class=hl") + row("coverage_illiquid", "coverage · illiquid bucket (C)")
            + row("coverage_mid", "coverage · mid bucket (C)") + row("coverage_liquid", "coverage · liquid bucket (C)")
            + row("plain_coverage_illiquid", "coverage · illiquid bucket (A, plain)", " class=warn")
            + row("accept_rate", f"accept rate · {rob['max_width']:g}-pt policy")
            + row("coverage_on_accepted", "coverage on accepted bonds")
            + row("MAE_accepted", "price MAE · accepted (pts)") + row("MAE_abstained", "price MAE · abstained (pts)")
            + "</tbody></table></div>")


def _ex_row(e):
    ok = e["theory_lo"] - 3 * e["mc_std_err"] <= e["mean_coverage"] <= e["theory_hi"] + 3 * e["mc_std_err"]
    verdict = '<span class="pill ok">✓ inside</span>' if ok else '<span class="pill bad">✗ outside</span>'
    return (f"<tr><td>{e['bucket']}</td><td>{e['n_cal']}</td><td>{_f(e['mean_coverage'], 4)} ± {_f(2 * e['mc_std_err'], 4)}</td>"
            f"<td>[{_f(e['theory_lo'], 4)}, {_f(e['theory_hi'], 4)}]</td><td>{verdict}</td></tr>")


def _section(i, sid, title, lead, body):
    return (f'<section id="{sid}"><div class="sh"><span class="num">{i:02d}</span><h2>{title}</h2></div>'
            f'<p class="lead">{lead}</p>{body}</section>')


CSS = """
:root{--bg:#09090b;--bg2:#0f0f12;--card:#131317;--card2:#18181d;--line:#26262d;--line2:#33333c;--fg:#f2f2f4;--mut:#9b9ba6;--dim:#6c6c76;
--red:#e5383b;--red2:#ff5a5f;--redbg:rgba(229,56,59,.10);--a:#6e6e78;--b:#d6d6dc;--c:#ff3b47;--ok:#f2f2f4}
*{box-sizing:border-box}html{scroll-behavior:smooth;color-scheme:dark}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 Inter,"Segoe UI",system-ui,-apple-system,sans-serif;-webkit-font-smoothing:antialiased}
body:before{content:"";position:fixed;inset:0;pointer-events:none;background:radial-gradient(900px 500px at 85% -10%,rgba(229,56,59,.16),transparent 60%),radial-gradient(700px 400px at -10% 30%,rgba(229,56,59,.06),transparent 60%)}
a{color:var(--red2);text-decoration:none}a:hover{text-decoration:underline}
code,.mono,td,dd,.big,.kpi b,.stats b,svg text{font-family:"JetBrains Mono",ui-monospace,"Cascadia Code",Consolas,monospace;font-variant-numeric:tabular-nums}
code{font-size:12.5px;background:var(--card2);border:1px solid var(--line);border-radius:5px;padding:1px 6px}
.top{position:sticky;top:0;z-index:5;background:rgba(9,9,11,.82);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
.top .in{max-width:1240px;margin:0 auto;padding:12px 28px;display:flex;align-items:center;gap:18px}
.brand{font-weight:800;letter-spacing:.14em;font-size:12.5px;white-space:nowrap}.brand i{font-style:normal;color:var(--red)}
.top nav{display:flex;gap:4px;overflow-x:auto;scrollbar-width:none}.top nav a{color:var(--mut);font-size:12.5px;padding:5px 10px;border-radius:99px;white-space:nowrap}
.top nav a:hover{color:var(--fg);background:var(--card2);text-decoration:none}
.wrap{position:relative;max-width:1240px;margin:0 auto;padding:0 28px 80px}
.hero{padding:64px 0 36px;border-bottom:1px solid var(--line)}
.eyebrow{display:inline-flex;align-items:center;gap:8px;color:var(--red2);font-size:12px;font-weight:700;letter-spacing:.16em;text-transform:uppercase}
.eyebrow:before{content:"";width:8px;height:8px;border-radius:50%;background:var(--red);box-shadow:0 0 0 4px var(--redbg)}
h1{font-size:clamp(30px,4.4vw,50px);line-height:1.08;margin:16px 0 14px;letter-spacing:-.025em;max-width:900px}
h1 em{font-style:normal;color:var(--red)}
.sub1{color:var(--mut);font-size:17px;max-width:780px;margin:0}
.who{display:flex;flex-wrap:wrap;gap:8px 26px;margin:26px 0 0;color:var(--mut);font-size:13px}.who b{color:var(--fg);font-weight:600}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;background:var(--line);border:1px solid var(--line);border-radius:16px;overflow:hidden;margin:34px 0 0}
.kpi{background:var(--card);padding:20px 22px}.kpi b{display:block;font-size:30px;font-weight:700;color:var(--fg);letter-spacing:-.02em}
.kpi b small{font-size:15px;color:var(--dim);font-weight:500}.kpi:first-child b{color:var(--red2)}.kpi span{color:var(--mut);font-size:12.5px}
.flow{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin:22px 0 0;counter-reset:st}
.flow div{position:relative;background:var(--bg2);border:1px solid var(--line);border-radius:12px;padding:12px 14px;font-size:12.5px;color:var(--mut)}
.flow div b{display:block;color:var(--fg);font-size:13.5px;margin-bottom:2px}
.flow div:before{counter-increment:st;content:counter(st,decimal-leading-zero);position:absolute;top:10px;right:12px;font:600 11px ui-monospace,monospace;color:var(--red)}
.flow div:last-child{border-color:rgba(229,56,59,.45);background:linear-gradient(180deg,var(--redbg),var(--bg2))}
section{padding:56px 0 8px;scroll-margin-top:60px}
.sh{display:flex;align-items:baseline;gap:14px}.num{font:700 13px ui-monospace,monospace;color:var(--red);border:1px solid rgba(229,56,59,.4);border-radius:6px;padding:2px 7px}
h2{font-size:24px;letter-spacing:-.015em;margin:0}.lead{color:var(--mut);max-width:820px;margin:10px 0 22px}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px;display:flex;flex-direction:column;transition:border-color .2s}
.card:hover{border-color:var(--line2)}.card.refuse{border-color:rgba(229,56,59,.35);background:linear-gradient(180deg,rgba(229,56,59,.07),var(--card) 45%)}
.tag{align-self:flex-start;font:700 10.5px ui-monospace,monospace;letter-spacing:.08em;text-transform:uppercase;color:var(--fg);border:1px solid var(--line2);border-radius:99px;padding:3px 9px}
.tag-r{color:var(--red2);border-color:rgba(229,56,59,.5);background:var(--redbg)}
.lbl{font-weight:600;font-size:14px;margin:12px 0 4px;min-height:44px}.big{font-size:36px;font-weight:700;letter-spacing:-.03em}
.noq{color:var(--red);font-size:26px;letter-spacing:.06em;padding:6px 0 4px}
dl.kv{display:grid;grid-template-columns:auto 1fr;gap:3px 12px;margin:10px 0 0;font-size:12.5px}dl.kv dt{color:var(--dim)}dl.kv dd{margin:0;text-align:right}
.sub{margin:14px 0 6px;font-size:10.5px;letter-spacing:.12em;text-transform:uppercase;color:var(--dim);font-weight:700}
.chips{display:flex;flex-wrap:wrap;gap:5px}.chip{font-size:11.5px;color:var(--mut);background:var(--bg2);border:1px solid var(--line);border-radius:7px;padding:2px 7px}.chip b{color:var(--fg);font-weight:600}
ul{margin:0;padding-left:16px;font-size:12px;color:var(--mut)}li{margin:1px 0}
.panel{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:6px 4px}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px}
th{font:700 10.5px Inter,system-ui,sans-serif;letter-spacing:.1em;text-transform:uppercase;color:var(--dim);text-align:left;padding:12px 14px;border-bottom:1px solid var(--line2)}
td{padding:11px 14px;border-bottom:1px solid var(--line)}tbody tr:last-child td{border-bottom:0}td:first-child{font-family:Inter,system-ui,sans-serif}
tr.hl td{background:var(--redbg)}tr.hl td:first-child{box-shadow:inset 3px 0 0 var(--red)}tr.warn td{color:var(--mut)}
.dot{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:9px;vertical-align:-1px}
.pill{font:700 11px ui-monospace,monospace;border-radius:99px;padding:3px 9px}.pill.ok{color:var(--fg);background:var(--card2);border:1px solid var(--line2)}.pill.bad{color:#fff;background:var(--red)}
.two{display:grid;grid-template-columns:1.1fr .9fr;gap:18px;align-items:start}
.chart{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px 16px 10px}
svg{max-width:100%;height:auto;display:block}svg text{fill:var(--dim);font-size:11px}svg .axl{fill:var(--mut);font-family:Inter,system-ui,sans-serif;font-size:11.5px}
svg .ax{stroke:var(--line2)}svg .gl{stroke:var(--line)}svg .ideal{stroke:var(--dim);stroke-dasharray:5 5}svg .tgt{fill:var(--mut)}
svg.bar{margin:8px 0 2px}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;margin:10px 4px 2px;font-size:12.5px;color:var(--mut)}
.callout{margin:16px 0 0;padding:14px 18px;border:1px solid var(--line);border-left:3px solid var(--red);border-radius:10px;background:var(--bg2);color:var(--mut);font-size:13.5px}
.callout b{color:var(--fg)}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:14px}
.stats div{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px}.stats b{display:block;font-size:24px;letter-spacing:-.02em}.stats span{color:var(--mut);font-size:12.5px}
.stats div:last-child b{color:var(--red2)}
.mut{color:var(--mut)}
footer{margin-top:64px;padding-top:24px;border-top:1px solid var(--line);display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px;color:var(--dim);font-size:12.5px}
@media(max-width:1000px){.grid,.kpis,.stats{grid-template-columns:repeat(2,1fr)}.two{grid-template-columns:1fr}.flow{grid-template-columns:repeat(2,1fr)}}
@media(max-width:560px){.grid,.kpis,.stats,.flow{grid-template-columns:1fr}.wrap,.top .in{padding-left:16px;padding-right:16px}.top nav{display:none}}
@media print{.top{position:static}body:before{display:none}section{break-inside:avoid}}
"""


def write_html(rep, lat, path, rob=None):
    cov = rep["coverage"]
    c90 = cov["C_normalised_mondrian"]["0.1"]
    rows = "".join(
        f"<tr{' class=hl' if n.startswith('C') else ''}><td><span class='dot' style='background:var({METHOD_VAR[n]})'></span>{escape(METHOD_LABEL[n])}</td>"
        + "".join(f"<td>{_f(r[a]['overall'])}</td>" for a in ("0.2", "0.1", "0.05"))
        + f"<td>{_f(r['0.1']['by_bucket']['illiquid'])}</td><td>{_f(r['0.1']['by_bucket']['mid'])}</td><td>{_f(r['0.1']['by_bucket']['liquid'])}</td>"
        f"<td>{r['0.1']['avg_price_width']:.2f}</td></tr>" for n, r in cov.items())
    shift_rows = "".join(f"<tr><td>{r['illiquid_share']:.0%}</td>" + "".join(f"<td>{_f(r[k])}</td>" for k in METHOD_LABEL) + "</tr>"
                         for r in rep["shift"])
    ex_rows = "".join(_ex_row(e) for e in rep["exchangeability"])
    ab = "".join(f"<tr{' class=hl' if r['max_width'] == 4.0 else ''}><td>{r['max_width'] if r['max_width'] == 'none' else format(r['max_width'], 'g') + ' pts'}</td>"
                 f"<td>{_f(r['accept_rate'])}</td><td>{_f(r['coverage_on_accepted'])}</td><td>{_f(r['MAE_accepted'])}</td><td>{_f(r['MAE_abstained'])}</td></tr>"
                 for r in rep["abstain"])
    p, env = rep["point"], rep["env"]
    acc4 = next(r for r in rep["abstain"] if r["max_width"] == 4.0)
    worst = min(c90["by_bucket"].values())
    sh0, sh1 = rep["shift"][0], rep["shift"][-1]
    legend = "".join(f"<span><span class='dot' style='background:var({v})'></span>{escape(METHOD_LABEL[k])}</span>"
                     for k, v in METHOD_VAR.items())
    nav = "".join(f'<a href="#{sid}">{t}</a>' for sid, t in SECTIONS)
    flow = ("<div><b>Term sheet</b>rating, sector, maturity, coupon, liquidity, size</div>"
            "<div><b>Bond core</b>schedule, cash flows, accrued, curve-discounted legs</div>"
            "<div><b>Spread model</b>ridge on log z-spread + scale model</div>"
            "<div><b>Mondrian conformal</b>calibrated inside each liquidity bucket</div>"
            "<div><b>Price or abstain</b>interval in price space, or a reasoned refusal</div>")

    body = [
        _section(1, "valuations", "Sample valuations",
                 "Four bonds from the held-out set, including one the engine refuses on width and an out-of-distribution bond it "
                 "refuses on support. Bar: 90% interval · dot: point estimate · white tick: realised fair price (known only because "
                 "the data are synthetic). Drivers: the exact multiplicative effect of each feature on the median spread versus an "
                 "average training bond.",
                 f'<div class="grid">{"".join(_card(c) for c in rep["showcase"])}</div>'),
        _section(2, "coverage", "Coverage by method",
                 "Held-out test set. Every method looks calibrated on average; only the per-bucket view shows where a pooled method "
                 "fails, on the illiquid bonds this engine exists for.",
                 '<div class="panel scroll"><table><thead><tr><th>method</th><th>80%</th><th>90%</th><th>95%</th><th>illiquid @90</th>'
                 f'<th>mid @90</th><th>liquid @90</th><th>avg width (pts)</th></tr></thead><tbody>{rows}</tbody></table></div>'
                 f'<div class="callout">Plain conformal reports <b>{_f(cov["A_plain_split_conformal"]["0.1"]["overall"])}</b> overall but only '
                 f'<b>{_f(cov["A_plain_split_conformal"]["0.1"]["by_bucket"]["illiquid"])}</b> on illiquid bonds. Normalised Mondrian '
                 f'calibration keeps every bucket near 90% for {c90["avg_price_width"] - cov["A_plain_split_conformal"]["0.1"]["avg_price_width"]:+.2f} pts of average width.</div>'),
        _section(3, "shift", "Covariate shift: the book turns illiquid",
                 "The test book is resampled so that a growing share of it is illiquid (200 resamples per point). Mondrian "
                 "calibration guarantees coverage inside each bucket, so it must hold for any bucket mix; pooled methods drift "
                 "towards their illiquid-bucket coverage.",
                 f'<div class="two"><div class="chart">{_shift_svg(rep["shift"])}<div class="legend">{legend}</div></div>'
                 '<div><div class="panel scroll"><table><thead><tr><th>illiquid share</th><th>A</th><th>B</th><th>C (ours)</th></tr></thead>'
                 f'<tbody>{shift_rows}</tbody></table></div><div class="callout">From {sh0["illiquid_share"]:.0%} to {sh1["illiquid_share"]:.0%} illiquid: '
                 f'plain conformal falls <b>{_f(sh0["A_plain_split_conformal"])} → {_f(sh1["A_plain_split_conformal"])}</b>; '
                 f'ours holds <b>{_f(sh0["C_normalised_mondrian"])} → {_f(sh1["C_normalised_mondrian"])}</b>.</div></div></div>'),
        _section(4, "theorem", "Finite-sample guarantee, checked",
                 "Split-conformal theory: with n calibration scores exchangeable with the test score, expected coverage lies in "
                 "[1−α, 1−α+1/(n+1)]. Mean and scale are fitted on training data only, so the calibration and test scores are "
                 "exchangeable. Re-drawing the calibration/test split 400 times inside each bucket:",
                 '<div class="panel scroll"><table><thead><tr><th>bucket</th><th>n calibration</th><th>mean coverage ± 2 s.e.</th>'
                 f'<th>theory band</th><th>verdict</th></tr></thead><tbody>{ex_rows}</tbody></table></div>'),
        _section(5, "calibration", "Calibration curve",
                 "Method C, empirical against nominal coverage at 25 levels from 50% to 98%. One fitted model serves every level, "
                 "and the intervals are nested across α (tested).",
                 f'<div class="two"><div class="chart">{_curve_svg(rep["calibration_curve"])}</div>'
                 '<div class="callout">The dashed diagonal is perfect calibration. Deviations stay within sampling noise for a '
                 f'{env["split"][2]:,}-bond test set at every level, not only at the 90% the engine is tuned to report.</div></div>'),
        _section(6, "abstain", "Abstain gate: accuracy bought with refusals",
                 "The width policy is a risk-appetite knob, not a fitted parameter; the default 4-pt policy is highlighted. "
                 "Coverage on accepted bonds is empirical, not guaranteed, because abstaining on width conditions on the interval.",
                 '<div class="panel scroll"><table><thead><tr><th>max width</th><th>accept rate</th><th>coverage on accepted</th>'
                 f'<th>MAE accepted</th><th>MAE abstained</th></tr></thead><tbody>{ab}</tbody></table></div>'),
        _section(7, "robustness", "Generalisation across unseen markets",
                 "Every market has its own seed (curve, ratings, liquidity, noise) and size.", _robustness(rob)),
        _section(8, "runtime", "Latency & reproducibility",
                 "Timings are machine dependent and kept out of <code>report.json</code>, which is byte-identical across runs and "
                 "machines (floats rounded to 10 significant digits, LF line endings).",
                 f'<div class="stats"><div><b>{lat["single_us_p50"]:.0f} µs</b><span>single valuation, p50</span></div>'
                 f'<div><b>{lat["single_us_p99"]:.0f} µs</b><span>single valuation, p99</span></div>'
                 f'<div><b>{lat["batch_per_sec"]:,.0f}/s</b><span>batch throughput</span></div>'
                 f'<div><b>seed {env["seed"]}</b><span>numpy {env["numpy"]} · scipy {env["scipy"]}</span></div></div>'
                 '<div class="callout">Reproduce everything: <code>make test</code> · <code>make run</code> · '
                 '<code>make robustness</code> · value one bond with <code>make value</code>.</div>'),
    ]

    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><title>Illiquid Bond Valuation · Yubi Problem 2 · {escape(AUTHOR)}</title><style>{CSS}</style></head><body>
<header class="top"><div class="in"><div class="brand">YUBI <i>/</i> P2</div><nav>{nav}</nav></div></header>
<main class="wrap">
<div class="hero"><div class="eyebrow">Problem 2 · Illiquid Asset Valuation &amp; Uncertainty Calibration</div>
<h1>A price, a <em>provable</em> interval, or a reasoned refusal.</h1>
<p class="sub1">An engine for bonds that do not trade: it predicts a z-spread over a bootstrapped curve, calibrates a 90% interval
inside each liquidity bucket so the guarantee holds where it matters, and declines to quote when the evidence is thin.</p>
<div class="who"><span><b>{escape(AUTHOR)}</b></span><span>{escape(AFFILIATION)}</span><span><a href="{REPO}">{REPO.removeprefix("https://")}</a></span>
<span>seed {env['seed']} · {env['n_bonds']:,} synthetic bonds · train / cal / test {env['split'][0]:,} / {env['split'][1]:,} / {env['split'][2]:,} · settle {env['settle']}</span></div>
<div class="kpis"><div class="kpi"><b>{_f(c90['overall'])}</b><span>coverage at 90% nominal, test set</span></div>
<div class="kpi"><b>{_f(worst)}</b><span>worst liquidity bucket at 90%</span></div>
<div class="kpi"><b>{p['model_price_MAE']:.2f} <small>vs {p['baseline_rating_sector_MAE']:.2f}</small></b><span>price MAE (pts) vs rating×sector baseline</span></div>
<div class="kpi"><b>{acc4['MAE_accepted']:.2f} <small>vs {acc4['MAE_abstained']:.2f}</small></b><span>MAE priced vs refused · {acc4['accept_rate']:.0%} priced at 4-pt policy</span></div></div>
<div class="flow">{flow}</div></div>
{"".join(body)}
<footer><span>All figures come from a seeded synthetic market and say nothing about real Yubi data.</span>
<span>{escape(AUTHOR)} · {escape(AFFILIATION)}</span></footer>
</main></body></html>
"""
    path.write_text(html, encoding="utf-8", newline="\n")
