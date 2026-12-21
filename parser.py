# -*- coding: utf-8 -*-
"""
Синтаксический анализатор (parser) для подмножества языка Java.
Вторая фаза транслятора Java -> C#.

Реализован методом рекурсивного спуска (соответствует LL-анализу из отчёта).
На вход получает поток лексем от Lexer, на выходе строит дерево разбора
(parse tree) либо сообщает об ошибке синтаксического анализа.

Грамматика (фрагмент, LL-вид, см. раздел отчёта «Синтаксис входного языка»):

  <программа>        → package <имя пакета> ; <подключения> <объявление класса>
  <подключения>      → import <имя пакета> ; <подключения> | ε
  <имя пакета>       → IDENT { . IDENT }
  <объявление класса>→ public class IDENT { <члены класса> }
  <члены класса>     → <главная функция> <члены класса>
                     | <объявление переменной> <члены класса>
                     | <объявление функции>  <члены класса> | ε
  <главная функция>  → public static void main ( String [ ] IDENT ) <блок>
  ...
"""




# ==========================================================================
#  Узел дерева разбора
# ==========================================================================
class Node:
    def __init__(self, label, token=None):
        self.label = label          # имя нетерминала или терминала
        self.token = token          # связанный токен (для листьев)
        self.children = []

    @property
    def first(self):
        return self.token or self.children[0].first

    def add(self, child):
        if child is not None:
            self.children.append(child)
        return child

    def __repr__(self):
        return f"Node({self.label})"

    def pretty(self, prefix="", is_last=True):
        """Текстовая отрисовка дерева в виде ASCII."""
        connector = "└─ " if is_last else "├─ "
        if self.token is not None:
            line = f"{prefix}{connector}{self.label}: '{self.token.value}'"
        else:
            line = f"{prefix}{connector}{self.label}"
        lines = [line]
        child_prefix = prefix + ("   " if is_last else "│  ")
        for i, ch in enumerate(self.children):
            lines.append(ch.pretty(child_prefix, i == len(self.children) - 1))
        return "\n".join(lines)


# ==========================================================================
#  Ошибка синтаксического анализа (коды из раздела отчёта)
# ==========================================================================
SYNTAX_ERRORS = {
    0:  "ожидалось имя пакета",
    1:  "ожидалось объявление public class Имя",
    2:  "ожидалось тело класса",
    3:  "ожидалась главная функция main",
    4:  "ожидался тип данных переменной",
    5:  "ожидалось имя переменной",
    6:  "ожидалось значение",
    7:  "ожидался тип данных функции",
    8:  "ожидалось имя функции",
    9:  "ожидалось тело функции",
    10: "ожидался идентификатор",
    11: "ожидалось выражение",
    12: "ожидалось логическое выражение",
    13: "ожидался разделитель",
    14: "ожидался оператор",
}


class ParserError(Exception):
    def __init__(self, code, token, extra=""):
        msg = SYNTAX_ERRORS.get(code, "синтаксическая ошибка")
        where = f"[{token.line}:{token.col}]" if token else ""
        got = f" (получено '{token.value}')" if token else ""
        super().__init__(f"Синтаксическая ошибка {code} {where}: {msg}{got}{extra}")
        self.code = code
        self.line, self.col = token.line, token.col


# Множества типов данных и модификаторов (терминалы грамматики)
TYPE_WORDS = {"boolean", "byte", "short", "int", "long", "float", "double", "char", "String"}
VALUE_FIRST_OPS = {"O1", "O4", "O2", "O5", "O17"}  # + - ++ -- !


