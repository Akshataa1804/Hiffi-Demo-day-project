"""Yella Beezy / MO3 deep dive: the edit. One function per scene, each keyed to an anchor phrase in the narration.

Loaded by templates/deep-dive/tools/build_deep.py <post-dir>; icons comes from the template tools.
"""
import json
from pathlib import Path

import icons as I

END_CARD_SECONDS = 5.0
TX = json.loads(Path(__file__).with_name("texas-map.json").read_text())
BEEZY = "beezy-2025-halftone.png"
BEEZY2 = "beezy-interview-halftone.png"
MO3 = "mo3-interview-halftone.png"


def texas(scale=0.82, pins=(), route=None, route_at=0.6, s=None, x=0, y=0, phones=None):
    w, h = TX["w"] * scale, TX["h"] * scale
    c = {k: (v[0] * scale, v[1] * scale) for k, v in TX["cities"].items()}
    svg = (f'<svg viewBox="0 0 {TX["w"]} {TX["h"]}" width="{w:.0f}" height="{h:.0f}">'
           '<defs><pattern id="dots" width="9" height="9" patternUnits="userSpaceOnUse"><circle cx="4.5" cy="4.5" r="2.6" fill="#151414"/></pattern></defs>'
           f'<path d="{TX["d"]}" fill="#3a3836"/><path d="{TX["d"]}" fill="url(#dots)" stroke="#151414" stroke-width="4"/></svg>')
    s.svg(svg, x, y, at=0.05, anim="fade")
    for name, label, at in pins:
        cx, cy = c[name]
        s.svg(f'<svg width="40" height="56" viewBox="0 0 40 56"><path d="M20 54 C20 54 2 30 2 19 A18 18 0 0 1 38 19 C38 30 20 54 20 54z" fill="#d71920" stroke="#efece6" stroke-width="3"/><circle cx="20" cy="19" r="7" fill="#efece6"/></svg>',
              int(x + cx - 20), int(y + cy - 54), at=at, anim="drop", z=8)
        s.tape(label, int(x + cx + 30), int(y + cy - 46), rot=-2, at=at, size=32)
    if route:
        a, b = c[route[0]], c[route[1]]
        mid = ((a[0] + b[0]) / 2 + 60, (a[1] + b[1]) / 2)
        s.string([(x + a[0], y + a[1]), (x + mid[0], y + mid[1]), (x + b[0], y + b[1])], at=route_at, dur=1.2, width=7)
    return c


def courtroom(s, judge_at=0.1, with_witness=True):
    s.svg(I.bench(760), 580, 300, at=0.05, anim="fade")
    s.fig(915, 190, 90, I.INK, at=judge_at, anim="in-down", robe=True)
    if with_witness:
        s.svg(f'<div style="width:220px;height:150px;background:#151414"></div>', 1440, 470, at=0.1, anim="fade")
        s.fig(1505, 360, 90, I.RED, at=0.2)
    s.crowd(380, 760, 14, 70, 14, [I.INK, I.GREY, I.INK, I.LIGHT], at=0.15, stagger=0.03)


def sc01(s):
    courtroom(s)
    s.kicker("The key witness", 120, 120, at=0.1)
    s.head("TOOK THE STAND", 120, 160, 96, at=0.2)


def sc02(s):
    s.doc("GRAND JURY TESTIMONY", 1080, 200, 560, 9, at=0.05, rot=4)
    s.line("And said the story he told<br>the grand jury was", 140, 380, at=0.1, size=48)
    s.stamp("MADE UP", 1150, 470, rot=-10, at="grand jury", size=110)


def sc03(s):
    s.svg(f'<div style="width:1500px;height:220px;background:#151414"></div>', 210, 690, at=0.05, anim="fade")
    s.crowd(260, 560, 12, 80, 40, [I.GREY, I.INK, I.LIGHT], at=0.1, stagger=0.04)
    s.kicker("Now a jury in Dallas has to decide", 140, 140, at=0.1)
    s.head("WHO'S TELLING<br>THE TRUTH?", 140, 190, 110, at="who's telling", anim="in-up")


