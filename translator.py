"""Единая точка трансляции для консоли, тестов и графического интерфейса."""
from dataclasses import dataclass, field
from typing import Optional
from lexer import Lexer, LexerError
from parser import Parser, Node, ParserError
from semantic import SemanticAnalyzer, SemanticError
from codegen import CodeGenerator


@dataclass
class TranslationResult:
    tokens: list = field(default_factory=list)
    tree: Optional[Node] = None
    symbols: list = field(default_factory=list)
    code: str = ""
    error: Optional[Exception] = None
    stages: list = field(default_factory=list)

    @property
    def success(self):
        return self.error is None and bool(self.code)


def translate(source):
    result = TranslationResult()
    lexer = Lexer(source.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n"))
    analyzer = SemanticAnalyzer()
    try:
        tokens = lexer.tokenize()
        result.stages.append(f"Лексический анализ завершён. Лексем — {len(tokens)-1}")
        result.tree = Parser(tokens).parse()
        result.stages.append("Синтаксический анализ завершён. Дерево построено")
        analyzer.analyze(result.tree)
        result.stages.append(f"Семантический анализ завершён. Символов — {len(analyzer.symbols)}")
        result.code = CodeGenerator().generate(result.tree, analyzer.symbols)
        result.stages.append("Генерация C# завершена")
    except (LexerError, ParserError, SemanticError) as error:
        result.error = error
    except RecursionError:
        result.error = ValueError("Слишком большая глубина вложенности выражений")
    result.tokens = [t for t in lexer.tokens if t.type != "EOF"]
    result.symbols = analyzer.symbols
    return result
