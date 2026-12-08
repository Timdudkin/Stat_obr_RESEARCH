"""End-to-end browser acceptance against the running local HTTP server."""
from __future__ import annotations
import argparse
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

def test(base='http://127.0.0.1:8765', screenshot_dir=None):
    screenshots=Path(screenshot_dir) if screenshot_dir else Path('/tmp/statobr_browser')
    screenshots.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1440,'height':900},device_scale_factor=1)
        page.set_default_timeout(9000)
        errors=[]
        page.on('console',lambda msg:errors.append('console: '+msg.text) if msg.type=='error' else None)
        page.on('pageerror',lambda e:errors.append('pageerror: '+str(e)))
        page.goto(base)
        page.get_by_role('heading',name='Ваши исследования').wait_for(timeout=30000)
        page.screenshot(path=str(screenshots/'01_empty.png'),full_page=True)
        # Create project
        page.get_by_role('button',name='Новый проект').click()
        page.get_by_placeholder('Например, Исследование постурального баланса').fill('Исследование качества данных')
        page.get_by_placeholder('Цель и краткое описание исследования').fill('Синтетическая проверка React + FastAPI')
        page.locator('.modal').get_by_role('button',name='Создать проект').click()
        page.get_by_role('heading',name='Обзор проекта').wait_for(timeout=30000)
        page.screenshot(path=str(screenshots/'02_project.png'),full_page=True)
        # upload sample CSV via file input
        page.get_by_role('button',name='Наборы данных').click()
        csv=b'participant,value_a,value_b,group\n001,10,12,A\n002,13,15,A\n003,14,17,B\n004,16,20,B\n005,19,24,B\n006,23,25,A\n'
        page.locator('input[type="file"]').first.set_input_files({'name':'smoke_data.csv','mimeType':'text/csv','buffer':csv})
        page.get_by_role('button',name='Подтвердить импорт').click()
        page.get_by_role('dialog').wait_for(state='hidden')
        page.get_by_text('Таблица данных').first.wait_for(timeout=30000)
        page.screenshot(path=str(screenshots/'03_dataset.png'),full_page=True)
        # Edit cell
        page.locator('.data-table tbody tr').first.locator('td').nth(2).locator('button').click()
        page.get_by_role('heading',name='Изменить значение').wait_for()
        page.get_by_label('Новое значение').fill('11')
        page.get_by_role('button',name='Добавить в очередь').click()
        page.get_by_role('button',name='Проверить изменения').click()
        page.get_by_role('button',name='Подтвердить и сохранить').click()
        page.get_by_text('Версия 2').first.wait_for(timeout=30000)
        page.screenshot(path=str(screenshots/'04_edited.png'),full_page=True)
        # Analysis
        page.get_by_role('button',name='Показать дополнительные инструменты').click()
        page.get_by_role('button',name='Аналитика').click()
        page.get_by_role('button',name='Выполнить анализ').click()
        page.get_by_text('Статистический результат').first.wait_for(timeout=30000)
        page.screenshot(path=str(screenshots/'05_analysis.png'),full_page=True)
        page.get_by_role('button',name='Сохранить расчёт').click()
        page.get_by_role('button',name='Отчёты').click()
        page.get_by_text('Результат анализа').first.wait_for(timeout=30000)
        page.screenshot(path=str(screenshots/'06_reports.png'),full_page=True)
        # Study
        if page.get_by_role('button',name='Показать дополнительные инструменты').count():
            page.get_by_role('button',name='Показать дополнительные инструменты').click()
        page.get_by_role('button',name='Гипотезы').click()
        page.get_by_placeholder('Влияние установки стоп').fill('Разница двух показателей')
        page.get_by_placeholder('Различаются ли показатели двух групп?').fill('Имеется ли связь показателей A и B?')
        page.get_by_role('button',name='Создать карточку').click()
        page.get_by_text('Разница двух показателей').first.wait_for(timeout=30000)
        page.screenshot(path=str(screenshots/'07_studies.png'),full_page=True)
        # group
        if page.get_by_role('button',name='Показать дополнительные инструменты').count():
            page.get_by_role('button',name='Показать дополнительные инструменты').click()
        page.get_by_role('button',name='Группы').click()
        page.get_by_placeholder('Например, обследуемые старше 60').fill('Группа A')
        page.get_by_placeholder('Точное значение').fill('A')
        page.get_by_role('button',name='Проверить состав').click()
        page.get_by_text('Под правило подходят').wait_for(timeout=30000)
        page.screenshot(path=str(screenshots/'08_groups.png'),full_page=True)
        # Import second source and merge one confirmed exact pair
        page.get_by_role('button',name='Наборы данных').click()
        second=b'participant,follow_up\n001,21\n002,22\n003,23\n004,24\n005,25\n006,26\n'
        page.locator('input[type="file"]').first.set_input_files({'name':'followup.csv','mimeType':'text/csv','buffer':second})
        page.get_by_role('button',name='Подтвердить импорт').click()
        page.get_by_role('dialog').wait_for(state='hidden')
        page.locator('.data-table thead').get_by_text('follow_up').wait_for(timeout=30000)
        page.get_by_role('button',name='Объединение').click()
        page.get_by_role('heading',name='1. Выберите источники и правила сопоставления').wait_for(timeout=30000)
        page.get_by_label('Столбец слева').fill('participant')
        page.get_by_label('Столбец справа').fill('participant')
        page.get_by_label('Правило сравнения').select_option('exact')
        page.get_by_role('button',name='Найти возможные пары').click()
        page.get_by_text('2. Проверьте кандидатов').wait_for(timeout=30000)
        page.get_by_role('checkbox',name='Подтвердить пару 1:1').check()
        page.get_by_role('button',name='Предпросмотр 1 пар').click()
        page.get_by_role('heading',name='3. Подтвердите итог').wait_for(timeout=30000)
        page.screenshot(path=str(screenshots/'09_matching.png'),full_page=True)
        page.get_by_role('button',name='Сохранить объединённую таблицу').click()
        page.get_by_text('Таблица данных').first.wait_for(timeout=30000)
        # Data quality: replacement and duplicates available in new UI
        page.get_by_role('button',name='Качество данных').click()
        page.get_by_role('heading',name='Массовая замена').wait_for(timeout=30000)
        page.screenshot(path=str(screenshots/'10_quality.png'),full_page=True)
        # Dedicated pathology research mode: real Python mass-analysis engine.
        page.get_by_role('button',name='Наборы данных').click()
        example=['patient,flag,value_a,value_b']
        example.extend(f'{i+1:03d},{int(i<12)},{10+i+int(i<12)*3},{20+i}' for i in range(24))
        sample=('\n'.join(example)+'\n').encode('utf-8')
        page.locator('input[type="file"]').first.set_input_files({'name':'synthetic_pathology.csv','mimeType':'text/csv','buffer':sample})
        page.get_by_role('button',name='Подтвердить импорт').click()
        page.get_by_role('dialog').wait_for(state='hidden')
        page.locator('.data-table thead').get_by_text('flag').wait_for(timeout=30000)
        if page.get_by_role('button',name='Показать дополнительные инструменты').count():
            page.get_by_role('button',name='Показать дополнительные инструменты').click()
        page.get_by_role('button',name='Патологии').click()
        page.get_by_role('heading',name='Массовый анализ бинарных признаков').wait_for(timeout=30000)
        page.get_by_role('checkbox',name='flag').first.click(force=True, no_wait_after=True)
        page.get_by_role('checkbox',name='value_a').click(force=True, no_wait_after=True)
        page.get_by_role('button',name='Выполнить массовое сравнение').click()
        page.get_by_role('button',name='Сохранить в отчёты').wait_for(timeout=30000)
        page.screenshot(path=str(screenshots/'11_pathologies.png'),full_page=True)
        # mobile screenshot, overflow metric
        page.set_viewport_size({'width':390,'height':844})
        page.get_by_role('button',name='Открыть меню').click()
        page.get_by_role('button',name='Обзор проекта').click()
        page.screenshot(path=str(screenshots/'11_mobile.png'),full_page=True)
        print('browser errors:',errors)
        if errors: raise AssertionError(errors)
        print('PASS: project, CSV upload, edits, analysis, report, study, group, merge, quality UI, pathology, mobile viewport')
        browser.close()



if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--base',default='http://127.0.0.1:8765');ap.add_argument('--screenshots',default='/mnt/data/statobr_next_screens')
    a=ap.parse_args();test(a.base,a.screenshots)
