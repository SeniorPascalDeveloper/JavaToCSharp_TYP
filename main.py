"""Без аргументов запускается GUI. Пример CLI: python main.py examples/Main.java"""
import argparse
from pathlib import Path
import sys
from translator import translate


def main():
    parser = argparse.ArgumentParser(description="Транслятор Java → C#")
    parser.add_argument("source", nargs="?", type=Path, help="входной файл Java")
    parser.add_argument("-o", "--output", type=Path, help="файл для сохранения C#")
    parser.add_argument("--details", action="store_true", help="показать этапы анализа")
    args = parser.parse_args()
    if not args.source:
        if args.output or args.details:
            parser.error("укажите входной файл Java")
        from gui import launch
        launch()
        return 0
    try:
        if args.output and args.source.resolve() == args.output.resolve():
            parser.error("входной и выходной файлы должны различаться")
        result = translate(args.source.read_text(encoding="utf-8-sig"))
        if args.details:
            for info in result.stages:
                print(info, file=sys.stderr)
            for token in result.tokens:
                print(token, file=sys.stderr)
            if result.tree:
                print(result.tree.pretty(), file=sys.stderr)
            for sym in result.symbols:
                print(sym, file=sys.stderr)
        if result.error:
            print(result.error, file=sys.stderr)
            return 1
        if args.output:
            args.output.write_text(result.code, encoding="utf-8")
        else:
            print(result.code, end="")
        return 0
    except (OSError, UnicodeError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
