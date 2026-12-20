"""Sequential OpenRouter studies. The model selects only from enumerated trials."""
import argparse
import contextlib
import csv
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT/'Automation'), str(HERE.parent)]
import sessions
from baseline import MATRIX, UPDATE

BASE = ROOT/'Artifacts/BakedWardrobe'
M = BASE/MATRIX
PLAN = ROOT/'Tasks/VisualWardrobe/README.md'
REPORT = ROOT/'Docs/Reports/VisualWardrobe'
OPERATOR = """Ты ведёшь одну большую исследовательскую сессию TRP. Иди строго последовательно по подзадачам плана.
Результат каждого шага и текст твоего ответа автоматически сохраняются в документации проекта.
При выборе опыта верни первую строку ровно ID из предоставленного меню. Далее дай промежуточную запись на русском:
что узнал на предыдущем шаге, точные значения, ограничение, причина выбора, что проверишь дальше.
Фактические вычисления делает локальный стенд. Не запрашивай команд, инструментов, исходных файлов.
Не выдумывай измерения и не считай завершённым непроверенное. Не присваивай итоговый PASS/FAIL.
На финальном шаге дай самодостаточный отчёт следующей сессии по каждому пункту плана с цифрами, счётчиками,
дефектами, выбранными настройками, рисками и подробным перечнем оставшихся опытов. Отделяй оценки от наблюдений."""
SCOPE = {
    'V05': """Vellum 60 Гц на Anny B и W49 L. Сначала отдельный ремень шириной 32 мм с точечными направляющими,
затем упругая лента, боковые утяжки, передача нагрузки, удержание и вывод по переносу в UE. Размер самой юбки неизменен.
У ремня 40 г и заданный периметр в мм. Направляющие по две дистанционные связи, не настоящая скользящая пряжка.
Эластичная лента и боковые утяжки моделируются дополнительными связями поперёк нескольких рёбер пояса.
Старт длится 121 кадр, блок 2 затем быстрые приседы и развороты, блок 0 стойка и ходьба, блок 1 наклоны,
посадка и присед. Z относительно исходной высоты бёдер/талии, в движении это не локальная координата.
Считать успешное удержание по одной высоте нельзя. z_span — перепад высот пояса. peak_stretch99 — макс. p99
коэффициента длины рёбер за весь опыт, включая размещение. body_hit_frames и self_hit_frames — кадры с пересечениями
сырых поверхностей до поправки предплечий. regional_motion_max_mm — максимум движения мягкого слоя в области таза
от скелетной позы, не глубина давления. Для V05.5 составь спецификацию состояний, полей и проверок для UE.
Реальная пряжка, сцена UE и полноценная длительная проверка в текущем стенде недоступны.""",
    'V07': """Исследуй стоимость свободной ткани на UE1.4.1, Vulkan SM6 1440x900 без VSync, 13 клипов S/T.
Каждая пара чисел — p50/p95 мс. GPU асинхронный, CPU draw, Chaos CPU, их нельзя суммировать.
reference — запись, live — реальный шаг, replay — кэш. Важно различать их и учитывать бюджет 16.67 мс.
dynamic задаёт процент активных частиц из прежних, закрепляя верхнюю часть. Рендер и вся сетка сохраняются.
Это приближённая проверка сокращения степеней свободы, не фактическая ретопология физической сетки.
radius в мм ограничивает коллайдер около динамической части по стойке. hard отключает плавный переход.
eight даёт 8 подшагов вместо 4 при 4 итерациях. Качество изменённых режимов по времени не оценивать.
Предложи дальнейшие проверки реального упрощения сетки, самоконтакта, LOD и геометрии. Не выдавай простое
закрепление вершин, удаление коллизий или снижение качества за оптимизацию с тем же результатом."""
}


def options(stage):
    if stage == 'V05':
        belt = [dict(mode='belt',mm=mm,loops=k) for mm in (705,735,765) for k in (6,8)]
        elastic = [dict(mode='elastic',mm=mm,loops=0) for mm in (655,685,715,745)]
        side = [dict(mode='side',mm=mm,loops=0) for mm in (690,720,750)]
        def variants(values, block=2, steps=120):
            return [dict(**v, block=block, steps=steps) for v in values]
        all_modes = belt+elastic+side
        return [
            ('V05.1 Ремень и направляющие',variants(belt)),
            ('V05.2 Вшитая лента',variants(elastic)),
            ('V05.3 Боковые утяжки',variants(side)),
            ('V05.4а Быстрые приседы и развороты',variants(all_modes,2,0)),
            ('V05.4б Стойка и ходьба',variants(all_modes,0,422)),
            ('V05.4в Посадка и присед',variants(all_modes,1,844)),
        ]
    return [
        ('V07.1 Контроль W30', [dict(item='W30')]),
        *[(f'V07.1 Активные частицы {ratio}%', [dict(item='W30',dynamic=ratio)]) for ratio in (50,25,10)],
        ('V07.2 Локальный коллайдер на полной динамике',[dict(item='W30',radius=r) for r in (60,100,150)]),
        ('V07.3 Жёсткая граница',[dict(item='W30',hard=True)]),
        ('V07.4 Подшаги',[dict(item='W30',eight=True)]),
        ('V07.5 Перенос на W44',[dict(item='W44',**x) for x in ({},{'dynamic':50},{'radius':100},{'hard':True})])
    ]