def sc04(s):
    s.img(BEEZY, 1180, 120, 960, at=0.05)
    s.kicker("This is the story of", 120, 400, at=0.1, size=36)
    s.head("THE MO3<br>CASE", 120, 460, 170, at=0.15, anim="in-left")


def sc05(s):
    s.svg(I.road(1920, 560), 0, 520, at=0.0, anim="fade")
    s.svg(I.car(260), 820, 640, at=0.1, anim="in-up")
    s.svg(I.burst(150), 1080, 560, at=0.4, anim="pop", z=8)
    s.svg(I.burst(90), 760, 720, at=0.55, anim="pop", z=8)
    s.kicker("A deadly", 140, 140, at=0.05)
    s.head("HIGHWAY SHOOTING", 140, 190, 110, at=0.15)


def sc06(s):
    s.bills(960, 760, 9, at=0.05, spread=1300)
    s.head("$40,000", 260, 380, 200, at=0.15, anim="pop")
    s.head("?", 1460, 300, 280, at=0.7, anim="pop")
    s.kicker("A forty thousand dollar question", 270, 320, at=0.1)


def sc07(s):
    s.svg(I.courthouse(520), 1240, 300, at=0.05, anim="in-up")
    s.kicker("A trial that could put a Dallas rap star", 120, 330, at=0.05)
    s.head("AWAY FOR<br>LIFE", 120, 380, 170, at="away for life", anim="in-left")


def sc08(s):
    s.cal("LOOKING BACK", "2018", "", 1180, 260, at=0.1, rot=-4)
    s.svg(I.clock(220, "h8"), 1540, 180, at=0.3)
    s.kicker("To understand this case,", 140, 380, at=0.05)
    s.head("WE GO BACK", 140, 430, 130, at="go back")


def sc09(s):
    texas(0.86, pins=[("lewisville", "LEWISVILLE", 0.5)], s=s, x=980, y=130)
    s.kicker("2018", 120, 300, at=0.05)
    s.head("SAM RAYBURN<br>TOLLWAY", 120, 350, 110, at="sam rayburn", anim="in-left")
    s.line("Lewisville, Texas", 125, 610, at="lewisville", size=40)


def sc10(s):
    s.img(BEEZY2, 1150, 150, 920, at=0.05)
    s.svg(I.car(380, I.INK), 300, 640, at=0.1, anim="in-left")
    for i, (bx, by) in enumerate([(380, 600), (520, 660), (610, 590)]):
        s.svg(I.burst(70), bx, by, at=0.5 + i * 0.15, anim="pop", z=8)
    s.stamp("SURVIVED", 1220, 820, rot=-6, at=max(0.6, s.t("he survived") - 0.6), size=90)
    s.kicker("Yella Beezy was", 120, 160, at=0.05)
    s.head("SHOT MULTIPLE<br>TIMES", 120, 210, 112, at="shot", anim="in-left")


def sc11(s):
    s.img(BEEZY2, 1150, 150, 920, at=0.0, anim="fade")
    s.line("Inside his car.", 140, 300, at=0.05, size=56)
    s.stamp("SURVIVED", 1220, 820, rot=-6, at=max(0.6, s.t("he survived") - 0.6), size=90)


def sc12(s):
    s.cal("NOV · 2020", "11", "", 1220, 260, at=0.05, rot=-3)
    s.svg(I.clock(200, "h12"), 1580, 200, at=0.2)
    s.kicker("Two years later", 140, 380, at=0.05)
    s.head("NOV. 11, 2020", 140, 430, 130, at="november")


def sc13(s):
    s.img(MO3, 1130, 150, 930, at=0.05)
    s.kicker("Dallas rapper", 140, 380, at=0.05, size=36)
    s.head("MO3", 140, 430, 230, at=0.12, anim="in-left")


