"""Offline 240 Hz contact timelines with a separate frame-sampled control."""
import csv,sys
from pathlib import Path
from collections import defaultdict
root=Path(sys.argv[1])
timeline=defaultdict(list)
for r in csv.DictReader((root/'substeps.csv').open()):
    timeline[r['case']].append(r)
records=list(csv.DictReader((root/'cadence.csv').open()))
print("""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>TRP · Частота коррекции</title>
<style>
body{background:#10232c;color:#ebf4f2;max-width:1060px;margin:3em auto;padding:0 16px;font:16px/1.5 system-ui}
p{color:#bfd0d6;max-width:82ch}h1{line-height:1.08}details{border-top:1px solid #34505a;padding:.8em 0}
summary{font-size:1.2em;cursor:pointer}section{overflow-x:auto}svg{display:block;width:100%;min-width:755px}
text{font-size:14px;fill:#dbe6ea}span{white-space:nowrap;margin-right:1.5em}aside{background:#10232c;position:sticky;top:0;padding:14px 0}
</style><h1>Ограничение растяжения · 240 подшагов в секунду</h1>
<p>От начала набора веса до остановки расчёта. Вертикальная линия отмечает полный вес на шаге 90. Цифры справа показывают максимум превышения у горловины перед коррекцией на шаге 80 и число принятых подшагов с проколами за всю запись.</p>
<aside><span style="color:#63cbbb">■ Нет пересечения с кожей</span><span style="color:#ffaf49">■ Есть прокол</span><span style="color:#ff718c">× Остановка</span></aside>""")
for title,load in [('Вес всей кофты','Full'),('Вес лифа','Bodice')]:
    print(f'<details open><summary>{title}</summary><section><svg viewBox="0 0 1000 400">')
    def pos(tick):return 183+(tick-60)*5.1
    for t in range(60,181,10):
        x=pos(t)
        print(f'<text x="{x}" y="25" text-anchor="middle">{t}</text><path d="M{x} 38V385" stroke="#38515d"/>')
    print('<text x="10" y="25">Режим</text><text x="820" y="25">Горловина</text><text x="928" y="25">Проколы</text>')
    for i,r in enumerate(row for row in records if row['load']==load):
        y=58+i*41+int(i>=4)*21
        rate=int(r['corrections'])
        control=int(r['solver_calls'])==1
        name='Контроль' if control else ('1 коррекция' if rate==1 else f'{rate} коррекции')
        x=pos(int(r['last'])+int(r['failed_phase'] or 4)/4)
        count='—' if control else r['cross_substeps']
        color='#8195a1' if control else '#63cbbb'
        print(f"""<text x="10" y="{y+5}">{r['body']} · {name}</text>
        <path d="M183 {y}H{x}" stroke="{color}" stroke-width="14"/>
        <text x="835" y="{y+5}">{float(r['neck80_pct']):.1f} %</text><text x="950" y="{y+5}">{count}</text>""")
        for entry in timeline[r['case']]:
            if not int(entry['body_cross'] or 0):continue
            t=int(entry['frame'])-1+int(entry['phase'])/4
            print(f"""<rect x="{pos(t)-1.275}" y="{y-9}" width="1.5" height="18" fill="#ffaf49"><title>Кадр {entry['frame']} · подшаг {entry['phase']} · пар {entry['body_cross']}</title></rect>""")
        print(f'<path d="M{x-4} {y-9}l8 18m0 -18l-8 18" stroke="#ff718c" stroke-width="3"/>')
    print(f'<path d="M{pos(90)} 35V385" stroke="white" stroke-dasharray="5 3"/></svg></section></details>')
print('<p>Серый контроль из прошлой серии записывался раз за кадр. Внутренние подшаги в нём не измерялись. Цвет остальных полос относится только к пересечениям кофты с кожей. Самопересечения кожи и ткани учтены отдельно в отчёте.</p></html>')