def controls(stage):
    path = ROOT/'Docs/Reports/BakedWardrobe'
    name = 'UE1_3/sections.csv' if stage == 'V05' else 'UE1_4/profile.csv'
    with (path/name).open() as f:
        rows = [r for r in csv.DictReader(f) if stage == 'V05' or
                (r['item'] in ['W30','W44'] and r['body'] in 'ST' and r['mode']=='live')]
    return dict(source=name, rows=rows)


def spec(stage, previous=None):
    task = PLAN.read_text().split('## '+stage+' · ')[1].split('\n## ')[0]
    data = dict(stage=stage, task=task, scope=SCOPE[stage], directive=OPERATOR,
                controls=controls(stage), steps=options(stage), model=sessions.PRESET,
                revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                code={p.name:sessions.digest(p) for p in HERE.glob('*.py')})


    if previous:
        root = ROOT/'Artifacts/VisualWardrobe'
        folder = (root/previous).resolve()
        if folder.parent != root.resolve() or folder.name != previous:
            raise ValueError('invalid study directory')
        prior = json.loads((folder/'plan.json').read_text())
        state = json.loads((folder/'status.json').read_text())
        docs = REPORT/stage/'OpenRouter'/previous
        if (state['approval_id']!=sessions.fingerprint(prior) or not state['status'].startswith('Остановлено')
                or state['stage']!=stage or (folder/'STOP').exists()):
            raise ValueError('expected an interrupted study')
        for key in ('stage','task','controls','scope','model','steps'):
            if sessions.encode(prior[key])!=sessions.encode(data[key]):
                raise ValueError('changed study: '+key)
        history = json.loads((docs/'observations.json').read_text())['history']
        if len(history)!=state['completed']+state['failed'] or len(history)>len(data['steps']):
            raise ValueError('incomplete checkpoint')
        for i,entry in enumerate(history):
            title,choices = data['steps'][i]
            if entry['step']!=title or entry['parameters'] not in choices:
                raise ValueError('invalid selection')
            original = entry.get('source',previous)
            if Path(original).name!=original or original in ('.','..',''):
                raise ValueError('invalid source')
            saved = json.loads((root/original/f'{i+1:02}'/'result.json').read_text())
            if saved!={k:v for k,v in entry.items() if k!='source'}:
                raise ValueError('changed result')
            entry['source']=original
        data['checkpoint']=dict(previous=previous,history=history,cost_usd=state['cost_usd'],
                                calls=state['calls'],completed=state['completed'],failed=state['failed'])
    return data


def reserve(stage,previous=None):
    data = spec(stage,previous)
    folder = ROOT/'Artifacts/VisualWardrobe'/(time.strftime('%Y-%m-%d_%H-%M-%SZ_',time.gmtime())+stage+'_OpenRouter')
    folder.mkdir(parents=True)
    sessions.save(folder/'plan.json',data)
    print(folder.relative_to(ROOT),sessions.fingerprint(data))


@contextlib.contextmanager
def gpu(folder):
    with (folder.parent/'studies-gpu.lock').open('a') as f:
        fcntl.flock(f.fileno(),fcntl.LOCK_EX)
        if (folder/'STOP').exists():
            raise RuntimeError('STOP')
        yield


def trial(stage, args, dest):
    if stage=='V07':
        sys.path.insert(0,str(M/'S/libs'))
        from chaos import run
        return run(M,BASE/UPDATE/'Linux',dest,args['item'],args)
    cmd = ['bash','-ec','source "$1" B; shift; exec "$py" "$@"','belt',
           ROOT/'Experiments/BakedWardrobe/UEPlayback/Matrix/env.sh', HERE/'belt.py','run',M/'B',
           dest,args['mode'],str(args['mm']),str(args['loops']),str(args['block']),str(args['steps'])]
    with (dest/'console.log').open('x') as f:
        subprocess.run(cmd,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,check=True)
    return json.loads((dest/'data.json').read_text())


def note(path, text):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(text)
    tmp.replace(path)


