# Среда разработки

## Дополнение: завершение визуальной переработки (VL-SA-007/008) — 2026-11-11

- Все прогоны среза выполнены в контейнере Linux x86_64 на `.venv` (CPython 3.11.2,
  PySide6-Essentials 6.8.3, matplotlib/numpy из `requirements.lock`) с теми же
  project-local переменными Qt runtime, что и срез 1. Новых Python-зависимостей
  не добавлено (`pip check` — «No broken requirements found»).
- Итоговые проверки: pytest 146 passed / 79 subtests (warnings 0);
  `scripts/validate_visual_completion.py --report --empty-smoke`; source smoke
  rc=0; PyInstaller `.cache/complete-dist/value-lab-complete` rc=0; бинарный
  smoke без PYTHONPATH rc=0 **с** `LD_LIBRARY_PATH` sysroot и rc=1
  `ImportError: libGL.so.1` без него — бинарник не является автономной ОС,
  Windows/macOS не собирались.
- `QT_SCALE_FACTOR=1.5` (offscreen) — smoke пройден, переполнения нет;
  это эмиссия масштабирования Qt, а не проверка реального HiDPI-монитора.
- `.venv312` на хосте пользователя не проверялась; замеры данного среза
  относятся к `.venv` (Python 3.11.2). Окружение 3.12 на хосте создаётся
  `scripts/setup_env.py` (команды README).

## Дополнение: визуальный срез — 2026-11-11

В текущем контейнере CPython 3.11.2/PySide6 6.8.3 Qt запущен без установки
системных пакетов: Debian `.deb` скачаны через apt с проектными каталогами lists/cache
и извлечены `dpkg-deb -x` в `.cache/qt-runtime/sysroot`. Это не `apt install`
и не изменение ОС. Шрифты DejaVu/fontconfig также локальные. Команды проверок:

```bash
export LD_LIBRARY_PATH="$PWD/.cache/qt-runtime/sysroot/lib/x86_64-linux-gnu:$PWD/.cache/qt-runtime/sysroot/usr/lib/x86_64-linux-gnu"
export FONTCONFIG_FILE="$PWD/.cache/qt-runtime/fonts.conf"
export QT_QPA_PLATFORM=offscreen
PYTHONPATH=src .venv/bin/python -m pytest -q
PYTHONPATH=src .venv/bin/python scripts/capture_ui_screenshots.py
PYTHONPATH=src .venv/bin/python -m value_lab --project experiments/003_full_pipeline/boeing_2005_2024.valuelab.json --smoke
```

Итог: 98 passed, 53 subtests; GUI-тесты не пропущены; source smoke exit 0.
На обычном рабочем столе пользователя с уже работающим Qt эти project-local
переменные не нужны. В данном контейнере без sysroot импорт Qt по-прежнему
зависит от отсутствующих системных библиотек.

PyInstaller создаёт пакет в `.cache/visual-dist/value-lab-visual`. Проверка из
пустого рабочего каталога без PYTHONPATH и LD_LIBRARY_PATH упала на отсутствии
`libGL.so.1`: библиотеки видеоподсистемы не стали частью автономной ОС.
С локальным runtime sysroot бинарный smoke прошёл (exit 0). Это проверка
упаковки Python-кода, **не доказательство запуска на любой Linux без runtime**.
Сборка/логи и список версий пакетов фиксируются в `experiments/006_visual_workspace/`.
Предыдущие записи ниже оставлены как история других сред и не отменяются.

Дата проверки: 2026-11-08. Команды выполнялись из `/workspace`; глобальные пакеты и настройки ОС не изменялись.

## Фактически обнаружено

- Debian GNU/Linux 12 (bookworm), x86_64; 4 CPU; около 3.8 GiB RAM.
- `/usr/bin/python3`: CPython 3.11.2, ABI `cpython-311-x86_64-linux-gnu`.
- Git установлен, но каталог не был Git-репозиторием; identity не настраивалась.
- До создания `.venv`: PySide6/PyQt6, NumPy, pandas, matplotlib, xlrd, pytest, PyInstaller отсутствовали.
- `DISPLAY` и `WAYLAND_DISPLAY` пусты; Xvfb отсутствует. Для smoke используется Qt `offscreen`, что не заменяет проверку на реальном рабочем столе.
- `python3 -m venv .venv` успешно создал проектную среду с pip 23.0.1. Системный `python3 -m pip` отсутствует.
- Сеть PyPI доступна: индекс показал xlrd 2.0.2, PySide6-Essentials до 6.12.0 и PyInstaller до 6.22.3. Выбран Qt 6.8.3, а не самый новый wheel.