def sc14(s):
    s.svg(I.road(1920, 600), 0, 480, at=0.0, anim="fade")
    s.svg('<div class="shield">I-35E</div>', 230, 520, at=0.1, anim="pop")
    s.svg(I.car(200, I.GREY), 900, 900, at=0.1, anim="in-up")
    s.add('<div class="abs move" data-x="0" data-y="-300" data-dur="2" data-at="0.3" style="left:900px;top:900px">' + I.car(200, I.GREY) + '</div>')
    s.string([(1000, 1080), (980, 900), (1010, 700), (985, 520)], at=0.4, dur=1.6, width=8)
    s.kicker("Chased on", 140, 140, at=0.05)
    s.head("INTERSTATE 35E", 140, 190, 110, at="interstate")


def sc15(s):
    s.img(MO3, 1130, 150, 930, at=0.0, anim="fade")
    s.line("He didn't survive.", 140, 470, at=0.05, size=64, light=True)
    s.add('<div class="abs fade" data-at="0.1" style="left:1130px;top:0;width:800px;height:1080px;background:rgba(21,20,20,0.45)"></div>')


def sc16(s):
    s.cal("DEC · 2020", "ARREST", "", 160, 330, at=0.05, rot=-3, num_size=62)
    s.pola(I.figure(I.LIGHT, False, 170), "KEWON WHITE", 1180, 230, 280, 300, at=0.5, rot=4)
    s.tape("ALLEGED GUNMAN", 1100, 700, rot=-3, at="alleged", size=36, red=True)
    s.line("Police arrested<br><span class=\"r\">the alleged gunman</span>", 160, 640, at=0.2, size=48)


def sc17(s):
    s.svg(I.clock(260, "h17"), 1400, 200, at=0.1)
    s.doc("CASE FILE", 300, 330, 480, 6, at=0.05, rot=-4)
    s.line("For years, that looked like<br><span class=\"r\">the whole story.</span>", 900, 640, at=0.2, size=48)


def sc18(s):
    s.cal("MAR · 2025", "20", "DALLAS POLICE", 1160, 240, at=0.05, rot=4)
    s.kicker("Then, in March 2025", 140, 330, at=0.05)
    s.head("ARRESTED", 140, 380, 150, at=0.3, anim="in-left")


def sc19(s):
    s.img(BEEZY, 1100, 110, 980, at=0.05)
    s.kicker("Yella Beezy, real name", 140, 370, at=0.05, size=34)
    s.head("MARKIES<br>CONWAY", 140, 420, 140, at="markies", anim="in-left")


def sc20(s):
    s.doc("INDICTMENT", 700, 170, 520, 9, at=0.05, rot=-2)
    s.kicker("The charge", 140, 160, at=0.05)
    s.stamp("CAPITAL MURDER", 560, 520, rot=-9, at="capital", size=96)


def sc21(s):
    s.crowd(1180, 540, 3, 130, 30, [I.INK], at=0.05, tie=True)
    s.kicker("Prosecutors allege", 140, 260, at=0.05)
    s.head("MURDER<br>FOR HIRE", 140, 310, 150, at=0.15, anim="in-left")
    s.stamp("ALLEGED", 230, 680, rot=-7, at=0.6, size=70)


def sc22(s):
    s.pola(f'<img src="assets/img/{BEEZY2}" alt="">', "2018 · BEEZY SHOT", 360, 260, 300, 320, at=0.05, rot=-5, pid="p22a")
    s.pola(f'<img src="assets/img/{MO3}" alt="">', "2020 · MO3 KILLED", 1260, 260, 300, 320, at=0.3, rot=4, pid="p22b")
    s.string([(520, 270), (960, 380), (1410, 270)], at=0.6, dur=0.8)
    s.tape("REVENGE?", 820, 450, rot=-3, at="revenge", size=48, red=True)
    s.kicker("Prosecutors' theory", 140, 120, at=0.05)