def run(folder, approved):
    data = json.loads((folder/'plan.json').read_text())
    stage = data['stage']
    checkpoint = data.get('checkpoint',{})
    previous = checkpoint.get('previous')
    if approved!=sessions.fingerprint(data) or sessions.fingerprint(spec(stage,previous))!=approved:
        raise ValueError('changed plan')
    (folder/'started').touch(exist_ok=False)
    docs = REPORT/stage/'OpenRouter'/folder.name
    docs.mkdir(parents=True)
    state = dict(stage=stage, started=sessions.now(), directory=str(folder.relative_to(ROOT)),
                 approval_id=approved, calls=0, cost_usd=0., completed=0, failed=0, status='started')
    history = list(checkpoint.get('history',[]))
    if previous:
        state.update({k:checkpoint[k] for k in ('calls','cost_usd','completed','failed','previous')})
        for i,entry in enumerate(history,1):
            name=f'{i:02}.md'
            note(docs/name,(REPORT/stage/'OpenRouter'/entry['source']/name).read_text())
    def publish(status):
        state.update(status=status,updated=sessions.now())
        sessions.save(folder/'status.json',state)
        sessions.save(docs/'status.json',state)
        sessions.save(docs/'observations.json',dict(control=data['controls'],history=history))
        entries = '\n'.join(f'- [{p.stem}]({p.name})' for p in sorted(docs.glob('[0-9]*.md')))
        note(docs/'README.md',f"# {stage} · OpenRouter\n\n{status} · {state['updated']} · "
             f"Измерено {state['completed']}, ошибок {state['failed']}.\n\n"
             f"Исходные данные и все попытки в `{state['directory']}`. "
             "Ответы модели требуют проверки. [Параметры и измерения](observations.json) · [Статус](status.json)\n\n"+entries+'\n')
    try:
        publish('Подготовка')
        token = sessions.key()
        for i,(task,choices) in enumerate(data['steps']+[['Итоговый отчёт и передача следующей сессии',[]]],1):
            if i<=len(history):
                continue
            if (folder/'STOP').exists():
                raise RuntimeError('STOP')
            menu = {f'C{k:02}':v for k,v in enumerate(choices,1)}
            title = f'{i:02} · {task}'
            publish(f'{title} · запрос')
            request = dict(model=data['model'],stream=False,
                           messages=[dict(role='system',content=data['directive'] + (' Продолжай с первого незавершённого шага. Учитывай все сохранённые опыты.' if previous else '')),dict(role='user',content=sessions.encode(
                               dict(plan=data['task'],scope=data['scope'],control=data['controls'],
                                    history=[{k:v for k,v in r.items() if k!='source'} for r in history],now=task,options=menu,
                                    instruction='Выбери один вариант и запиши выводы.' if choices else
                                    'Опыты завершены. Верни отчёт без ID.')))])
            state['calls']+=1
            prefix=f'{i:02}'
            sessions.save(folder/(prefix+'-request.json'),request)
            dest=folder/prefix
            dest.mkdir()
            publish(f'{title} · ожидание ответа')
            response=sessions.ask(request,token,None,response_limit=None)
            sessions.save(dest/'response.json',response)
            choice=response['choices'][0]
            answer=(choice['message']['content'] or '').strip()
            page=docs/(prefix+'.md')
            # Treat model output as data, including any links or code in the reply.
            text=f'# {title}\n\nОтвет внешней сессии, сохранён как данные.\n\n'+'\n'.join('    '+s for s in answer.splitlines())+'\n'
            note(page,text)
            state['cost_usd']+=float(response['usage']['cost'])
            state['model']=response.get('model')
            if not answer or choice['finish_reason']!='stop':
                raise RuntimeError('incomplete answer')
            if not choices:
                break
            code=answer.splitlines()[0].split()[0].rstrip('.,:').strip(' `*')
            if code not in menu:
                raise ValueError('unknown option')
            selected=menu[code]
            entry=dict(step=task, parameters=selected, note=answer, raw=prefix)
            history.append(entry)
            publish(f'{title} · очередь GPU')
            with gpu(folder):
                publish(f'{title} · расчёт')
                start=time.monotonic()
                try:
                    entry['measurement']=trial(stage,selected,dest)
                    state['completed']+=1
                except Exception as exc:
                    (dest/'error.log').write_text(traceback.format_exc())
                    entry['error']=type(exc).__name__
                    state['failed']+=1
                entry['elapsed_s']=round(time.monotonic()-start,3)
                sessions.save(dest/'result.json',entry)
                note(page,text+'\n## Запись стенда\n\n```json\n'+json.dumps(
                    {k:v for k,v in entry.items() if k!='note'},ensure_ascii=False,indent=2)+'\n```\n')
                publish(f'{title} · сохранено')
        publish('Ответ получен, требуется разбор')
    except Exception as exc:
        (folder/'error.log').write_text(traceback.format_exc())
        publish('Остановлено · '+type(exc).__name__+' · см. error.log')
        raise
    finally:
        paths = sorted(p for p in docs.iterdir() if p.is_file() and p.name!='SHA256SUMS')
        note(docs/'SHA256SUMS',''.join(f'{sessions.digest(p)}  {p.name}\n' for p in paths))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--prepare',choices=['V05','V07'])
    parser.add_argument('--continue-from',type=Path)
    parser.add_argument('--run',type=Path)
    parser.add_argument('--approved')
    args=parser.parse_args()
    if args.prepare:
        reserve(args.prepare,args.continue_from.name if args.continue_from else None)
    elif args.run and args.approved:
        run(args.run.absolute(),args.approved)
    else:
        parser.error('select --prepare or --run with --approved')
