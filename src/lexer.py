<<<<<<< HEAD
import ply.lex as lex

reservadas = {
    'program': 'PROGRAM',
    'integer': 'INTEGER',
    'real': 'REAL',
    'logical': 'LOGICAL',
    'character': 'CHARACTER',
    'double': 'DOUBLE',
    'precision': 'PRECISION',

    'if': 'IF',
    'then': 'THEN',
    'else': 'ELSE',
    'endif': 'ENDIF',

    'do': 'DO',
    'continue': 'CONTINUE',
    'goto': 'GOTO',

    'read': 'READ',
    'write': 'WRITE',
    'print': 'PRINT',

    'end': 'END',
    'stop': 'STOP',
    'call': 'CALL',
    'return': 'RETURN',
    'subroutine': 'SUBROUTINE',
    'function': 'FUNCTION',
    'format': 'FORMAT',
}

tokens = (
    'VAR',
    'INT',
    'REAL_CONST',
    'STRING',

    'ASSIGN',

    'TRUE',
    'FALSE',

    'ADD',
    'SUB',
    'MUL',
    'DIV',
    'POWER',

    'EQ',
    'NE',
    'LT',
    'LE',
    'GT',
    'GE',

    'AND',
    'OR',
    'NOT',

    'LPAREN',
    'RPAREN',
    'COMMA',
    'COLON',
) + tuple(reservadas.values())

t_ADD = r'\+'
t_SUB = r'-'
t_MUL = r'\*'
t_DIV = r'/'
t_ASSIGN = r'='

def t_POWER(t):
    r'\*\*'
    return t


def t_DOT_OPERATOR(t):
    r'\.[Tt][Rr][Uu][Ee]\.|\.[Ff][Aa][Ll][Ss][Ee]\.|\.[Ee][Qq]\.|\.[Nn][Ee]\.|\.[Ll][Tt]\.|\.[Ll][Ee]\.|\.[Gg][Tt]\.|\.[Gg][Ee]\.|\.[Aa][Nn][Dd]\.|\.[Oo][Rr]\.|\.[Nn][Oo][Tt]\.'

    value = t.value.upper()

    operators = {
        '.TRUE.': 'TRUE',
        '.FALSE.': 'FALSE',
        '.EQ.': 'EQ',
        '.NE.': 'NE',
        '.LT.': 'LT',
        '.LE.': 'LE',
        '.GT.': 'GT',
        '.GE.': 'GE',
        '.AND.': 'AND',
        '.OR.': 'OR',
        '.NOT.': 'NOT',
    }

    t.type = operators[value]

    return t

t_LPAREN = r'\('
t_RPAREN = r'\)'
t_COMMA = r','
t_COLON = r':'

def t_REAL_CONST(t):
    r'(\d+\.\d*|\.\d+)([EeDd][+-]?\d+)?|\d+[EeDd][+-]?\d+'

    t.value = float(
        t.value.replace('D', 'E').replace('d', 'e')
    )

    return t

def t_INT(t):
    r'\d+'

    t.value = int(t.value)

    return t

def t_STRING(t):
    r"""'(?:''|[^'])*'|"(?:\"\"|[^"])*" """

    return t

def t_VAR(t):
    r'[a-zA-Z][a-zA-Z0-9_]*'

    t.type = reservadas.get(t.value.lower(), 'VAR')

    return t

def t_COMMENT(t):
    r'![^\n]*'
    pass

t_ignore = ' \t\r'


def t_newline(t):
    r'\n+'

    t.lexer.lineno += len(t.value)


def t_error(t):
    print(
        f"Erro lexico: caractere ilegal "
        f"'{t.value[0]}' na linha {t.lineno}"
    )

    t.lexer.skip(1)

lexer = lex.lex()



if __name__ == '__main__':

    codigo = """
PROGRAM FATORIAL
INTEGER N, I, FAT

PRINT *, 'Introduza um numero inteiro positivo:'
READ *, N

FAT = 1

DO 10 I = 1, N
FAT = FAT * I
10 CONTINUE

PRINT *, 'Fatorial de ', N, ': ', FAT

END
"""

    lexer.input(codigo)

    print("TOKENS ENCONTRADOS:")

    for tok in lexer:
        print(tok)



=======
import ply.lex as lex

