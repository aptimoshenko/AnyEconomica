# Среда разработки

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
