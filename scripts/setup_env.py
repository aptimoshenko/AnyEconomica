"""Создать совместимое окружение без изменения системного Python."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check_python(executable: str | Path) -> None:
    result = subprocess.run(
        [str(executable), "-c", "import sys; print('%s.%s' % sys.version_info[:2])"],
        check=True, capture_output=True, text=True,
    )
    version = tuple(map(int, result.stdout.strip().split(".")))
    if not (3, 11) <= version < (3, 14):
        raise ValueError(
            f"{executable}: Python {result.stdout.strip()} не поддерживается. "
            "Нужен Python 3.11–3.13 (рекомендуется 3.12). "
            "Qt 6.8.3 несовместим с Python 3.14+. "
            "Используйте --python python3.12 --venv .venv312."
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable, help="Интерпретатор Python 3.11–3.13")
    parser.add_argument("--venv", type=Path, default=ROOT / ".venv", help="Каталог окружения")
    parser.add_argument("--check", action="store_true", help="Только проверить версию, ничего не устанавливать")
    args = parser.parse_args()
    try:
        executable = shutil.which(args.python)
        if executable is None:
            raise ValueError(f"Не найден интерпретатор: {args.python}")
        check_python(executable)
        env = args.venv.resolve()
        python = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        if env.exists():
            if not (env / "pyvenv.cfg").is_file() or not python.is_file():
                raise ValueError(f"{env}: каталог существует, но не является исправным venv; выберите другой --venv")
            check_python(python)
        if args.check:
            print("Версия Python совместима; установка не выполнялась.")
            return 0
        if not env.exists():
            subprocess.run([executable, "-m", "venv", str(env)], check=True)
        subprocess.run([str(python), "-m", "pip", "install", "-r", str(ROOT / "requirements.lock")], check=True)
        subprocess.run([str(python), "-m", "pip", "install", "--no-deps", "-e", str(ROOT)], check=True)
        subprocess.run([str(python), "-m", "pip", "check"], check=True)
        print(f"Окружение готово. Запуск из каталога проекта: {python} -m value_lab")
        return 0
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(f"Ошибка подготовки окружения: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