def sc23(s):
    s.bills(1300, 520, 8, at=0.05, spread=600)
    s.kicker("And that Beezy", 140, 330, at=0.05)
    s.head("PAID FOR<br>THE HIT", 140, 380, 150, at=0.15, anim="in-left")
    s.stamp("ALLEGED", 1200, 760, rot=-6, at=0.6, size=80)


def sc24(s):
    s.svg(I.scales(560, "beam24", "PLEA", "DENIAL", seq="-6,4,0", at=0.5), 1180, 300, at=0.05, anim="fade")
    s.tape("PLEADED NOT GUILTY", 140, 340, rot=-2, at=0.1, size=56)
    s.line("Beezy denies any involvement.", 150, 470, at="denies", size=44)


def sc25(s):
    courtroom(s, with_witness=False)
    s.kicker("Trial 1", 120, 120, at=0.05)
    s.head("THE ALLEGED GUNMAN", 120, 160, 90, at=0.15)
    s.tape("KEWON WHITE", 1330, 460, rot=3, at=0.6, size=40, red=True)


def sc26(s):
    s.add(f'<div class="abs fade" data-at="0.05" style="left:1100px;top:200px">{I.door(320)}</div>')
    s.svg(I.clock(200, "h26"), 1500, 200, at=0.3)
    s.cal("SEP · 2026", "~3", "HOURS", 300, 300, at=0.05, rot=-3)
    s.kicker("Jury deliberations", 680, 360, at=0.2, tape=True)


def sc27(s):
    s.doc("STATE v. KEWON WHITE", 260, 210, 560, 8, at=0.05, rot=-3)
    s.stamp("GUILTY", 330, 520, rot=-10, at="guilty", size=110)
    s.kicker("Verdict", 1050, 360, at=0.1)
    s.head("CAPITAL<br>MURDER", 1050, 410, 130, at="capital", anim="in-right")


def sc28(s):
    s.svg(I.bars(1920, 1080), 0, 0, at=0.05, anim="in-down", z=4)
    s.fig(900, 640, 140, I.GREY, at=0.0, anim="fade")
    s.tape("LIFE WITHOUT PAROLE", 600, 470, rot=-3, at="life", size=64, red=True)


def sc29(s):
    s.doc("NOTICE OF APPEAL", 760, 200, 480, 8, at=0.05, rot=3)
    s.stamp("APPEALING", 640, 560, rot=-7, at="appealing", size=92)


def sc30(s):
    s.svg(I.road(1920, 520), 0, 560, at=0.0, anim="fade")
    s.svg(I.courthouse(420), 750, 240, at=0.1, anim="in-up")
    s.kicker("Trial 2", 120, 120, at=0.05)
    s.head("BEEZY'S TURN", 120, 160, 120, at=0.15)


def sc31(s):
    s.doc("PHONE RECORDS", 300, 200, 560, 9, at=0.05, rot=-3, hl=(2, 5))
    s.svg(I.magnifier(300), 640, 420, at=0.3, anim="in-right", z=8)
    s.kicker("Prosecutors leaned on", 1060, 380, at=0.05)
    s.head("PHONE<br>RECORDS", 1060, 430, 130, at="phone records", anim="in-right")


def sc32(s):
    s.svg(f'<div style="width:240px;height:170px;background:#151414"></div>', 1140, 520, at=0.05, anim="fade")
    s.fig(1205, 380, 110, I.INK, at=0.1, tie=True)
    s.tape("FBI AGENT", 1110, 300, rot=-3, at="fbi", size=46, red=True)
    s.kicker("Testimony", 140, 330, at=0.05)
    s.head("ON THE STAND", 140, 380, 120, at=0.3)