reservadas = {
    'program': 'PROGRAM',
    'integer': 'INTEGER',
    'real': 'REAL',
    'logical': 'LOGICAL',
    'character': 'CHARACTER',
    'double': 'DOUBLE',
    'precision': 'PRECISION',

    'if': 'IF',
    'then': 'THEN',
    'else': 'ELSE',
    'endif': 'ENDIF',

    'do': 'DO',
    'continue': 'CONTINUE',
    'goto': 'GOTO',

    'read': 'READ',
    'write': 'WRITE',
    'print': 'PRINT',

    'end': 'END',
    'stop': 'STOP',
    'call': 'CALL',
    'return': 'RETURN',
    'subroutine': 'SUBROUTINE',
    'function': 'FUNCTION',
    'format': 'FORMAT',
}

tokens = (
    'VAR',
    'INT',
    'REAL_CONST',
    'STRING',

    'ASSIGN',

    'TRUE',
    'FALSE',

    'ADD',
    'SUB',
    'MUL',
    'DIV',
    'POWER',

    'EQ',
    'NE',
    'LT',
    'LE',
    'GT',
    'GE',

    'AND',
    'OR',
    'NOT',

    'LPAREN',
    'RPAREN',
    'COMMA',
    'COLON',
) + tuple(reservadas.values())

t_ADD = r'\+'
t_SUB = r'-'
t_MUL = r'\*'
t_DIV = r'/'
t_ASSIGN = r'='

def t_POWER(t):
    r'\*\*'
    return t


def t_DOT_OPERATOR(t):
    r'\.[Tt][Rr][Uu][Ee]\.|\.[Ff][Aa][Ll][Ss][Ee]\.|\.[Ee][Qq]\.|\.[Nn][Ee]\.|\.[Ll][Tt]\.|\.[Ll][Ee]\.|\.[Gg][Tt]\.|\.[Gg][Ee]\.|\.[Aa][Nn][Dd]\.|\.[Oo][Rr]\.|\.[Nn][Oo][Tt]\.'

    value = t.value.upper()

    operators = {
        '.TRUE.': 'TRUE',
        '.FALSE.': 'FALSE',
        '.EQ.': 'EQ',
        '.NE.': 'NE',
        '.LT.': 'LT',
        '.LE.': 'LE',
        '.GT.': 'GT',
        '.GE.': 'GE',
        '.AND.': 'AND',
        '.OR.': 'OR',
        '.NOT.': 'NOT',
    }

    t.type = operators[value]

    return t

t_LPAREN = r'\('
t_RPAREN = r'\)'
t_COMMA = r','
t_COLON = r':'

def t_REAL_CONST(t):
    r'(\d+\.\d*|\.\d+)([EeDd][+-]?\d+)?|\d+[EeDd][+-]?\d+'

    t.value = float(
        t.value.replace('D', 'E').replace('d', 'e')
    )

    return t

def t_INT(t):
    r'\d+'

    t.value = int(t.value)

    return t

def t_STRING(t):
    r"""'(?:''|[^'])*'|"(?:\"\"|[^"])*" """

    return t

def t_VAR(t):
    r'[a-zA-Z][a-zA-Z0-9_]*'

    t.type = reservadas.get(t.value.lower(), 'VAR')

    return t

def t_COMMENT(t):
    r'![^\n]*'
    pass

t_ignore = ' \t\r'


def t_newline(t):
    r'\n+'

    t.lexer.lineno += len(t.value)


def t_error(t):
    print(
        f"Erro lexico: caractere ilegal "
        f"'{t.value[0]}' na linha {t.lineno}"
    )

    t.lexer.skip(1)

lexer = lex.lex()

'''
ISTO É UM TESTE DO Q O STOR POS NO PROJETO
SE QUISEREM TESTAR TIREM COMO COMENTARIO E RODEM QUE VAI DAR OS TOKENS Q TEM NESTE CODIGO
OBRIGADO
if __name__ == '__main__':

    codigo = """
PROGRAM FATORIAL
INTEGER N, I, FAT

PRINT *, 'Introduza um numero inteiro positivo:'
READ *, N

FAT = 1

DO 10 I = 1, N
FAT = FAT * I
10 CONTINUE

PRINT *, 'Fatorial de ', N, ': ', FAT

END
"""

    lexer.input(codigo)

    print("TOKENS ENCONTRADOS:")

    for tok in lexer:
        print(tok)


'''
>>>>>>> 2d83c5c5bda7d7e4d01a66b60eb60ba5c928200b
