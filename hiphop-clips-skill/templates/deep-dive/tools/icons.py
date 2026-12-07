RED = "#d71920"
INK = "#151414"
GREY = "#6f6c69"
LIGHT = "#a9a6a1"
PAPER = "#efece6"


def figure(color=GREY, tie=False, w=90, robe=False):
    h = w * 1.55
    tie_svg = f'<path d="M{w*0.5} {w*0.82} l{-w*0.07} {w*0.12} l{w*0.07} {w*0.36} l{w*0.07} {-w*0.36}z" fill="{RED}"/>' if tie else ""
    collar = f'<path d="M{w*0.36} {w*0.8} L{w*0.5} {w*0.95} L{w*0.64} {w*0.8}" fill="none" stroke="{PAPER}" stroke-width="{w*0.05}"/>' if tie else ""
    robe_svg = f'<rect x="{w*0.44}" y="{w*0.8}" width="{w*0.12}" height="{w*0.6}" fill="{PAPER}" opacity="0.85"/>' if robe else ""
    return (f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">'
            f'<circle cx="{w/2}" cy="{w*0.3}" r="{w*0.24}" fill="{color}"/>'
            f'<path d="M{w*0.08} {h} Q{w*0.08} {w*0.72} {w/2} {w*0.72} Q{w*0.92} {w*0.72} {w*0.92} {h}z" fill="{color}"/>'
            f'{collar}{tie_svg}{robe_svg}</svg>')


def courthouse(w=360, color=INK):
    h = w * 0.78
    cols = "".join(f'<rect x="{w*0.14 + i*w*0.155}" y="{h*0.38}" width="{w*0.08}" height="{h*0.42}" fill="{color}"/>' for i in range(5))
    return (f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">'
            f'<path d="M{w*0.04} {h*0.3} L{w/2} {h*0.04} L{w*0.96} {h*0.3}z" fill="{color}"/>'
            f'<rect x="{w*0.06}" y="{h*0.3}" width="{w*0.88}" height="{h*0.06}" fill="{color}"/>{cols}'
            f'<rect x="{w*0.04}" y="{h*0.82}" width="{w*0.92}" height="{h*0.07}" fill="{color}"/>'
            f'<rect x="0" y="{h*0.91}" width="{w}" height="{h*0.07}" fill="{color}"/></svg>')


def scales(w=520, beam_id="beam", left="", right="", seq="0", at=0.4):
    h = w * 0.62
    pan = lambda cx, label, side: (
        f'<g class="pan-{side}"><line x1="{cx}" y1="{h*0.2}" x2="{cx - w*0.11}" y2="{h*0.56}" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="{cx}" y1="{h*0.2}" x2="{cx + w*0.11}" y2="{h*0.56}" stroke="{INK}" stroke-width="3"/>'
        f'<path d="M{cx - w*0.14} {h*0.56} Q{cx} {h*0.72} {cx + w*0.14} {h*0.56}z" fill="{INK}"/>'
        f'<text x="{cx}" y="{h*0.82}" text-anchor="middle" font-family="Oswald" font-weight="700" font-size="{max(32, w*0.045)}" fill="{RED}" letter-spacing="2">{label}</text></g>')
    return (f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" overflow="visible">'
            f'<rect x="{w*0.485}" y="{h*0.14}" width="{w*0.03}" height="{h*0.74}" fill="{INK}"/>'
            f'<rect x="{w*0.36}" y="{h*0.88}" width="{w*0.28}" height="{h*0.06}" rx="4" fill="{INK}"/>'
            f'<g id="{beam_id}" class="tilt" data-seq="{seq}" data-at="{at}" data-svgo="{w/2} {h*0.18}"><rect x="{w*0.14}" y="{h*0.16}" width="{w*0.72}" height="{h*0.04}" fill="{INK}"/>'
            f'{pan(w*0.16, left, "l")}{pan(w*0.84, right, "r")}</g>'
            f'<circle cx="{w/2}" cy="{h*0.13}" r="{w*0.025}" fill="{INK}"/></svg>')


