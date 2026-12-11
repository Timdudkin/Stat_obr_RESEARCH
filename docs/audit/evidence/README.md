# Доказательства и повторение проверок

Все примеры — синтетические. Скрипты используются только в локальном временном каталоге; они не входят в код приложения. В отчёте использованы основной checkout, отдельный PR checkout и фактический старый тег. Проверки на рабочем домене не нужны.

## Окружение

Команды для Linux/macOS из отдельной рабочей копии. Запускать в оболочке Bash. Для Python 3.12 создать venv, установить backend/requirements-dev.txt и playwright. Для повторения исходного стенда использовать версии в [advisories.json](advisories.json) и AUDIT_REPORT; исходные широкие интервалы не гарантируют идентичное окружение при повторе. Для референсной среды базовая ветка снимков была JSON без pyarrow. Локальная версия CLI Docker и демон отсутствовали. Node 24.22.3 применялся локально, в GitHub Actions — Node 22.

```bash
git clone https://github.com/Timdudkin/Stat_obr_RESEARCH.git statobr-audit
cd statobr-audit
git switch --detach 84e0acbbabd8d445773932f44550e1105d9f0b1c
git worktree add --detach ../statobr-alpha a2a5c237172ff19099af02e242c13ecb2afe3158
git worktree add --detach ../statobr-old 45181916db028629b51158baec060c2661b19623
# Материалы аудита находятся в отдельной ветке.
git worktree add ../statobr-reports origin/audit/comprehensive-review
E="$(cd ../statobr-reports/docs/audit/evidence && pwd)"
python3.12 -m venv ../statobr-env
source ../statobr-env/bin/activate
python -m pip install -r backend/requirements-dev.txt playwright
export PYTHONPATH="$PWD/backend:$PWD"
export STOBR_DATA_DIR="$(mktemp -d)"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m pytest -q -ra backend/tests scripts/test_updates.py scripts/test_ci_tools.py
npm --prefix frontend install --no-audit --no-fund
npm --prefix frontend run build
python scripts/package_release.py
python -m pytest -q scripts/test_release_smoke.py
```

На основном стенде было две независимые проверки необязательных возможностей: в отдельном venv с теми же требованиями установлены pyarrow 26.0.1 и Streamlit 1.68.0. Команда `python -m pytest -q backend/tests/test_optional_parquet.py backend/tests/test_optional_ui.py` дала один PASS и три FileNotFoundError. Это не три дополнительных отказа основного прогона.

## Статистика, архив и скорости

```bash
python "$E/science.py"
python "$E/precision_api.py"
# В обычной инсталляции R достаточно следующей команды.
Rscript "$E/reference.R"
python "$E/compatibility.py" ../statobr-old .
python "$E/zip_bytes.py"
for trial in 1 2 3; do
  for rows in 100 1000 10000 100000 1000000; do
    AUDIT_TRIAL=$trial python "$E/measure.py" "$rows"
  done
done
```

Результаты — [контроли Python](science.json), [контроль с Parquet](science-parquet.json), [R 4.6.0](R-output.txt), [точность API и экспорта](precision-api.jsonl), [архивы](archive.json), [старый/новый читатель](compatibility.txt), [время и CPU](performance.jsonl). Локально R запускался в webR; вычисления использовали базовый пакет stats, без сетевого сервиса расчётов. В файле на миллион строк измерено только время обнаружения предела. Прогретая страница уже имеет записанный row_lineage. Браузерные интервалы не включены в времена TestClient.

## Браузер и серверная альфа

Установить Chromium, совместимый с Playwright, например `python -m playwright install chromium`. Указать путь к существующему исполняемому файлу. На стенде системный launcher ссылался на отсутствующий бинарник, поэтому использован отдельный Chromium Headless 158. В трёх дополнительных legacy-сценариях заменялся только жёстко записанный путь к Chromium в исполняемой копии сценария, вне дерева проекта. Проверки, данные и ожидания оставались исходными.

