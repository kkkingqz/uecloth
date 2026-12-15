"""Self-contained comparison of load distribution at the same body pose."""
import sys,csv
from pathlib import Path
root=Path(sys.argv[1])
def cases(name):
    with (root/name).open() as f:return list(csv.DictReader(f))
rows=cases('panel-summary.csv')
names=dict(None_='Без веса кофты',Full='Вся кофта',Sleeves='Только рукава',Bodice='Только лиф',
           EvenSleeves='Вес рукавов равномерно',EvenBodice='Вес лифа равномерно')
names['None']=names.pop('None_')
print("""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>TRP · Вес рукавов и лифа</title><style>
body{max-width:1060px;margin:32px auto;padding:0 16px;background:#12222a;color:#eef4f6;font:16px/1.5 system-ui}
h1,h2{line-height:1.15}p{max-width:80ch;color:#c3d2d8}summary{cursor:pointer;font-size:21px;font-weight:bold;padding:14px 0}
section{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:10px 12px;border-bottom:1px solid #304651;white-space:nowrap}
th{color:#bad3df;font-size:14px}th:first-child,td:first-child{text-align:left}tr:hover{background:#1b3441}
.bar{min-width:180px;width:34%}div{height:13px;background:#334754;position:relative}
i,b,em{height:100%;position:absolute;left:0;background:#62c6bb}b{background:#f3ba69}em{width:3px;background:#ff7389}
strong{color:#f3ba69}span{color:#ff7389}
</style><h1>Вес рукавов и лифа</h1>
<p>На шаге 90 обе фигуры стоят в одной позе, вес достиг заданного значения. Ниже показаны опускание шва за набор веса и наибольшее превышение допустимой длины у горловины до коррекции. В каждой паре равномерный вариант сохраняет ту же суммарную нагрузку.</p>
<p>Полная ширина полосы соответствует пяти секундам покоя. Бирюзовый участок длится до первой зарегистрированной ошибки, <strong>жёлтый</strong> показывает оставшееся время расчёта после неё. <span>Красная отметка</span> обозначает остановку решателя. Если ошибка возникла ещё при наборе веса, вся полоса жёлтая.</p>""")
for body in 'AC':
    print(f'<details open><summary>Anny {body}</summary><section><table><tr><th>Нагрузка</th><th>Шов, мм</th><th>Горловина</th><th>Выдержка, 0–5 с</th><th>Секунды</th></tr>')
    keep={r['mode']:r for r in rows if r['body']==body}
    for key in ['None','Sleeves','EvenSleeves','Bodice','EvenBodice','Full']:
        r=keep[key]
        n=int(r['hold_steps'])
        first=max(int(r['first_problem'])-91,0) if r['first_problem'] else n
        plot=f'<i style="width:{n/3:.3f}%"></i>'
        if first<n:plot+=f'<b style="left:{first/3:.3f}%;width:{(n-first)/3:.3f}%"></b>'
        if r['failed']:plot+=f'<em style="left:{n/3:.3f}%"></em>'
        print(f"""<tr><td>{names[key]}</td><td>{float(r['drop90_mm']):.2f}</td>
<td>{float(r['neck90_pct']):.1f} %</td><td class="bar"><div title="{n} из 300 шагов">{plot}</div></td>
<td>{n/60:.2f}</td></tr>""")
    print('</table></section></details>')
print("""<p>В число ошибок входят проколы, самопересечения одежды, новые пары самопересечений кожи и превышение пределов после коррекции. Учитывается первая ошибка, даже если в дальнейшем она исчезла. По одному запуску на вариант.</p></html>""")