def clock(w=220, hand_id="hand", deg=720):
    ticks = "".join(f'<line x1="{w/2}" y1="{w*0.1}" x2="{w/2}" y2="{w*0.16}" stroke="{INK}" stroke-width="5" transform="rotate({i*30} {w/2} {w/2})"/>' for i in range(12))
    return (f'<svg viewBox="0 0 {w} {w}" width="{w}" height="{w}"><circle cx="{w/2}" cy="{w/2}" r="{w*0.46}" fill="{PAPER}" stroke="{INK}" stroke-width="{w*0.04}"/>{ticks}'
            f'<line x1="{w/2}" y1="{w/2}" x2="{w/2}" y2="{w*0.3}" stroke="{INK}" stroke-width="7" stroke-linecap="round"/>'
            f'<g id="{hand_id}" class="spin" data-svgo="{w/2} {w/2}" data-deg="{deg}"><line x1="{w/2}" y1="{w/2}" x2="{w/2}" y2="{w*0.16}" stroke="{RED}" stroke-width="4" stroke-linecap="round"/></g>'
            f'<circle cx="{w/2}" cy="{w/2}" r="{w*0.035}" fill="{INK}"/></svg>')


def magnifier(w=260):
    return (f'<svg viewBox="0 0 {w} {w}" width="{w}" height="{w}"><circle cx="{w*0.4}" cy="{w*0.4}" r="{w*0.3}" fill="rgba(255,255,255,0.18)" stroke="{INK}" stroke-width="{w*0.06}"/>'
            f'<line x1="{w*0.62}" y1="{w*0.62}" x2="{w*0.92}" y2="{w*0.92}" stroke="{INK}" stroke-width="{w*0.1}" stroke-linecap="round"/></svg>')


def phone(w=90, color=INK):
    h = w * 1.7
    return (f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect x="2" y="2" width="{w-4}" height="{h-4}" rx="{w*0.16}" fill="{color}"/>'
            f'<rect x="{w*0.12}" y="{h*0.1}" width="{w*0.76}" height="{h*0.72}" rx="4" fill="{PAPER}"/>'
            f'<circle cx="{w/2}" cy="{h*0.9}" r="{w*0.06}" fill="{PAPER}"/></svg>')


def tower(w=200):
    h = w * 1.5
    return (f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><path d="M{w/2} {h*0.2} L{w*0.22} {h} M{w/2} {h*0.2} L{w*0.78} {h} M{w*0.33} {h*0.6} L{w*0.67} {h*0.6} M{w*0.28} {h*0.8} L{w*0.72} {h*0.8} M{w*0.38} {h*0.42} L{w*0.62} {h*0.42}" stroke="{INK}" stroke-width="{w*0.04}" fill="none"/>'
            f'<circle cx="{w/2}" cy="{h*0.17}" r="{w*0.06}" fill="{RED}"/></svg>')


def cash(w=200):
    h = w * 0.46
    return (f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect x="1" y="1" width="{w-2}" height="{h-2}" rx="4" fill="#cfd8c4" stroke="#7d8a73" stroke-width="3"/>'
            f'<rect x="{w*0.07}" y="{h*0.14}" width="{w*0.86}" height="{h*0.72}" fill="none" stroke="#9aa78f" stroke-width="2"/>'
            f'<circle cx="{w/2}" cy="{h/2}" r="{h*0.28}" fill="#b6c3a8"/>'
            f'<text x="{w/2}" y="{h*0.62}" text-anchor="middle" font-family="Archivo Black" font-size="{h*0.36}" fill="{INK}">$</text></svg>')


def car(w=220, color=INK):
    h = w * 0.45
    return (f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><path d="M{w*0.04} {h*0.72} L{w*0.04} {h*0.5} Q{w*0.06} {h*0.38} {w*0.2} {h*0.36} L{w*0.32} {h*0.1} Q{w*0.36} {h*0.04} {w*0.44} {h*0.04} L{w*0.68} {h*0.04} Q{w*0.74} {h*0.04} {w*0.78} {h*0.12} L{w*0.88} {h*0.36} Q{w*0.97} {h*0.4} {w*0.97} {h*0.52} L{w*0.97} {h*0.72}z" fill="{color}"/>'
            f'<circle cx="{w*0.25}" cy="{h*0.76}" r="{h*0.17}" fill="{color}" stroke="{PAPER}" stroke-width="4"/><circle cx="{w*0.76}" cy="{h*0.76}" r="{h*0.17}" fill="{color}" stroke="{PAPER}" stroke-width="4"/>'
            f'<path d="M{w*0.37} {h*0.14} L{w*0.31} {h*0.34} L{w*0.54} {h*0.34} L{w*0.54} {h*0.14}z M{w*0.58} {h*0.14} L{w*0.58} {h*0.34} L{w*0.82} {h*0.34} L{w*0.74} {h*0.14}z" fill="{PAPER}" opacity="0.8"/></svg>')


