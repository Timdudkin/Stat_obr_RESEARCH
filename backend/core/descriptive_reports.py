"""Portable DOCX and PDF output for *validated, aggregate-only* descriptive results.

The caller must calculate results with DescriptiveStudio.preview() using a pinned
source version. No raw rows are transmitted into this module.
"""
from __future__ import annotations
import base64
import io
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

MAIN = ('n','missing','mean','sd','median','q1','q3','min','max')
METRICS = {'n':'n','missing':'Пропущено','mean':'Среднее','median':'Медиана','mode':'Мода',
    'sd':'SD','variance':'Дисперсия','min':'Минимум','max':'Максимум',
    'range':'Размах','q1':'Q1','q3':'Q3','iqr':'IQR','cv':'CV, %',
    'skewness':'Асимметрия','kurtosis':'Эксцесс','se':'SE',
    'ci95_low':'95% ДИ: низ','ci95_high':'95% ДИ: верх'}


def display(v):
    if v is None:return '—'
    if isinstance(v,float):
        if not math.isfinite(v):return '—'
        return f'{v:.5g}'
    return str(v)


def summary_rows(result):
    for v in result['variables']:
        m=v['result']['metrics'] if v['kind']=='numeric' else {}
        yield [v['label'], 'Число' if v['kind']=='numeric' else 'Категория',
               str(v['result']['n']), str(v['result']['missing'])] + [display(m.get(k)) for k in MAIN[2:]]


def group_rows(result):
    for g in result['groups']:
        for v in g['variables']:
            if v['kind']=='numeric':
                m=v['metrics'];yield [g['group'],v['column'],str(v['n']),str(v['missing']),
                                        display(m.get('mean')),display(m.get('sd')),
                                        display(m.get('median'))]
            else:
                yield [g['group'],v['column'],str(v['n']),str(v['missing']),'—','—','—']


def make_docx(result, dataset_name='Набор данных'):
    from docx import Document
    from docx.shared import Cm, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.section import WD_ORIENT
    d=Document();section=d.sections[0];section.orientation=WD_ORIENT.LANDSCAPE
    section.page_width,section.page_height=Cm(29.7),Cm(21.0)
    section.top_margin=Cm(1.7);section.bottom_margin=Cm(1.7)
    section.left_margin=Cm(2);section.right_margin=Cm(2)
    normal=d.styles['Normal'];normal.font.name='Arial';normal.font.size=Pt(9)
    title=d.add_heading('Описательная статистика',level=0);title.alignment=WD_ALIGN_PARAGRAPH.LEFT
    d.add_paragraph(f'Набор данных: {dataset_name} · версия {result.get("dataset_version") or "—"}')
    d.add_paragraph(f'Строк: {result["rows"]} · выбранных показателей: {len(result["variables"])} · '
                    f'дата отчёта (UTC): {datetime.now(timezone.utc):%Y-%m-%d %H:%M}')
    if result.get('group_columns'):d.add_paragraph('Группировка: '+', '.join(result['group_columns']))
    def table(headers, rows):
        t=d.add_table(rows=1, cols=len(headers));t.style='Light Shading Accent 1'
        for i,h in enumerate(headers):t.rows[0].cells[i].text=str(h)
        for row in rows:
            for c,v in zip(t.add_row().cells,row):c.text=display(v)
        return t
    d.add_heading('Сводка количественных и категориальных показателей',level=1)
    table(['Показатель','Шкала','n','Пропущено','Среднее','SD','Медиана','Q1','Q3','Min','Max'], list(summary_rows(result)))
    d.add_heading('Описание показателей',level=1)
    for v in result['variables']:
        d.add_heading(str(v['label']),level=2)
        d.add_paragraph(v['interpretation'])
        if v['kind']=='numeric':
            d.add_paragraph('Дополнительные характеристики:',style='Normal')
            metrics=v['result']['metrics']
            table(['Характеристика','Значение'],[(name,display(metrics.get(k))) for k,name in METRICS.items()])
            n=v['result'].get('normality')
            if n:d.add_paragraph('Нормальность: '+str(n.get('method') or 'не проверялась')+
                                 f'; статистика {display(n.get("statistic"))}; p={display(n.get("p_value"))}. '+str(n.get('conclusion') or ''))
        else:
            table(['Категория','Частота','% от всех','Valid %','Накопл. %'],
                  [[f['category'],f['n'],display(f['percent']),display(f['valid_percent']),display(f['cumulative_percent'])]
                   for f in v['result']['frequencies']])
        for w in v['result'].get('warnings',[]):d.add_paragraph('Ограничение: '+w)
    if result['groups']:
        d.add_heading('Описательная статистика по группам',level=1)
        table(['Группа','Показатель','n','Пропущено','Среднее','SD','Медиана'],list(group_rows(result)))
        for g in result['groups']:
            cat=[v for v in g['variables'] if v['kind']=='categorical']
            if not cat:continue
            d.add_heading('Группа: '+g['group'],level=2)
            for v in cat:
                d.add_paragraph('Категории: '+v['column'])
                table(['Категория','n','Valid %'],[[f['category'],f['n'],display(f['valid_percent'])] for f in v['frequencies']])
    d.add_heading('Ограничения интерпретации',level=1)
    for w in result.get('warnings',[]):d.add_paragraph(w)
    d.add_paragraph(result['notice'])
    d.add_paragraph('Методика: SD/Variance — выборочные (ddof=1); 95% ДИ среднего — t-интервал; '
                    'разделение на группы описательное. При малой выборке и сильной асимметрии ДИ может быть ненадёжен.')
    stream=io.BytesIO();d.save(stream);return stream.getvalue()