def sc33(s):
    c = texas(0.95, pins=[("dallas", "DALLAS", 0.1), ("houston", "HOUSTON", 0.4)], route=("dallas", "houston"), route_at=0.6, s=s, x=900, y=70)
    a, b = c["dallas"], c["houston"]
    s.add(f'<div class="abs move" data-x="{b[0]-a[0]:.0f}" data-y="{b[1]-a[1]:.0f}" data-dur="1.6" data-at="0.7" style="left:{900+a[0]-60:.0f}px;top:{70+a[1]-40:.0f}px;z-index:9">{I.phone(50, I.RED)}</div>')
    s.add(f'<div class="abs move" data-x="{b[0]-a[0]:.0f}" data-y="{b[1]-a[1]:.0f}" data-dur="1.6" data-at="0.8" style="left:{900+a[0]+10:.0f}px;top:{70+a[1]-40:.0f}px;z-index:9">{I.phone(50, I.INK)}</div>')
    s.kicker("Beezy's and White's phones", 140, 330, at=0.05)
    s.head("TRAVELED<br>TOGETHER", 140, 380, 130, at="traveled", anim="in-left")


def sc34(s):
    s.cal("OCT 31 – NOV 1", "2020", "HOUSTON TRIP", 1160, 260, at=0.05, rot=3)
    s.kicker("Days before", 140, 380, at=0.05)
    s.head("THE SHOOTING", 140, 430, 130, at=0.2)


def sc35(s):
    s.cal("NOV · 2020", "20", "", 1240, 260, at=0.05, rot=-4)
    s.head("9 DAYS", 140, 330, 190, at="nine days", anim="pop")
    s.kicker("After the killing", 150, 300, at="after")


def sc36(s):
    s.bills(1500, 560, 10, at=0.05, spread=480)
    s.kicker("Beezy withdrew", 140, 330, at=0.05)
    s.head("$40,000", 140, 380, 190, at="$40,000", anim="pop")
    s.tape("IN CASH", 150, 600, rot=-3, at="cash", size=50, red=True)


def sc37(s):
    s.crowd(1340, 560, 3, 130, 30, [I.INK], at=0.05, tie=True)
    s.svg(I.magnifier(220), 1560, 260, at=0.4, anim="pop")
    s.kicker("But on", 140, 330, at=0.05)
    s.head("CROSS-<br>EXAMINATION", 140, 380, 112, at=0.15, anim="in-left")


def sc38(s):
    s.pola(f'<img src="assets/img/{BEEZY}" alt="">', "BEEZY", 300, 300, 300, 320, at=0.05, rot=-4)
    s.pola(I.figure(I.LIGHT, False, 200), "WHITE", 1320, 300, 300, 320, at=0.2, rot=4)
    s.string([(450, 470), (1470, 470)], at=0.3, dur=0.6, width=6)
    s.add('<div class="abs pop" data-at="0.9" style="left:905px;top:355px;z-index:9;font-family:Archivo Black;font-size:150px;color:#d71920">✕</div>')
    s.head("NO DIRECT COMMUNICATION", 230, 110, 92, at="no direct")


def sc39(s):
    s.pola(f'<img src="assets/img/{BEEZY}" alt="">', "BEEZY", 180, 340, 260, 280, at=0.05, rot=-4)
    s.pola(I.figure(I.LIGHT, False, 180), "CO-DEFENDANT", 820, 300, 280, 300, at=0.3, rot=2)
    s.pola(I.figure(I.LIGHT, False, 180), "WHITE", 1480, 340, 260, 280, at=0.5, rot=4)
    s.string([(310, 500), (960, 470), (1610, 500)], at=0.6, dur=0.9)
    s.kicker("Prosecutors allege it went through", 180, 150, at=0.05)
    s.stamp("ALLEGED", 760, 780, rot=-5, at=1.2, size=70)