# ==========================================================================
#  Парсер
# ==========================================================================
class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.i = 0

    # --- доступ к текущему токену ---
    @property
    def cur(self):
        return self.tokens[self.i]

    def _peek(self, k=1):
        j = self.i + k
        return self.tokens[j] if j < len(self.tokens) else self.tokens[-1]

    def _advance(self):
        t = self.tokens[self.i]
        if self.i < len(self.tokens) - 1:
            self.i += 1
        return t

    # --- сопоставление по значению лексемы (терминал-слово) ---
    def _match_value(self, value, err_code):
        if self.cur.value == value:
            return Node(value, self._advance())
        raise ParserError(err_code, self.cur, extra=f", ожидалось '{value}'")

    # --- сопоставление по коду лексемы ---
    def _match_code(self, code, err_code):
        if self.cur.code == code:
            return Node(self.cur.value, self._advance())
        raise ParserError(err_code, self.cur, extra=f", ожидался код {code}")

    def _is_value(self, *values):
        return self.cur.value in values

    def _is_code(self, *codes):
        return self.cur.code in codes

    # ======================================================================
    #  Стартовый метод
    # ======================================================================
    def parse(self):
        root = self.program()
        if self.cur.type != "EOF":
            raise ParserError(2, self.cur, extra=", ожидался конец программы")
        return root

    # ----------------------------------------------------------------------
    # <программа> → package <имя пакета> ; <подключения> <объявление класса>
    # ----------------------------------------------------------------------
    def program(self):
        n = Node("<программа>")
        n.add(self._match_value("package", 0))
        n.add(self.package_name())
        n.add(self._match_value(";", 13))
        n.add(self.imports())
        n.add(self.class_declaration())
        return n

    # <имя пакета> → IDENT { . IDENT }
    def package_name(self):
        n = Node("<имя пакета>")
        n.add(self._match_code("I3", 0))
        while self._is_value("."):
            n.add(self._match_value(".", 13))
            n.add(self._match_code("I3", 0))
        return n

    # <подключения> → import <имя пакета> ; <подключения> | ε
    def imports(self):
        n = Node("<подключения>")
        while self._is_value("import"):
            n.add(self._match_value("import", 13))
            n.add(self.package_name())
            n.add(self._match_value(";", 13))
        if not n.children:
            n.add(Node("ε"))
        return n

    # <объявление класса> → public class IDENT { <члены класса> }
    def class_declaration(self):
        n = Node("<объявление класса>")
        n.add(self._match_value("public", 1))
        n.add(self._match_value("class", 1))
        n.add(self._match_code("I3", 1))         # имя класса (обычно Main)
        n.add(self._match_value("{", 13))
        n.add(self.class_members())
        n.add(self._match_value("}", 13))
        return n

    # <члены класса> → <главная функция> | <объявление переменной>
    #                | <объявление функции> ... | ε
    def class_members(self):
        n = Node("<члены класса>")
        while not self._is_value("}") and self.cur.type != "EOF":
            if [self._peek(i).value for i in range(4)] == ["public", "static", "void", "main"]:
                n.add(self.main_function())
                continue
            modifiers = []
            for word in ("public", "static"):
                if self._is_value(word):
                    modifiers.append(self._match_value(word, 2))
            if self._is_value("final") or self.cur.value in TYPE_WORDS or self._is_value("void"):
                if self._peek(1).code == "I3" and self._peek(2).value == "(":
                    member = self.function_declaration()
                else:
                    member = self.var_declaration()
                if modifiers:
                    wrapper = Node("<член с модификаторами>")
                    wrapper.children = modifiers + [member]
                    n.add(wrapper)
                else:
                    n.add(member)
            else:
                raise ParserError(2, self.cur)
        if not n.children:
            n.add(Node("ε"))
        return n

    # <главная функция> → public static void main ( String [ ] IDENT ) <блок>
    def main_function(self):
        n = Node("<главная функция>")
        n.add(self._match_value("public", 3))
        n.add(self._match_value("static", 3))
        n.add(self._match_value("void", 3))
        n.add(self._match_value("main", 3))
        n.add(self._match_value("(", 13))
        n.add(self._match_value("String", 3))
        n.add(self._match_value("[", 13))
        n.add(self._match_value("]", 13))
        n.add(self._match_code("I3", 10))
        n.add(self._match_value(")", 13))
        n.add(self.block())
        return n

    # <объявление функции> → <тип> IDENT ( <параметры> ) <блок>
    def function_declaration(self):
        n = Node("<объявление функции>")
        n.add(self.data_type(func=True))
        n.add(self._match_code("I3", 8))         # имя функции
        n.add(self._match_value("(", 13))
        n.add(self.params())
        n.add(self._match_value(")", 13))
        n.add(self.block())
        return n

    # <параметры> → <тип> IDENT { , <тип> IDENT } | ε
    def params(self):
        n = Node("<параметры>")
        if self.cur.value in TYPE_WORDS:
            n.add(self.data_type())
            n.add(self._match_code("I3", 10))
            while self._is_value(","):
                n.add(self._match_value(",", 13))
                n.add(self.data_type())
                n.add(self._match_code("I3", 10))
        else:
            n.add(Node("ε"))
        return n

    # <тип> → boolean | byte | short | int | long | float | double | char [void]
    def data_type(self, func=False):
        n = Node("<тип данных функции>" if func else "<тип данных>")
        if self.cur.value in TYPE_WORDS or (func and self._is_value("void")):
            n.add(Node(self.cur.value, self._advance()))
        else:
            raise ParserError(7 if func else 4, self.cur)
        return n

    # <объявление переменной> → [final] <тип> IDENT [ = <выражение> ]
    #                            { , IDENT [ = <выражение> ] } ;
    def var_declaration(self):
        n = Node("<объявление переменной>")
        if self._is_value("final"):
            n.add(Node(self.cur.value, self._advance()))
        n.add(self.data_type())
        n.add(self._var_item())
        while self._is_value(","):
            n.add(self._match_value(",", 13))
            n.add(self._var_item())
        n.add(self._match_value(";", 13))
        return n

    def _var_item(self):
        n = Node("<имя или инициализация>")
        n.add(self._match_code("I3", 5))
        if self._is_value("="):
            n.add(self._match_value("=", 14))
            n.add(self.expression())
        return n

    # <блок> → { <инструкции> }
    def block(self):
        n = Node("<блок>")
        n.add(self._match_value("{", 13))
        n.add(self.statements())
        n.add(self._match_value("}", 13))
        return n

    # <инструкции> → <инструкция> <инструкции> | ε
    def statements(self):
        n = Node("<инструкции>")
        while not self._is_value("}") and self.cur.type != "EOF":
            n.add(self.statement())
        if not n.children:
            n.add(Node("ε"))
        return n

    # <инструкция> → разные виды
    def statement(self):
        v = self.cur.value
        # объявление переменной / константы
        if v in TYPE_WORDS or v == "final":
            return self.var_declaration()
        if v == "if":
            return self.if_statement()
        if v == "while":
            return self.while_statement()
        if v == "do":
            return self.do_while_statement()
        if v == "for":
            return self.for_statement()
        if v == "return":
            return self.return_statement()
        if v in ("break", "continue"):
            n = Node("<оператор цикла>")
            n.add(Node(v, self._advance()))
            n.add(self._match_value(";", 13))
            return n
        # System.out.println(...)
        if v == "System":
            return self.print_statement()
        # присваивание / вызов функции / выражение
        return self.expr_statement()

    # <вывод в консоль> → System . out . println ( <аргументы> ) ;
    def print_statement(self):
        n = Node("<вывод в консоль>")
        n.add(self._match_value("System", 10))
        n.add(self._match_value(".", 13))
        n.add(self._match_value("out", 10))
        n.add(self._match_value(".", 13))
        n.add(self._match_value("println", 10))
        n.add(self._match_value("(", 13))
        if not self._is_value(")"):
            n.add(self.expression())
            while self._is_value(","):
                n.add(self._match_value(",", 13))
                n.add(self.expression())
        n.add(self._match_value(")", 13))
        n.add(self._match_value(";", 13))
        return n

    # присваивание или одиночное выражение (с ;)
    def expr_statement(self):
        n = Node("<инструкция-выражение>")
        n.add(self.expression())
        # присваивание: <выражение> <оп присваивания> <выражение>
        if self.cur.code in ("O23", "O3", "O6", "O8", "O10", "O12"):
            op = Node("<оператор присваивания>")
            op.add(Node(self.cur.value, self._advance()))
            n.add(op)
            n.add(self.expression())
        n.add(self._match_value(";", 13))
        return n

    # <ветвление> → if ( <лог. выражение> ) <блок> [ else (<блок> | <ветвление>) ]
    def if_statement(self):
        n = Node("<ветвление>")
        n.add(self._match_value("if", 3))
        n.add(self._match_value("(", 13))
        n.add(self.expression())
        n.add(self._match_value(")", 13))
        n.add(self.block())
        if self._is_value("else"):
            n.add(self._match_value("else", 13))
            if self._is_value("if"):
                n.add(self.if_statement())
            else:
                n.add(self.block())
        return n

    # <цикл while> → while ( <выражение> ) <блок>
    def while_statement(self):
        n = Node("<цикл while>")
        n.add(self._match_value("while", 13))
        n.add(self._match_value("(", 13))
        n.add(self.expression())
        n.add(self._match_value(")", 13))
        n.add(self.block())
        return n

    # <цикл do-while> → do <блок> while ( <выражение> ) ;
    def do_while_statement(self):
        n = Node("<цикл do-while>")
        n.add(self._match_value("do", 13))
        n.add(self.block())
        n.add(self._match_value("while", 13))
        n.add(self._match_value("(", 13))
        n.add(self.expression())
        n.add(self._match_value(")", 13))
        n.add(self._match_value(";", 13))
        return n

    # <цикл for> → for ( <инициализация> ; <выражение> ; <шаг> ) <блок>
    def for_statement(self):
        n = Node("<цикл for>")
        n.add(self._match_value("for", 13))
        n.add(self._match_value("(", 13))
        # инициализация
        if self.cur.value in TYPE_WORDS or self._is_value("final"):
            n.add(self.var_declaration())            # уже съедает ';'
        else:
            n.add(self.expr_statement())             # уже съедает ';'
        # условие
        n.add(self.expression())
        n.add(self._match_value(";", 13))
        # шаг (без ;)
        step = Node("<шаг>")
        step.add(self.expression())
        if self.cur.code in ("O23", "O3", "O6", "O8", "O10", "O12"):
            op = Node("<оператор присваивания>")
            op.add(Node(self.cur.value, self._advance()))
            step.add(op)
            step.add(self.expression())
        n.add(step)
        n.add(self._match_value(")", 13))
        n.add(self.block())
        return n

    # <возврат значения> → return [ <выражение> ] ;
    def return_statement(self):
        n = Node("<возврат значения>")
        n.add(self._match_value("return", 13))
        if not self._is_value(";"):
            n.add(self.expression())
        n.add(self._match_value(";", 13))
        return n

    # ======================================================================
    #  Выражения (с приоритетами операций) — каскад нетерминалов
    #  expression → logic_or
    #  logic_or   → logic_and { || logic_and }
    #  logic_and  → bit_or { && bit_or }
    #  bit_or     → bit_and { | bit_and }
    #  bit_and    → equality { & equality }
    #  equality   → relational { (== | !=) relational }
    #  relational → additive  { (> | < | >= | <=) additive }
    #  additive   → term      { (+ | -) term }
    #  term       → unary     { (* | / | %) unary }
    #  unary      → (! | - | + | ++ | --) unary | postfix
    #  postfix    → primary [ ++ | -- ]
    #  primary    → число | строка | символ | true | false
    #             | IDENT [ ( аргументы ) ]   (вызов функции)
    #             | ( expression )
    # ======================================================================
    def expression(self):
        return self.logic_or()

    def _binary(self, sub, codes, label):
        n = sub()
        while self.cur.code in codes:
            wrap = Node(label)
            wrap.add(n)
            wrap.add(Node(self.cur.value, self._advance()))
            wrap.add(sub())
            n = wrap
        return n

    def logic_or(self):
        return self._binary(self.logic_and, {"O14"}, "<логическое выражение>")

    def logic_and(self):
        return self._binary(self.bit_or, {"O16"}, "<логическое выражение>")

    def bit_or(self):
        return self._binary(self.bit_and, {"O13"}, "<побитовое выражение>")

    def bit_and(self):
        return self._binary(self.equality, {"O15"}, "<побитовое выражение>")

    def equality(self):
        return self._binary(self.relational, {"O24", "O18"}, "<выражение сравнения>")

    def relational(self):
        return self._binary(self.additive, {"O19", "O21", "O20", "O22"},
                            "<выражение сравнения>")

    def additive(self):
        return self._binary(self.term, {"O1", "O4"}, "<арифметическое выражение>")

    def term(self):
        return self._binary(self.unary, {"O7", "O9", "O11"}, "<арифметическое выражение>")

    def unary(self):
        if self.cur.code in {"O17", "O4", "O1", "O2", "O5"}:  # ! - + ++ --
            n = Node("<унарная операция>")
            n.add(Node(self.cur.value, self._advance()))
            n.add(self.unary())
            return n
        return self.postfix()

    def postfix(self):
        n = self.primary()
        if self.cur.code in {"O2", "O5"}:  # x++ / x--
            wrap = Node("<постфикс>")
            wrap.add(n)
            wrap.add(Node(self.cur.value, self._advance()))
            n = wrap
        return n

    def primary(self):
        t = self.cur
        # литералы
        if t.code in ("N1", "N2", "S1", "S2"):
            return Node("<литерал>", self._advance())
        if t.value in ("true", "false"):
            return Node("<логическое значение>", self._advance())
        # ( выражение )
        if t.value == "(":
            n = Node("<выражение в скобках>")
            n.add(self._match_value("(", 13))
            n.add(self.expression())
            n.add(self._match_value(")", 13))
            return n
        # идентификатор: переменная, поле (a.b), или вызов функции
        if t.code == "I3":
            n = Node("<первичное>")
            n.add(Node(t.value, self._advance()))
            # доступ через точку (например Math.abs)
            while self._is_value("."):
                n.add(self._match_value(".", 13))
                n.add(self._match_code("I3", 10))
            # вызов функции
            if self._is_value("("):
                call = Node("<вызов функции>")
                call.add(self._match_value("(", 13))
                if not self._is_value(")"):
                    call.add(self.expression())
                    while self._is_value(","):
                        call.add(self._match_value(",", 13))
                        call.add(self.expression())
                call.add(self._match_value(")", 13))
                n.add(call)
            return n
        raise ParserError(11, t)


