"""Offline visual comparison and portable review archive with checksums."""
from panel import c,axes,dump,here,sys,json,csv,Path
from PIL import Image,ImageDraw,ImageFont
import zipfile,base64,hashlib,shutil
def review(v,m):
    d=c.fresh('Anny_25_twenty_figures_review_Linux')
    print(d,flush=True)
    bundle=d/'Anny-8.1'
    bundle.mkdir()
    (d/'sources.txt').write_text(str(v)+'\n'+str(m))
    rows=list(csv.DictReader((m/'measures_cm.csv').open()))
    names=json.loads((here/'profiles.json').read_text())
    assets={}
    for row in rows:
        k=row['id']
        a=assets[k]=dict(name=names[k]['description'],cm=[float(row[n]) for n in axes])
        for view in ['front','side','back']:
            f=v/f'{k}_{view}.png'
            with Image.open(f) as im:
                assert im.size==(640,1030)
                im.verify()
            a[view]='data:image/png;base64,'+base64.b64encode(f.read_bytes()).decode()
    template=(here/'compare.html').read_text()
    (bundle/'compare.html').write_text(template.replace('__DATA__',json.dumps(assets,ensure_ascii=False)))
    for f in ['measures_cm.csv','pairs.csv']:shutil.copyfile(m/f,bundle/f)
    def font(s,b=False):return ImageFont.truetype('DejaVuSans'+('-Bold' if b else '')+'.ttf',s)
    dark='#142f44';teal='#056e69';muted='#405e71'
    def sheet(name,items,title,view):
        W,H=320,515
        canvas=Image.new('RGB',(W*5,792),'white')
        draw=ImageDraw.Draw(canvas)
        draw.rectangle([0,0,W*5,88],dark)
        draw.text((20,10),'TRP    /    8.1     ·     '+title,font=font(29,True),fill='white')
        draw.text((22,51),'Anny, 25 лет     /     Один масштаб     /     Мерки в сантиметрах     /     Обхваты груди, талии и бёдер показаны по порядку',font=font(18),fill='#c4dfea')
        for j,k in enumerate(items):
            x=W*j
            with Image.open(v/f'{k}_{view}.png') as im:canvas.paste(im.resize((W,H),Image.Resampling.LANCZOS),(x,89))
            if j:draw.line((x,93,x,773),fill='#d6e2e3',width=2)
            a=assets[k]
            draw.text((x+15,625),k,font=font(29,True),fill=teal,anchor='lm')
            draw.text((x+56,626),'рост %.0f'%a['cm'][0],fill=dark,font=font(20,True),anchor='lm')
            def num(idx):return ('%.1f'%a['cm'][idx]).replace('.',',')
            draw.text((x+15,653),'  /  '.join(num(i) for i in (1,4,5)),fill=dark,font=font(21,True))
            draw.text((x+15,697),'Плечи  '+num(2)+'    Верх руки  '+num(3),fill=muted,font=font(16))
            caption='Длина руки  '+num(6)+'   Длина ноги  '+num(7)
            assert font(15).getlength(caption)<W-25
            draw.text((x+15,731),caption,fill=muted,font=font(15))
        canvas.save(bundle/f'{name}.png')
    for args in [('01_control','ABCDE','Исходные фигуры','front'),('02_chest','AGHIJ','Грудь и ширина плеч','front'),
        ('03_arms','AKLMN','Обхват руки и талии','front'),('04_length','AOPQR','Бёдра, рост и длина конечностей','front'),
        ('05_mixed','ADFST','Разные пропорции тела','front'),('06_side','AGHST','Обхват груди и рост в профиль','side')]:
        sheet(*args)
    (bundle/'README.txt').write_text(f"""TRP   /   Этап 8.1   /   Linux x86-64
{d.name}

Распакуйте архив. В каталоге с этим файлом выполните
sha256sum -c SHA256SUMS

Откройте compare.html в браузере. Сеть не требуется. Выберите две фигуры, ракурс и по желанию наложение. Ползунок меняет прозрачность второй фигуры. У всех моделей одинаковые масштаб, положение стоп по высоте и поза покоя.

Проверьте G и H относительно A, затем сравните S и T. У них близкий обхват груди и разный рост. G–R созданы для сравнения отдельных мерок. В листах PNG показаны все 20 фигур. В CSV длины приведены в сантиметрах, max_other_mm в миллиметрах. Визуальный купальник не участвует в примерке. Это подготовка фигур до расчёта одежды.
""")
    files=sorted(bundle.iterdir())
    (bundle/'SHA256SUMS').write_text(''.join(f'{c.sha(f)}  {f.name}\n' for f in files))
    z=d/'Anny-8.1-Linux.zip'
    with zipfile.ZipFile(z,'x',compression=zipfile.ZIP_DEFLATED) as target:
        for f in sorted(bundle.iterdir()):target.write(f,f.relative_to(d))
    with zipfile.ZipFile(z) as target:
        assert target.testzip() is None
        for f in bundle.iterdir():assert hashlib.sha256(target.read(str(f.relative_to(d)))).hexdigest()==c.sha(f)
    (d/'archive.sha256').write_text(c.sha(z)+'  '+z.name+'\n')
if __name__=='__main__':review(*map(Path,sys.argv[1:]))
