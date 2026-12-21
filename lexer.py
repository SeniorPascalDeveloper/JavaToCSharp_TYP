# -*- coding: utf-8 -*-
"""
Лексический анализатор (сканер) для подмножества языка Java.
Первая фаза транслятора Java -> C#.

Реализует систему кодов лексем в стиле курсового проекта:
  K1..K15   - ключевые слова
  R1..R13  - зарезервированные слова (типы данных, логические значения, метод вывода)
  I3       - идентификатор (переменная/имя)
  N1, N2   - целое / вещественное число
  S1, S2   - символьный / строковый литерал
  O1..O24  - операторы
  D1..D9   - разделители
  Q1, Q2   - строковые разделители (кавычки) — учитываются внутри литералов

Лексический анализатор реализован как детерминированный конечный автомат:
посимвольное чтение с переходами по состояниям.
"""

from dataclasses import dataclass


# ==========================================================================
#  Таблицы лексем (соответствуют таблицам 2, 3, 4 отчёта)
# ==========================================================================

# Таблица 2 — Ключевые слова
KEYWORDS = {
    "break":    "K1",   # оператор выхода из цикла
    "const":    "K2",   # модификатор типа данных (final в Java)
    "continue": "K3",   # оператор продолжения цикла
    "while":    "K4",   # оператор цикла
    "do":       "K5",   # оператор цикла
    "if":       "K6",   # оператор ветвления
    "else":     "K7",   # оператор ветвления
    "for":      "K8",   # оператор цикла
    "import":   "K9",   # директива подключения
    "return":   "K10",  # оператор возврата
    "package":  "K11",  # объявление пакета
    "class":    "K12",  # объявление класса
    "public":   "K13",  # модификатор доступа
    "static":   "K14",  # модификатор
    "final":    "K15",  # модификатор константы
}

# Таблица 3 — Зарезервированные слова
RESERVED = {
    "boolean":  "R1",
    "byte":     "R2",
    "short":    "R3",
    "int":      "R4",
    "long":     "R5",
    "float":    "R6",
    "double":   "R7",
    "char":     "R8",
    "void":     "R9",
    "true":     "R10",  # логическое значение
    "false":    "R11",  # логическое значение
    "var":      "R12",
    "String":   "R13",  # тип строки (для main(String[] args))
}

# Таблица 4 — Операторы
OPERATORS = {
    "+":  "O1",  "++": "O2",  "+=": "O3",
    "-":  "O4",  "--": "O5",  "-=": "O6",
    "*":  "O7",  "*=": "O8",
    "/":  "O9",  "/=": "O10",
    "%":  "O11", "%=": "O12",
    "|":  "O13", "||": "O14",
    "&":  "O15", "&&": "O16",
    "!":  "O17", "!=": "O18",
    ">":  "O19", ">=": "O20",
    "<":  "O21", "<=": "O22",
    "=":  "O23", "==": "O24",
}

# Таблица 4 — Разделители
DELIMITERS = {
    ".": "D1", ",": "D2", ";": "D3",
    "{": "D4", "}": "D5",
    "(": "D6", ")": "D7",
    "[": "D8", "]": "D9",
}

# Типы лексем (таблица 4, левая колонка)
#   I3 — идентификатор-переменная, I1 — ключевое слово, I2 — зарезервированное
#   N1 — целое, N2 — вещественное
#   S1 — символьный литерал, S2 — строковый литерал

LETTERS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_$")
DIGITS = set("0123456789")
WHITESPACE = set(" \t\r\n")


# ==========================================================================
#  Токен
# ==========================================================================
@dataclass
class Token:
    type: str       # высокоуровневая категория: KEYWORD/RESERVED/IDENT/INT/FLOAT/CHAR/STRING/OP/DELIM/EOF
    code: str       # код лексемы: K1, R4, I3, N1, O23, D3 ...
    value: str      # сама лексема (текст)
    line: int
    col: int

    def __repr__(self):
        return f"<{self.code:>3} {self.type:<8} {self.value!r} @ {self.line}:{self.col}>"


# ==========================================================================
#  Ошибка лексического анализа
# ==========================================================================
class LexerError(Exception):
    def __init__(self, code, message, line, col):
        super().__init__(f"Лексическая ошибка L{code} [{line}:{col}]: {message}")
        self.code = code
        self.line = line
        self.col = col