def sc40(s):
    s.svg(I.tower(220), 300, 380, at=0.05, anim="in-up")
    for i, r in enumerate([160, 280, 400]):
        s.add(f'<div class="abs pop" data-at="{0.3 + i*0.15:.2f}" style="left:{410-r}px;top:{450-r}px;width:{2*r}px;height:{2*r}px;border-radius:50%;border:5px dashed #d71920"></div>')
    s.kicker("Tower records show", 960, 330, at=0.05)
    s.head("ZONES,", 960, 380, 130, at="zones", anim="in-right")
    s.head("NOT EXACT<br>LOCATIONS", 960, 530, 100, at="not exact", anim="in-right")


def sc41(s):
    s.head("THE TWIST", 520, 380, 210, at=0.1, anim="pop", light=True)
    s.svg(I.burst(120, I.RED), 1500, 300, at=0.4, anim="pop")


def sc42(s):
    s.pola(I.figure(I.LIGHT, False, 220), "THEODORE THOMAS", 1180, 180, 360, 420, at=0.05, rot=3)
    s.kicker("Beezy's childhood friend", 140, 330, at=0.3)
    s.head("THEODORE<br>THOMAS", 140, 380, 140, at=0.1, anim="in-left")


def sc43(s):
    s.pola(I.figure(I.LIGHT, False, 220), "THEODORE THOMAS", 1180, 180, 360, 420, at=0.0, rot=3, anim="fade")
    s.tape("A.K.A. JOSE BODEGA", 140, 360, rot=-2, at=0.05, size=60)
    s.stamp("IMMUNITY", 260, 560, rot=-7, at=0.7, size=96)


def sc44(s):
    s.cal("FEB · 2025", "GRAND", "JURY", 220, 280, at=0.05, rot=-3, num_size=70)
    s.doc("GRAND JURY TESTIMONY", 1000, 180, 600, 9, at=0.2, rot=3)
    s.kicker("He told a grand jury", 600, 760, at=0.3, tape=True, size=34)


def sc45(s):
    s.doc("GRAND JURY TESTIMONY", 260, 160, 640, 10, at=0.0, rot=-2, anim="fade", hl=(2, 6))
    s.tape("“BEEZY WANTED MO3 DEAD”", 1000, 330, rot=-2, at="wanted", size=44, red=True)
    s.tape("“A $40,000 PAYMENT”", 1000, 470, rot=2, at="and that a", size=44)


def sc46(s):
    s.doc("GRAND JURY TESTIMONY", 640, 150, 640, 10, at=0.0, anim="fade", rot=-1)
    s.add('<div class="abs wipe" data-at="0.2" data-len="0.3" style="left:640px;top:520px;width:660px;height:14px;background:#d71920;z-index:7;transform:rotate(-8deg)"></div>')
    s.kicker("Now he says", 120, 140, at=0.05)
    s.stamp("I MADE IT UP", 520, 430, rot=-8, at="i made", size=130)


def sc47(s):
    s.fig(860, 480, 170, I.GREY, at=0.05)
    s.tape("FEDERAL CHARGES", 360, 300, rot=-4, at="federal", size=46)
    s.tape("LIFE SENTENCE?", 1160, 420, rot=3, at="life sentence", size=46, red=True)
    s.kicker("His side says he was facing", 140, 130, at=0.0)


def sc48(s):
    s.crowd(1150, 520, 3, 140, 40, [I.INK], at=0.05, tie=True)
    s.kicker("Prosecutors say", 140, 330, at=0.05)
    s.head("HE'S PROTECTING<br>HIS FRIEND", 140, 380, 110, at="protecting", anim="in-left")


def sc49(s):
    courtroom(s, with_witness=False)
    s.tape("CREDIBILITY ONLY", 1300, 170, rot=3, at="credibility", size=44, red=True)
    s.tape("NOT PROOF OF GUILT", 1300, 260, rot=-2, at="not as proof", size=44)
    s.kicker("The judge told jurors", 120, 120, at=0.05)


def sc50(s):
    s.svg(I.magnifier(380), 1320, 260, at=0.1, anim="in-right")
    s.kicker("So where does that", 140, 330, at=0.05)
    s.head("LEAVE THE<br>CASE?", 140, 380, 150, at=0.2, anim="in-left")