```bash
# Использует свободный порт 8765 и создаёт/закрывает временный сервер.
export CHROMIUM_PATH="$(python -c 'from playwright.sync_api import sync_playwright; p=sync_playwright().start(); print(p.chromium.executable_path); p.stop()')"
python "$E/ui_measure.py"
python run.py --serve-only --data-dir "$(mktemp -d)" &
server_pid=$!
for i in {1..100}; do curl -fsS http://127.0.0.1:8765/api/health >/dev/null 2>&1 && break; sleep 0.2; done
python frontend/tests/browser_smoke.py --screenshots "$(mktemp -d)"
kill "$server_pid"
(
  cd ../statobr-alpha
  export PYTHONPATH="$PWD:$PWD/backend" STOBR_TEST_CHROMIUM="$CHROMIUM_PATH"
  python -m pytest -q backend/tests/test_cloud_alpha.py
  python "$E/alpha_capacity.py"
  python "$E/restore_alpha.py"
  python frontend/tests/cloud_alpha_browser.py
)
```

[Два пользователя](alpha-capacity.json) и [восстановление двух кабинетов](restore-alpha.txt) проверены на PR. В отдельном offline restore закончили операции обоих пользователей, закрыли клиентов, упаковали весь синтетический каталог, извлекли в новый пустой каталог и создали новый объект приложения. Оба пользователя вошли заново, видели свой проект и восстановленные байты экспорта. Это проверка состава данных **остановленного** экземпляра, не резервное копирование нагруженного сервиса и не проверка хранилища провайдера. [Тайминг DOM и очередь правок](ui.jsonl), [скриншот 403 обычной формы](alpha-register.png). [Отдельная проверка подписей PR](alpha-storage-labels.jpg) использовала неизменённый dist и синтетический признак облачного режима, без настоящих учётных данных. [Мобильный обзор](desktop-mobile.png) получен в обычном desktop smoke на синтетическом исследовании. Причина 403 установлена наблюдением только Origin, кода и безопасного текста ответа, без записи содержимого формы.

## Непроверенные условия и инструкции для приёмки

| Что осталось | Как проверить в изолированной среде | Критерий |
|---|---|---|
| Контейнер main и режимы PR на настоящем Docker | В точной ревизии main собрать `docker build -t statobr-smoke .`, запустить с `-p 127.0.0.1:18080:8080`. Проверить локально /health и отсутствие пользовательского портала. На PR повторить в новом контейнере с отдельным пустым named volume /data, тестовыми переменными из docs/CLOUD_ALPHA.md и локальным HTTPS reverse proxy | Smoke даёт готовность, сборка PR без постоянного тома в режиме alpha отказывается стартовать, перезапуск с тем же томом сохраняет синтетические данные |
| Пропускная способность хостинга | В изолированном окружении с согласованным лимитом CPU/RAM: узкий числовой CSV, широкая таблица с пропусками, XLSX, 2/4 обычных пользователя, 30 повторов на сценарий. Снять p50/p95, максимум RSS контейнера и размер на диске, длительность очереди и отрисовку графиков | Пределы задаются владельцем пилота до прогона. Нет неверных результатов, пропавших записей или необъяснённых отказов |
| Автодеплой, откат и потеря тома | На отдельной staging-копии развернуть A и B по digest. Создать исследование в A, продолжить в B по согласию. На пустом томе восстановить backup вне исходной среды. Сверить аккаунты, hash исходника, снимки, истории, отчёт | Возврат к A не уничтожает B; измеренные RPO/RTO выполнены. Это отдельная инфраструктурная работа с разрешением владельца |
| Полный научный эталон | Добавить к reference.R исходные наборы для нулей/связок, неполных визитов, независимых/парных назначений и нескольких исходов. При наличии лицензий выполнить те же тесты с одинаковыми sidedness, missingness, CI и поправкой в SPSS/JASP/jamovi | Совпадают размеры выборки, единицы и знак эффекта, p и ДИ в заявленном допуске. Отличия алгоритмов подписаны |
| Долгая эксплуатация/доступность | Длительный обычный workload на синтетике, ротация ключей и проверка восстановления по регламенту. Для UI — клавиатурный и экранный читатель, 3–5 исследователей выполняют единый протокол | Протокол содержит подтверждённый исход операций, понятность ошибок и выбор дизайна без помощи разработчика |

Сведения GitHub о правилах, jobs и артефактах зафиксированы [отдельно](github.json). Статус CI PR отчёта не входит в научную проверку main. Для повторной проверки advisories можно сопоставить точные версии в advisories.json с публичными записями по шаблону https://pypi.org/pypi/ИМЯ/ВЕРСИЯ/json, исключить отозванные записи, сгруппировать алиасы. Для допуска нового образа построить его собственный SBOM и повторить проверку ОС, Python и JS независимо.