def burst(w=120, color=RED):
    import math
    pts = []
    for i in range(16):
        r = w / 2 if i % 2 == 0 else w * 0.2
        a = math.pi * 2 * i / 16
        pts.append(f"{w/2 + r*math.cos(a):.1f},{w/2 + r*math.sin(a):.1f}")
    return f'<svg viewBox="0 0 {w} {w}" width="{w}" height="{w}"><polygon points="{" ".join(pts)}" fill="{color}"/><circle cx="{w/2}" cy="{w/2}" r="{w*0.1}" fill="{PAPER}"/></svg>'


def handcuffs(w=260):
    h = w * 0.5
    return (f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><circle cx="{w*0.22}" cy="{h*0.52}" r="{h*0.34}" fill="none" stroke="{INK}" stroke-width="{h*0.12}"/>'
            f'<circle cx="{w*0.78}" cy="{h*0.52}" r="{h*0.34}" fill="none" stroke="{INK}" stroke-width="{h*0.12}"/>'
            f'<path d="M{w*0.4} {h*0.4} q{w*0.05} {-h*0.14} {w*0.1} 0 q{w*0.05} {h*0.14} {w*0.1} 0" fill="none" stroke="{INK}" stroke-width="{h*0.08}"/></svg>')


def bars(w=1920, h=1080, n=11, color=INK):
    gap = w / n
    rods = "".join(f'<rect x="{i*gap + gap*0.42:.0f}" y="0" width="{gap*0.16:.0f}" height="{h}" fill="{color}"/>' for i in range(n))
    return f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">{rods}<rect x="0" y="{h*0.12}" width="{w}" height="22" fill="{color}"/><rect x="0" y="{h*0.86}" width="{w}" height="22" fill="{color}"/></svg>'


def road(w=1920, h=600, line_id="road-line"):
    return (f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><path d="M{w*0.47} 0 L{w*0.53} 0 L{w} {h} L0 {h}z" fill="{INK}"/>'
            f'<path id="{line_id}" d="M{w/2} {h} L{w/2} 0" stroke="{PAPER}" stroke-width="10" stroke-dasharray="40 34" fill="none"/></svg>')


def bench(w=820):
    h = w * 0.36
    return (f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect x="0" y="{h*0.3}" width="{w}" height="{h*0.7}" fill="{INK}"/>'
            f'<rect x="{w*0.03}" y="{h*0.4}" width="{w*0.94}" height="{h*0.04}" fill="{GREY}"/>'
            f'<circle cx="{w/2}" cy="{h*0.66}" r="{h*0.2}" fill="none" stroke="{PAPER}" stroke-width="5"/>'
            f'<circle cx="{w/2}" cy="{h*0.66}" r="{h*0.1}" fill="{RED}"/></svg>')


def door(w=300, label="JURY ROOM"):
    h = w * 1.6
    return (f'<svg viewBox="0 0 {w} {h+40}" width="{w}" height="{h+40}"><text x="{w/2}" y="30" text-anchor="middle" font-family="Oswald" font-weight="700" font-size="32" fill="{PAPER}" letter-spacing="3">{label}</text>'
            f'<rect x="0" y="40" width="{w}" height="{h}" fill="{PAPER}"/><rect x="{w*0.06}" y="{40 + w*0.06}" width="{w*0.88}" height="{h - w*0.06}" fill="{INK}"/>'
            f'<circle cx="{w*0.8}" cy="{40 + h*0.55}" r="{w*0.03}" fill="{PAPER}"/></svg>')


def bubble(w=520, lines=2):
    h = 60 + lines * 34
    rows = "".join(f'<rect x="90" y="{34 + i*34}" width="{w - 140 - i*90}" height="16" rx="8" fill="{LIGHT}"/>' for i in range(lines))
    return (f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect x="0" y="0" width="{w}" height="{h}" rx="14" fill="{PAPER}"/>'
            f'<circle cx="46" cy="{h/2}" r="22" fill="{RED}"/>{rows}</svg>')