# ==========================================================================
#  Лексический анализатор (ДКА — посимвольный)
# ==========================================================================
class Lexer:
    def __init__(self, source: str):
        self.src = source
        self.pos = 0
        self.line = 1
        self.col = 1
        self.tokens = []

    # --- вспомогательные методы перемещения по тексту ---
    def _peek(self, offset=0):
        i = self.pos + offset
        return self.src[i] if i < len(self.src) else ""

    def _advance(self):
        ch = self.src[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return ch

    def _at_end(self):
        return self.pos >= len(self.src)

    # --- основной цикл сканирования ---
    def tokenize(self):
        while not self._at_end():
            ch = self._peek()

            # 1. Пробелы и переводы строк — пропуск
            if ch in WHITESPACE:
                self._advance()
                continue

            # 2. Комментарии
            if ch == "/" and self._peek(1) == "/":
                self._skip_line_comment()
                continue
            if ch == "/" and self._peek(1) == "*":
                self._skip_block_comment()
                continue

            start_line, start_col = self.line, self.col

            # 3. Идентификаторы и ключевые/зарезервированные слова
            if ch in LETTERS:
                self._read_identifier(start_line, start_col)
                continue

            # 4. Числа
            if ch in DIGITS:
                self._read_number(start_line, start_col)
                continue

            # 5. Строковый литерал
            if ch == '"':
                self._read_string(start_line, start_col)
                continue

            # 6. Символьный литерал
            if ch == "'":
                self._read_char(start_line, start_col)
                continue

            # 7. Операторы
            if self._read_operator(start_line, start_col):
                continue

            # 8. Разделители
            if ch in DELIMITERS:
                self._advance()
                self._add("DELIM", DELIMITERS[ch], ch, start_line, start_col)
                continue

            # 9. Ошибка: нераспознанный символ (ошибка лексического анализатора №6)
            raise LexerError(6, f"некорректная лексема, недопустимый символ {ch!r}",
                             start_line, start_col)

        self.tokens.append(Token("EOF", "#", "#", self.line, self.col))
        return self.tokens

    # --- добавление токена ---
    def _add(self, type_, code, value, line, col):
        self.tokens.append(Token(type_, code, value, line, col))

    # --- комментарии ---
    def _skip_line_comment(self):
        while not self._at_end() and self._peek() != "\n":
            self._advance()

    def _skip_block_comment(self):
        self._advance()  # /
        self._advance()  # *
        while not self._at_end():
            if self._peek() == "*" and self._peek(1) == "/":
                self._advance()
                self._advance()
                return
            self._advance()
        raise LexerError(8, "незакрытый блочный комментарий", self.line, self.col)

    # --- идентификаторы ---
    def _read_identifier(self, line, col):
        chars = []
        while not self._at_end() and (self._peek() in LETTERS or self._peek() in DIGITS):
            chars.append(self._advance())
        word = "".join(chars)
        if word in KEYWORDS:
            self._add("KEYWORD", KEYWORDS[word], word, line, col)
        elif word in RESERVED:
            self._add("RESERVED", RESERVED[word], word, line, col)
        else:
            self._add("IDENT", "I3", word, line, col)

    # --- числа (целые и вещественные) ---
    def _read_number(self, line, col):
        chars = []
        while not self._at_end() and self._peek() in DIGITS:
            chars.append(self._advance())

        is_float = False
        # точка с дробной частью -> вещественное
        if self._peek() == "." and self._peek(1) in DIGITS:
            is_float = True
            chars.append(self._advance())  # .
            while not self._at_end() and self._peek() in DIGITS:
                chars.append(self._advance())

        if self._peek() in ("f", "F", "d", "D"):
            chars.append(self._advance())
            is_float = True
        elif not is_float and self._peek() in ("l", "L"):
            chars.append(self._advance())
        # Ошибка лексического анализатора №1:
        # после числа сразу идёт буква или вторая точка
        nxt = self._peek()
        if nxt in LETTERS or nxt == ".":
            raise LexerError(
                1, "некорректная лексема численного типа "
                   "(после числа обнаружена буква или лишняя точка)",
                self.line, self.col)

        text = "".join(chars)
        if is_float:
            self._add("FLOAT", "N2", text, line, col)
        else:
            self._add("INT", "N1", text, line, col)

    # --- строковый литерал ---
    def _escape(self):
        if self._peek() not in ("b", "t", "n", "f", "r", "'", '"', "\\"):
            raise LexerError(5, "недопустимая escape-последовательность", self.line, self.col)
        return self._advance()

    def _read_string(self, line, col):
        self._advance()  # открывающая "
        chars = ['"']
        while not self._at_end() and self._peek() != '"':
            if self._peek() == "\n":
                raise LexerError(
                    5, "не встречена закрывающая кавычка строкового литерала",
                    self.line, self.col)
            if self._peek() == "\\":          # экранирование
                chars.append(self._advance())
                chars.append(self._escape())
            else:
                chars.append(self._advance())
        if self._at_end():
            raise LexerError(
                5, "не встречена закрывающая кавычка (\") строкового литерала",
                self.line, self.col)
        chars.append(self._advance())  # закрывающая "
        self._add("STRING", "S2", "".join(chars), line, col)

    # --- символьный литерал ---
    def _read_char(self, line, col):
        self._advance()  # открывающая '
        chars = ["'"]
        if self._peek() == "\\":
            chars.append(self._advance())
            chars.append(self._escape())
        elif self._peek() not in ("'", "") and self._peek() != "\n":
            chars.append(self._advance())
        else:
            raise LexerError(3, "некорректная лексема символьного типа",
                             self.line, self.col)
        # ожидаем закрывающую '
        if self._peek() != "'":
            raise LexerError(
                4, "не встречена закрывающая кавычка (') символьного литерала",
                self.line, self.col)
        chars.append(self._advance())  # закрывающая '
        self._add("CHAR", "S1", "".join(chars), line, col)

    # --- операторы (максимальное совпадение: сначала двухсимвольные) ---
    def _read_operator(self, line, col):
        two = self._peek() + self._peek(1)
        if len(two) == 2 and two in OPERATORS:
            self._advance()
            self._advance()
            self._add("OP", OPERATORS[two], two, line, col)
            return True
        one = self._peek()
        if one in OPERATORS:
            self._advance()
            self._add("OP", OPERATORS[one], one, line, col)
            return True
        return False