def sc51(s):
    s.svg(I.scales(760, "beam51", "PHONE RECORDS", "RECANTED WITNESS", seq="-9", at=0.6), 580, 220, at=0.05, anim="fade")
    s.kicker("One side", 140, 140, at=0.05)


def sc52(s):
    s.svg(I.scales(760, "beam52", "PHONE RECORDS", "RECANTED WITNESS", seq="-9,7,0", at=0.1), 580, 220, at=0.0, anim="fade")
    s.kicker("The other side", 1500, 140, at=0.05)


def sc53(s):
    s.cal("TRIAL LENGTH", "2–3", "WEEKS", 1180, 260, at=0.05, rot=4)
    s.kicker("The trial is expected to run", 140, 380, at=0.05)
    s.head("2–3 WEEKS", 140, 430, 150, at="two to three", anim="in-left")


def sc54(s):
    s.img(BEEZY, 1100, 110, 980, at=0.0)
    s.svg(I.bars(860, 1080, 6), 1060, 0, at=0.4, anim="in-down", z=6)
    s.kicker("If convicted", 140, 380, at=0.05, size=36)
    s.head("UP TO<br>LIFE", 140, 430, 170, at="up to life", anim="in-left")


def sc55(s):
    s.svg(I.road(1920, 520), 0, 560, at=0.0, anim="fade")
    s.svg(I.courthouse(380), 770, 270, at=0.05, anim="fade")
    s.head("WHO DO YOU<br>BELIEVE?", 120, 140, 110, at=0.1, anim="in-left")
    for i in range(3):
        s.svg(I.bubble(480, 2), 1340, 110 + i * 150, at=s.t("drop your") + i * 0.25, anim="in-right")
    s.tape("DROP YOUR THOUGHTS IN THE COMMENTS", 120, 420, rot=-2, at="drop your", size=40, red=True)


def sc56(s):
    s.head("DROP YOUR<br>THOUGHTS", 140, 300, 140, at=0.05, anim="in-left", light=True)
    for i in range(3):
        s.svg(I.bubble(560, 2), 1150, 300 + i * 170, at=0.3 + i * 0.25, anim="in-right")
    s.line("in the comments", 150, 600, at=0.3, size=44, light=True)


def end_card(s):
    s.add('<div class="abs card pop" data-at="0.1" data-rot="-3" style="left:220px;top:300px;width:620px;padding:60px 50px 50px;text-align:center">'
          '<div style="display:flex;align-items:center;justify-content:center;gap:22px"><img src="assets/img/hiffi-logo.png" style="height:110px" alt="">'
          '<div style="font-family:Archivo Black;font-size:96px;color:#d71920">HIFFI</div></div>'
          '<div style="margin:34px auto 0;background:#d71920;color:#efece6;font-family:Archivo Black;font-size:44px;padding:14px 30px;display:inline-block">SUBSCRIBE</div>'
          '<div style="margin-top:22px;font-family:Inter;font-weight:700;font-size:32px;color:#6f6c69">More deep dives, right here.</div></div>')
    for i, label in enumerate(["WATCH NEXT", "MORE DEEP DIVES"]):
        s.add(f'<div class="abs in-right" data-at="{0.4 + i*0.2:.2f}" style="left:1080px;top:{250 + i*300}px;width:620px;height:250px;border:3px solid #6f6c69;background:rgba(239,236,230,0.04);display:flex;align-items:center;justify-content:center;font-family:Oswald;font-weight:700;font-size:34px;letter-spacing:0.18em;color:#a9a6a1">{label}</div>')


