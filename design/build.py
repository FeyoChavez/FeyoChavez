"""Draws every image of the profile README as a self-contained SVG.

GitHub shows README images without scripts or external files, so all the text is
converted to outlines and all the motion is CSS inside each SVG. Every drawing
rests on its finished state, so the still versions show the whole story.

    pip install fonttools brotli
    python design/build.py <portfolio folder>

The portfolio folder provides the two typefaces and the icon packages.
"""
import json
import subprocess
import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

PORTFOLIO = Path(sys.argv[1])
OUT = Path(__file__).resolve().parent.parent / "images"
OUT.mkdir(exist_ok=True)

INK, PAPER = "#171717", "#f5f5f4"
THEMES = {
    "light": {"ink": INK, "on": PAPER},
    "dark": {"ink": PAPER, "on": INK},
}
STILL = "*{animation:none!important}"


# ── Type ──────────────────────────────────────────────────────────────────────
class Face:
    def __init__(self, file):
        self.font = TTFont(file)
        self.glyphs, self.cmap = self.font.getGlyphSet(), self.font.getBestCmap()
        self.em = self.font["head"].unitsPerEm
        self.kern = self._kerning()

    def _kerning(self):
        """Pair adjustments from GPOS, enough for headlines."""
        pairs = {}
        if "GPOS" not in self.font:
            return pairs
        table = self.font["GPOS"].table
        wanted = {i for f in table.FeatureList.FeatureRecord if f.FeatureTag == "kern" for i in f.Feature.LookupListIndex}
        for index in wanted:
            for sub in table.LookupList.Lookup[index].SubTable:
                sub = getattr(sub, "ExtSubTable", sub)
                if sub.LookupType != 2:
                    continue
                first = sub.Coverage.glyphs
                if sub.Format == 1:
                    for left, group in zip(first, sub.PairSet):
                        for rec in group.PairValueRecord:
                            pairs.setdefault((left, rec.SecondGlyph), getattr(rec.Value1, "XAdvance", 0) or 0)
                else:
                    c1, c2 = sub.ClassDef1.classDefs, sub.ClassDef2.classDefs
                    for left in first:
                        row = sub.Class1Record[c1.get(left, 0)].Class2Record
                        for right in self.glyphs.keys():
                            value = row[c2.get(right, 0)].Value1
                            adv = getattr(value, "XAdvance", 0) or 0 if value else 0
                            if adv:
                                pairs.setdefault((left, right), adv)
        return pairs

    def layout(self, text):
        x, out, previous = 0, [], None
        for char in text:
            name = self.cmap[ord(char)]
            x += self.kern.get((previous, name), 0)
            out.append((char, name, x))
            x += self.glyphs[name].width
            previous = name
        return out, x

    def width(self, text, size):
        return self.layout(text)[1] * size / self.em

    def glyph(self, name, size, x, y):
        pen = SVGPathPen(self.glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
        k = size / self.em
        self.glyphs[name].draw(TransformPen(pen, (k, 0, 0, -k, x, y)))
        return pen.getCommands()

    def path(self, text, size, x, y, anchor="start"):
        glyphs, total = self.layout(text)
        k = size / self.em
        x -= {"start": 0, "middle": total * k / 2, "end": total * k}[anchor]
        return "".join(self.glyph(n, size, x + gx * k, y) for _, n, gx in glyphs)


display = Face(PORTFOLIO / "app/fonts/BebasNeue-Regular.ttf")
body = Face(PORTFOLIO / "app/fonts/Pally-Regular.woff2")


def text(value, size, x, y, fill, anchor="start", face=body, **attrs):
    extra = "".join(f' {k.rstrip("_").replace("_", "-")}="{v}"' for k, v in attrs.items())
    return f'<path fill="{fill}" d="{face.path(value, size, x, y, anchor)}"{extra}/>'


def title(value, size, x, y, fill, anchor="start", **attrs):
    return text(value, size, x, y, fill, anchor, display, **attrs)


# ── Icons ─────────────────────────────────────────────────────────────────────
SIMPLE = {
    "React": "siReact", "Next.js": "siNextdotjs", "TypeScript": "siTypescript", "Tailwind CSS": "siTailwindcss",
    "GSAP": "siGsap", "Python": "siPython", "FastAPI": "siFastapi", "Django": "siDjango", "Node.js": "siNodedotjs",
    "Laravel": "siLaravel", "PostgreSQL": "siPostgresql", "MySQL": "siMysql", "MongoDB": "siMongodb",
    "Supabase": "siSupabase", "Prisma": "siPrisma", "Claude": "siClaude", "LangChain": "siLangchain",
    "LangGraph": "siLanggraph", "n8n": "siN8n", "Vercel": "siVercel", "Stripe": "siStripe", "WhatsApp": "siWhatsapp",
}
REMIX = {
    "OpenAI": "RiOpenaiFill", "AWS": "RiAmazonFill", "Azure": "RiMicrosoftFill", "Power Automate": "RiFlowChart",
    "Copilot Studio": "RiRobot2Line", "LinkedIn": "RiLinkedinBoxFill", "Email": "RiMailFill", "Portfolio": "RiWindowFill",
    "Zustand": "RiBox3Line", "Recharts": "RiLineChartLine", "Auth.js": "RiShieldKeyholeLine",
}
script = """
const { createRequire } = require("module"); const { join } = require("path");
const load = createRequire(join(process.argv[1], "package.json"));
const simple = load("simple-icons"), remix = load("@remixicon/react");
const React = load("react"), { renderToStaticMarkup } = load("react-dom/server");
const [a, b] = JSON.parse(process.argv[2]), out = {};
for (const [k, v] of Object.entries(a)) out[k] = simple[v].path;
for (const [k, v] of Object.entries(b)) out[k] = [...renderToStaticMarkup(React.createElement(remix[v])).matchAll(/ d="([^"]+)"/g)].map((m) => m[1]).join("");
console.log(JSON.stringify(out));
"""
icons = json.loads(subprocess.run(["node", "-e", script, str(PORTFOLIO), json.dumps([SIMPLE, REMIX])], capture_output=True, text=True, check=True).stdout)


def icon(name, x, y, size, fill):
    return f'<path fill="{fill}" transform="translate({x:g} {y:g}) scale({size / 24:.4g})" d="{icons[name]}"/>'


def save(name, w, h, content, css="", still=True):
    """Writes the SVG. Animated ones get a "-still" twin, which the README serves
    to people who ask their system for less motion.

    GitHub rewrites every <source> condition that mentions the color scheme, so a
    themed image cannot also choose by motion: the headline, which plays once,
    carries its own rule instead."""
    versions = {name: css, f"{name}-still": css + STILL} if css and still else {name: css}
    for file, rules in versions.items():
        style = f"<style>{rules}</style>" if rules else ""
        (OUT / f"{file}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{style}{content}</svg>\n', encoding="utf-8")


# ── Headline: the portfolio's justified block, each letter rolls in once ──────
def headline():
    W, GAP = 846, 20
    lines, y, clips, index = [], 0, "", 0
    for i, line in enumerate(["PRODUCT ENGINEER", "FULL-STACK & AI"]):
        glyphs, total = display.layout(line)
        # Trim the side bearings so the ink itself touches both edges.
        first, last = glyphs[0], glyphs[-1]
        table = display.font["glyf"] if "glyf" in display.font else None
        left = table[first[1]].xMin if table else 0
        right = display.glyphs[last[1]].width - table[last[1]].xMax if table else 0
        k = W / (total - left - right)
        cap = 0.7 * display.em * k
        base = y + cap
        clips += f'<clipPath id="l{i}"><rect y="{y - 3:.1f}" width="{W}" height="{cap + 6:.1f}"/></clipPath>'
        row = ""
        for char, name, x in glyphs:
            if char == " ":
                continue
            row += f'<path style="animation-delay:{index * 32}ms" d="{display.glyph(name, k * display.em, (x - left) * k, base)}"/>'
            index += 1
        lines.append(f'<g clip-path="url(#l{i})">{row}</g>')
        y = base + GAP
    H = round(y - GAP + 2)
    css = "path{animation:in .9s cubic-bezier(.16,1,.3,1) backwards}@keyframes in{from{transform:translateY(190px)}}@media (prefers-reduced-motion:reduce){path{animation:none}}"
    for theme, c in THEMES.items():
        save(f"headline-{theme}", W, H, f'<defs>{clips}</defs><g fill="{c["ink"]}">{"".join(lines)}</g>', css, still=False)


# ── Links ─────────────────────────────────────────────────────────────────────
def links():
    for name in ["Portfolio", "LinkedIn", "Email"]:
        w = round(body.width(name, 15) + 47)
        for theme, c in THEMES.items():
            save(f"link-{name.lower()}-{theme}", w, 48, f'<rect width="{w}" height="44" fill="{c["ink"]}"/>{icon(name, 11, 13, 18, c["on"])}{text(name, 15, 35, 27, c["on"])}')


# ── Products: each strip plays the one moment the product exists for ─────────
W, H, AIR = 846, 300, 20


def strip(slug, name_lines, tools, bg, fg, muted, scene, css, delay):
    left = "".join(icon(t, 36 + i * 42, 34, 26, muted) for i, t in enumerate(tools))
    size, step = 118, 98
    names = "".join(title(line, size, 32, H - 34 - step * (len(name_lines) - 1 - i), fg) for i, line in enumerate(name_lines))
    timing = f".t{{animation-duration:10s;animation-delay:{delay}s;animation-iteration-count:infinite;animation-timing-function:cubic-bezier(.6,0,.2,1);transform-box:fill-box}}"
    # The air above keeps each caption closer to its own strip than to the next one.
    save(slug, W, H + AIR, f'<svg y="{AIR}" width="{W}" height="{H}"><rect width="{W}" height="{H}" fill="{bg}"/>{scene}{left}{names}</svg>', timing + css)


def strap():
    x, w = 500, 290
    rows = [("Paleta Vero Mango", "$5.00"), ("Pelón Pelo Rico", "$12.00"), ("Pulparindo", "$8.00")]
    items = "".join(
        f'<g class="t r{i}">{text(name, 17, x + 26, 46 + i * 34, INK)}{text(price, 17, x + w - 26, 46 + i * 34, INK, "end")}</g>'
        for i, (name, price) in enumerate(rows)
    )
    totals = "".join(title(v, 76, x + w - 26, 199 + i * 80, INK, "end") for i, v in enumerate(["$25", "$0", "$5", "$17", "$25"]))
    by = 220
    scene = f"""<defs><clipPath id="t"><rect x="{x}" y="140" width="{w}" height="64"/></clipPath></defs>
<rect x="{x}" width="{w}" height="{H}" fill="#fff"/>{items}
<path d="M{x + 26} 131H{x + w - 26}" stroke="#d6d3d1"/>
{text("Total", 17, x + 26, 196, "#57534e")}
<g clip-path="url(#t)"><g class="t tot">{totals}</g></g>
<g class="t btn"><rect x="{x + 26}" y="{by}" width="{w - 52}" height="52" fill="{INK}"/>
<g class="t pay">{text("Cobrar", 19, x + w / 2, by + 32, "#fff", "middle")}</g>
<g class="t paid">{text("Cobrado", 19, x + w / 2 + 14, by + 32, "#fff", "middle")}<path class="t chk" pathLength="1" d="M{x + w / 2 - 44} {by + 26}l6 6 11-12" fill="none" stroke="#fff" stroke-width="2.6" stroke-dasharray="1"/></g></g>"""
    css = """.pay{opacity:0}.r0{animation-name:r0}.r1{animation-name:r1}.r2{animation-name:r2}.tot{animation-name:tot}.btn{animation-name:btn;transform-origin:center}.pay{animation-name:pay}.paid{animation-name:paid}.chk{animation-name:chk}
@keyframes r0{0%,20%{opacity:1;transform:none}23%,29%{opacity:0;transform:translateY(-8px)}33%,to{opacity:1;transform:none}}
@keyframes r1{0%,20%{opacity:1;transform:none}23%,38%{opacity:0;transform:translateY(-8px)}42%,to{opacity:1;transform:none}}
@keyframes r2{0%,20%{opacity:1;transform:none}23%,47%{opacity:0;transform:translateY(-8px)}51%,to{opacity:1;transform:none}}
@keyframes tot{0%,20%{transform:none}25%,29%{transform:translateY(-80px)}34%,38%{transform:translateY(-160px)}43%,47%{transform:translateY(-240px)}52%,to{transform:translateY(-320px)}}
@keyframes btn{0%,59%{transform:none}61%{transform:scale(.96)}64%,to{transform:none}}
@keyframes pay{0%,20%{opacity:0}23%,61%{opacity:1}62%,to{opacity:0}}
@keyframes paid{0%,20%{opacity:1}23%,61%{opacity:0}62%,to{opacity:1}}
@keyframes chk{0%,20%{stroke-dashoffset:0}21%,62%{stroke-dashoffset:1}67%,to{stroke-dashoffset:0}}"""
    strip("strap-erp", ["STRAP", "ERP"], ["Next.js", "TypeScript", "Prisma", "PostgreSQL"], "#e7e5e4", INK, "#78716c", scene, css, 0)


def restgym():
    x, w, cx = 500, 290, 645
    green, deep = "#059669", "#036b4b"
    scene = f"""<g class="t card"><rect x="{x}" y="30" width="{w}" height="300" rx="22" fill="#fff"/>
<circle cx="{cx}" cy="88" r="32" fill="{green}" fill-opacity=".14"/>
<g transform="rotate(-90 {cx} 88)"><circle class="t ring" pathLength="1" cx="{cx}" cy="88" r="32" fill="none" stroke="{green}" stroke-width="5" stroke-dasharray="1"/></g>
<path class="t tick" pathLength="1" d="M{cx - 13} 89l9 9 17-19" fill="none" stroke="{deep}" stroke-width="5" stroke-dasharray="1"/>
{title("KARLA LEAL", 46, cx, 170, "#0f172a", "middle")}
{text("Mensualidad, faltan 20 días", 15, cx, 194, "#64748b", "middle")}
<g class="t ok">{text("Acceso permitido", 21, cx, 230, deep, "middle")}</g>
<rect x="{x + 40}" y="256" width="{w - 80}" height="6" rx="3" fill="#e2e8f0"/><rect class="t bar" x="{x + 40}" y="256" width="{w - 80}" height="6" rx="3" fill="{green}"/></g>"""
    css = """.bar{transform:scaleX(.35)}.card{animation-name:card}.ring{animation-name:ring}.tick{animation-name:tick}.ok{animation-name:ok}.bar{animation-name:bar;animation-timing-function:linear;transform-origin:left}
@keyframes card{0%,18%{transform:none}23%,27%{transform:translateY(320px)}34%,to{transform:none}}
@keyframes ring{0%,23%{stroke-dashoffset:0}24%,34%{stroke-dashoffset:1}42%,to{stroke-dashoffset:0}}
@keyframes tick{0%,23%{stroke-dashoffset:0}24%,41%{stroke-dashoffset:1}46%,to{stroke-dashoffset:0}}
@keyframes ok{0%,23%{opacity:1;transform:none}24%,43%{opacity:0;transform:translateY(8px)}48%,to{opacity:1;transform:none}}
@keyframes bar{0%{transform:scaleX(.35)}18%,23%{transform:scaleX(0)}24%,48%{transform:scaleX(1)}to{transform:scaleX(.35)}}"""
    strip("restgym", ["REST", "GYM"], ["Next.js", "TypeScript", "Prisma", "Supabase"], green, "#fff", "#d3f7e9", scene, css, 1.4)


def ventanilla():
    x, tile, pitch = 520, 696, 98
    numbers = "".join(
        f'<g class="t n{i}">{title(n, 116, x, 142 + i * pitch, "#fff")}</g>' for i, n in enumerate(["042", "041", "040", "039"])
    )
    cx = tile + (W - tile) / 2
    bell = f"""<g class="t bell"><path fill="#fff" d="M{cx - 40} 172a40 40 0 0 1 80 0z"/><circle cx="{cx}" cy="125" r="7" fill="#fff"/></g><rect x="{cx - 50}" y="180" width="100" height="10" fill="#fff"/>
<g fill="none" stroke="#fff" stroke-width="5"><path class="t wave" d="M{cx - 40} 108l-11-11M{cx} 102V86M{cx + 40} 108l11-11"/></g>"""
    scene = f"""<defs><clipPath id="v"><rect x="{x - 6}" y="50" width="{tile - x}" height="{H - 50}"/></clipPath></defs>
{text("Listos para recoger", 17, x, 38, "#c7c9ff")}
<g clip-path="url(#v)"><g class="t col">{numbers}</g></g>
<rect x="{tile}" width="{W - tile}" height="{H}" fill="#2b41ea"/>{bell}"""
    css = f""".n1,.n2,.n3{{opacity:.3}}.wave{{opacity:0}}.col{{animation-name:col}}.n0{{animation-name:n0}}.n1{{animation-name:n1}}.bell{{animation-name:bell;transform-origin:50% 100%}}.wave{{animation-name:wave;transform-origin:50% 100%}}
@keyframes col{{0%,14%{{transform:none}}21%,38%{{transform:translateY(-{pitch}px)}}45%,to{{transform:none}}}}
@keyframes n0{{0%,14%{{opacity:1}}20%,38%{{opacity:0}}44%,to{{opacity:1}}}}
@keyframes n1{{0%,14%{{opacity:.3}}21%,38%{{opacity:1}}45%,to{{opacity:.3}}}}
@keyframes bell{{0%,43%{{transform:none}}45%{{transform:rotate(-7deg)}}47.5%{{transform:rotate(6deg)}}50%{{transform:rotate(-4deg)}}52.5%{{transform:rotate(2deg)}}55%,to{{transform:none}}}}
@keyframes wave{{0%,43%{{opacity:0;transform:scale(.8)}}46%,56%{{opacity:1;transform:none}}61%,to{{opacity:0;transform:none}}}}"""
    strip("la-ventanilla", ["LA", "VENTANILLA"], ["Next.js", "TypeScript", "Prisma", "PostgreSQL", "Stripe"], "#17174a", "#fff", "#8f92dc", scene, css, 2.6)


def leo():
    cx, paper, dim = 578, "#f5f5f4", "#a8a29e"
    bottle = f"""<g class="t bottle"><rect x="{cx - 21}" y="42" width="42" height="42" fill="url(#cap)"/><rect x="{cx - 13}" y="84" width="26" height="12" fill="#6b4a22"/>
<rect x="{cx - 56}" y="96" width="112" height="152" rx="12" fill="url(#amber)"/><rect x="{cx - 45}" y="107" width="12" height="130" rx="6" fill="#fff" fill-opacity=".28"/>
<rect x="{cx - 24}" y="150" width="62" height="58" fill="#120d08"/>{title("LEO", 34, cx + 7, 191, "#f3d9ae", "middle")}</g>"""
    vial = f"""<g class="t vial"><rect x="{cx - 11}" y="78" width="22" height="34" fill="url(#cap)"/><rect x="{cx - 17}" y="114" width="34" height="134" rx="7" fill="url(#amber)"/><rect x="{cx - 11}" y="122" width="5" height="116" rx="2.5" fill="#fff" fill-opacity=".34"/></g>"""
    bx, bw, bh, y0 = 672, 138, 44, 86
    names = ["Botella", "10 ml", "5 ml"]
    boxes = "".join(f'<rect x="{bx + .5}" y="{y0 + i * 54 + .5}" width="{bw - 1}" height="{bh - 1}" fill="none" stroke="#44403c"/>{text(n, 17, bx + bw / 2, y0 + i * 54 + 28, dim, "middle")}' for i, n in enumerate(names))
    inked = "".join(f'<g class="t o{i}">{text(n, 17, bx + bw / 2, y0 + i * 54 + 28, INK, "middle")}</g>' for i, n in enumerate(names[:2]))
    chat = f'<g class="t chat"><circle cx="{bx + bw - 22}" cy="44" r="22" fill="#25d366"/>{icon("WhatsApp", bx + bw - 35, 31, 26, "#fff")}</g><g class="t sent">{text("Pedido listo", 17, bx + bw - 56, 50, paper, "end")}</g>'
    scene = f"""<defs><linearGradient id="amber" x2="0" y2="1"><stop stop-color="#f6c579"/><stop offset=".45" stop-color="#d2842c"/><stop offset="1" stop-color="#7a3d0e"/></linearGradient>
<linearGradient id="cap"><stop stop-color="#5b4426"/><stop offset=".4" stop-color="#e2be85"/><stop offset="1" stop-color="#4a351b"/></linearGradient>
<radialGradient id="glow"><stop stop-color="#c77b2a" stop-opacity=".5"/><stop offset="1" stop-color="#c77b2a" stop-opacity="0"/></radialGradient></defs>
<circle cx="{cx}" cy="165" r="190" fill="url(#glow)"/><ellipse cx="{cx}" cy="252" rx="74" ry="7" fill="#000" fill-opacity=".55"/>
{bottle}{vial}{boxes}<rect class="t pick" x="{bx}" y="{y0}" width="{bw}" height="{bh}" fill="{paper}"/>{inked}{chat}"""
    css = """.bottle,.o0{opacity:0}.pick{transform:translateY(54px)}.bottle{animation-name:bottle;transform-origin:50% 100%}.vial{animation-name:vial;transform-origin:50% 100%}.pick{animation-name:pick}.o0{animation-name:o0}.o1{animation-name:o1}.chat{animation-name:chat;transform-origin:center}.sent{animation-name:sent}
@keyframes pick{0%,14%{transform:translateY(54px)}19%,38%{transform:none}43%,to{transform:translateY(54px)}}
@keyframes o0{0%,16%{opacity:0}19%,38%{opacity:1}41%,to{opacity:0}}
@keyframes o1{0%,14%{opacity:1}17%,39%{opacity:0}42%,to{opacity:1}}
@keyframes bottle{0%,14%{opacity:0;transform:scale(.72)}19%,38%{opacity:1;transform:none}43%,to{opacity:0;transform:scale(.72)}}
@keyframes vial{0%,14%{opacity:1;transform:none}19%,38%{opacity:0;transform:scale(1.25)}43%,to{opacity:1;transform:none}}
@keyframes chat{0%,12%{opacity:1;transform:none}16%,58%{opacity:0;transform:scale(.4)}62%,to{opacity:1;transform:none}}
@keyframes sent{0%,12%{opacity:1;transform:none}15%,61%{opacity:0;transform:translateX(12px)}65%,to{opacity:1;transform:none}}"""
    strip("leo-parfumss", ["LEO", "PARFUMSS"], ["Next.js", "TypeScript", "Zustand", "Tailwind CSS"], "#0c0a09", paper, "#8a837c", scene, css, 3.8)


# ── Stack: one image, five per row on a desktop and two on a phone ───────────
STACK = [
    ["React", "Next.js", "TypeScript", "Tailwind CSS", "GSAP"],
    ["Python", "FastAPI", "Django", "Node.js", "Laravel"],
    ["PostgreSQL", "MySQL", "MongoDB", "Supabase", "Prisma"],
    ["OpenAI", "Claude", "LangChain", "LangGraph", "n8n"],
    ["AWS", "Azure", "Vercel", "Power Automate", "Copilot Studio"],
]


def stack():
    names, gap, h = sum(STACK, []), 6, 50
    for suffix, width, columns, size, inset in [("", 846, 5, 15, 43), ("-narrow", 308, 2, 14, 39)]:
        w = (width - gap * (columns - 1)) / columns
        rows = -(-len(names) // columns)
        # Same colors on both themes: GitHub cannot choose by width and theme at once.
        tiles = ""
        for i, name in enumerate(names):
            x, y = i % columns * (w + gap), i // columns * (h + gap)
            tiles += f'<rect x="{x + .5:g}" y="{y + .5}" width="{w - 1:g}" height="{h - 1}" fill="{INK}" stroke="#3a3a3d"/>'
            tiles += icon(name, x + inset - 31, y + 14, 22, PAPER) + text(name, size, x + inset, y + 30.5, PAPER)
        save(f"stack{suffix}", width, rows * (h + gap) - gap, tiles)


headline()
links()
strap()
restgym()
ventanilla()
leo()
stack()
files = list(OUT.glob("*.svg"))
print(len(files), "files,", sum(f.stat().st_size for f in files) // 1024, "KB")