def _find_font():
    paths = [
        '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
        '/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf',
        '/System/Library/Fonts/Supplemental/Arial.ttf',
        '/Library/Fonts/Arial.ttf',
        str(Path.home() / 'Library/Fonts/Arial.ttf'),
        '/opt/homebrew/share/fonts/DejaVuSans.ttf',
        '/usr/local/share/fonts/DejaVuSans.ttf',
        r'C:\Windows\Fonts\arial.ttf',
        r'C:\Windows\Fonts\DejaVuSans.ttf'
    ]
    paths.append(str(Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts' / 'arial.ttf'))
    for p in paths:
        if Path(p).is_file():
            return p

    raise RuntimeError(
        'Для экспорта PDF необходим шрифт '
        'DejaVu Sans или Arial.'
    )


def make_pdf(result, dataset_name='Набор данных'):
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, KeepTogether
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    fontname='StatobrReportFont'
    if fontname not in pdfmetrics.getRegisteredFontNames():pdfmetrics.registerFont(TTFont(fontname,_find_font()))
    buff=io.BytesIO()
    doc=SimpleDocTemplate(buff,pagesize=landscape(A4),leftMargin=29,rightMargin=29,topMargin=31,bottomMargin=31,
                          title='Stat_obr: описательная статистика')
    body=ParagraphStyle('body',fontName=fontname,fontSize=8.2,leading=12,spaceAfter=5)
    heading=ParagraphStyle('h',parent=body,fontSize=16,leading=20,spaceAfter=10,textColor=colors.HexColor('#174f49'))
    sub=ParagraphStyle('sub',parent=body,fontSize=12,leading=15,spaceBefore=13,spaceAfter=7,textColor=colors.HexColor('#174f49'))
    tiny=ParagraphStyle('tiny',parent=body,fontSize=7,leading=10,spaceAfter=0)
    story=[Paragraph('Описательная статистика',heading),
           Paragraph(escape('Таблица: '+dataset_name+' · версия '+str(result.get('dataset_version') or '—'))+' · '+
                     escape(f'{result["rows"]} строк · {len(result["variables"])} показателей'),body),
           Paragraph('Сформировано (UTC): '+datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M'),body)]
    if result.get('group_columns'):story.append(Paragraph(escape('Группировка: '+', '.join(result['group_columns'])),body))
    def P(s):return Paragraph(escape(display(s)),tiny)
    def tab(headers,rows,max_rows=1500):
        if len(rows)>max_rows:raise ValueError('В разделе отчёта слишком много строк. Сузьте выбор показателей или групп.')
        data=[[P(x) for x in headers]]+[[P(x) for x in row] for row in rows]
        t=Table(data,repeatRows=1,hAlign='LEFT',splitByRow=1)
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e3f1ed')),
           ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f7faf9')]),
           ('VALIGN',(0,0),(-1,-1),'TOP'),('BOTTOMPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),5),
           ('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),
           ('LINEBELOW',(0,0),(-1,0),.5,colors.HexColor('#bbd7d0'))]))
        story.append(t)
    story.append(Paragraph('Сводка показателей',sub))
    tab(['Показатель','Шкала','n','Пропуски','Среднее','SD','Медиана','Q1','Q3','Min','Max'],list(summary_rows(result)))
    story.append(Paragraph('Распределения и интерпретация',sub))
    for v in result['variables']:
        story.append(Paragraph(escape(str(v['label'])),sub))
        story.append(Paragraph(escape(v['interpretation']),body))
        if v['kind']=='numeric':
            m=v['result']['metrics'];pairs=[[name,display(m.get(k))] for k,name in METRICS.items()]
            tab(['Показатель','Значение'],pairs)
            n=v['result'].get('normality')
            if n:story.append(Paragraph(escape('Нормальность: '+str(n.get('method') or 'не проверялась')+'; '
                          'статистика '+display(n.get('statistic'))+'; p='+display(n.get('p_value'))+'. '+str(n.get('conclusion') or '')),body))
        else:
            tab(['Категория','n','% от всех','Valid %','Накопл. %'],[
                [f['category'],f['n'],f['percent'],f['valid_percent'],f['cumulative_percent']]
                for f in v['result']['frequencies']])
        for w in v['result'].get('warnings',[]):story.append(Paragraph(escape('Ограничение: '+w),body))
    if result['groups']:
        story.append(Paragraph('Групповые результаты',sub))
        tab(['Группа','Показатель','n','Пропуски','Среднее','SD','Медиана'],list(group_rows(result)))
        for g in result['groups']:
            for v in g['variables']:
                if v['kind']!='categorical':continue
                story.append(Paragraph(escape(g['group']+' — '+v['column']),sub))
                tab(['Категория','n','Valid %'],[[f['category'],f['n'],f['valid_percent']] for f in v['frequencies']])
    story.append(Paragraph('Ограничения',sub))
    story.append(Paragraph(escape(result['notice']),body))
    story.append(Paragraph('SD/Variance: ddof=1. Доверительный интервал среднего: t-распределение. '
                          'Все сравнения между группами в этом отчёте только описательные.',body))
    for w in result.get('warnings',[]):story.append(Paragraph(escape(w),body))
    doc.build(story)
    return buff.getvalue()


def encoded_report(result, kind, dataset_name):
    if kind not in ('docx','pdf'):raise ValueError('Поддерживаются DOCX или PDF')
    if len(result['variables'])*(1+len(result.get('groups',[])))>1500:
        raise ValueError('Слишком большой отчёт: уменьшите число переменных или сочетаний групп')
    payload=make_docx(result,dataset_name) if kind=='docx' else make_pdf(result,dataset_name)
    return {'filename':f'Stat_obr_descriptive_v{result.get("dataset_version") or "latest"}.{kind}',
            'mime':('application/vnd.openxmlformats-officedocument.wordprocessingml.document' if kind=='docx' else 'application/pdf'),
            'data_base64':base64.b64encode(payload).decode('ascii'), 'bytes':len(payload)}