SCENES = [
    {"anchor": 0, "bg": "grey", "build": sc01},
    {"anchor": "and said the story", "bg": "grey", "build": sc02},
    {"anchor": "now a jury in dallas", "bg": "graph", "build": sc03},
    {"anchor": "this is the story", "bg": "split-red", "build": sc04},
    {"anchor": "a deadly highway", "bg": "grey", "build": sc05},
    {"anchor": "a $40,000 question", "bg": "graph", "build": sc06},
    {"anchor": "and a trial that could", "bg": "grey", "build": sc07},
    {"anchor": "to understand this case", "bg": "graph", "build": sc08},
    {"anchor": "on the sam rayburn", "bg": "grey", "build": sc09},
    {"anchor": "yella beezy was shot", "bg": "split-red", "build": sc10},
        {"anchor": "two years later", "bg": "graph", "build": sc12},
    {"anchor": "dallas rapper", "bg": "split-red", "build": sc13},
    {"anchor": "was chased on interstate", "bg": "grey", "build": sc14},
    {"anchor": "he didn't survive", "bg": "black", "build": sc15},
    {"anchor": "in december", "bg": "grey", "build": sc16},
    {"anchor": "for years that looked", "bg": "graph", "build": sc17},
    {"anchor": "then in march", "bg": "grey", "build": sc18},
    {"anchor": "real name", "bg": "split-red", "build": sc19},
    {"anchor": "the charge", "bg": "black", "build": sc20},
    {"anchor": "prosecutors allege it was", "bg": "grey", "build": sc21},
    {"anchor": "revenge for the", "bg": "black", "build": sc22},
    {"anchor": "and that beezy paid", "bg": "graph", "build": sc23},
    {"anchor": "beezy pleaded not guilty", "bg": "grey", "build": sc24},
    {"anchor": "the alleged gunman went", "bg": "grey", "build": sc25},
    {"anchor": "in september", "bg": "black", "build": sc26},
    {"anchor": "a jury found", "bg": "grey", "build": sc27},
    {"anchor": "the judge sentenced", "bg": "grey", "build": sc28},
    {"anchor": "he's now appealing", "bg": "graph", "build": sc29},
    {"anchor": "then came beezy's turn", "bg": "grey", "build": sc30},
    {"anchor": "prosecutors leaned", "bg": "graph", "build": sc31},
    {"anchor": "an fbi agent", "bg": "grey", "build": sc32},
    {"anchor": "phones traveled together", "bg": "grey", "build": sc33},
    {"anchor": "days before the shooting", "bg": "graph", "build": sc34},
    {"anchor": "and that nine days", "bg": "grey", "build": sc35},
    {"anchor": "beezy withdrew", "bg": "graph", "build": sc36},
    {"anchor": "but on cross", "bg": "grey", "build": sc37},
    {"anchor": "he found no direct", "bg": "black", "build": sc38},
    {"anchor": "prosecutors allege it went", "bg": "black", "build": sc39},
    {"anchor": "and tower records", "bg": "grey", "build": sc40},
    {"anchor": "then came the twist", "bg": "black", "build": sc41},
    {"anchor": "theodore thomas", "bg": "grey", "build": sc42},
    {"anchor": "known as jose", "bg": "grey", "build": sc43},
    {"anchor": "in february", "bg": "graph", "build": sc44},
    {"anchor": "that beezy wanted", "bg": "black", "build": sc45},
    {"anchor": "now he says", "bg": "grey", "build": sc46},
    {"anchor": "federal charges", "bg": "graph", "build": sc47},
    {"anchor": "prosecutors say he's", "bg": "grey", "build": sc48},
    {"anchor": "the judge told jurors", "bg": "grey", "build": sc49},
    {"anchor": "so where does", "bg": "graph", "build": sc50},
    {"anchor": "phone records on one", "bg": "grey", "build": sc51},
    {"anchor": "a witness who took", "bg": "grey", "build": sc52},
    {"anchor": "the trial is expected", "bg": "graph", "build": sc53},
    {"anchor": "if convicted", "bg": "split-black", "build": sc54},
    {"anchor": "who do you believe", "bg": "grey", "build": sc55},
    ]