## Проверка исходников

```bash
python3 scripts/verify_bundle.py
# Checked 232 immutable source files; errors: 0
```

## История установки и runtime-проверок

1. `.venv/bin/python -m pip install 'PySide6-Essentials==6.8.3' ...` — **неуспех**: pip сообщил hash mismatch для неполной загрузки wheel (27.8 MiB из 95.1 MiB); пакеты не установились.
2. Повтор с `--no-cache-dir --retries 3 --timeout 120` — **успех**. Установлены PySide6-Essentials/shiboken6 6.8.3, xlrd 2.0.2, matplotlib 3.11.2, NumPy 2.4.6, pytest 9.2.0, PyInstaller 6.22.3, pypdf 6.21.4. Полный список transitive dependencies: `requirements.lock`.
3. `QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/qt_smoke.py` — **неуспех при импорте**: `libglib-2.0.so.0` отсутствует. `ldd` также показал отсутствие EGL/GL, fontconfig, X11, xkbcommon, freetype и dbus. Окно и screenshot не созданы.
4. `.venv/bin/pyinstaller --noconfirm --clean --onefile --windowed --name value-lab-qt-smoke scripts/qt_smoke.py` — **неуспех до сборки**: нет `libpython3.11.so.1.0`. Полный лог: `experiments/000_bootstrap/pyinstaller_build.log`.

Для повторяемого проектного образа необходимые пакеты перечислены в закомментированном блоке `Dockerfile`. В работающую ОС они не устанавливались: текущий пользователь `node` не root, а глобальные изменения не требуются для доменных тестов.

## Воспроизводимые команды ядра (не требуют сторонних пакетов)

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/verify_bundle.py
```

Итог после добавления крайних случаев: 19/19 unittest успешно (0.002 s); `.venv/bin/python -m pytest -q` — 19 passed + 4 subtests (0.04 s). Повторная инвентаризация: 20/20 XLS, 0 ошибок чтения, 20 с OLE-предупреждениями. Это синтетические проверки математики и читаемости структуры, не финансовая сверка Boeing и не GUI.

## Ограничения

- До успешного создания окна и отдельной PyInstaller-сборки Qt/упаковка считаются невалидированными.
- Offscreen не доказывает корректность дисплея, HiDPI и платформенных диалогов.
- Целевая ОС первой сборки — Linux; Windows/macOS не проверены.

## Среда песочницы Perplexity Computer — 2026-11-10

- Системный Python 3.14.8; проектная `.venv` — CPython 3.12 (uv); xlrd 2.0.2, pytest, PySide6_Essentials 6.8.3 + shiboken6 6.8.3 из `requirements.lock` (все ограничения `requirements.lock` соблюдены, полный lock-набор ещё не ставился: matplotlib, numpy, pyinstaller не устанавливались).
- GUI system libraries: libglib и X11 были в системе; недоставало `libEGL.so.1`, `libxcb-cursor`, `libxcb-icccm`, `libxcb-image`, `libxcb-keysyms`, `libxcb-render-util` — установлены `sudo apt-get install` в одноразовой песочнице (не на машине пользователя; глобальная ОС пользователя не затронута).
- **Qt offscreen smoke пройден**: `QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/qt_smoke.py --screenshot experiments/000_bootstrap/qt_smoke_sandbox.png` — окно создано и снято, exit 0; предупреждение `propagateSizeHints()` — безвредное для offscreen-плагина. Скриншот проверен визуально: русский текст читаем, артефактов нет. Это проверка среды, не приложение.
- PyInstaller в этой среде не запускался; блокер libpython3.11 из предыдущей среды здесь не воспроизводим (проектный venv 3.12), но бинарник ещё не собирался.
