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
    r"""'(?:''|[^'])*'|"(?:\"\"|[^"])*\""""
    return t

def t_VAR(t):
    r'[a-zA-Z][a-zA-Z0-9_]*'

    t.type = reservadas.get(t.value.lower(), 'VAR')

    return t

def t_COMMENT_LINE(t):
    r'^[cC*][^\n]*'
    pass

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

lexer = lex.lex(reflags=lex.re.VERBOSE | lex.re.MULTILINE)



if __name__ == '__main__':

    codigo = """
! TESTE 1 - PROGRAMA SIMPLES

PROGRAM HELLO
PRINT *, 'Ola, Mundo!'
END


! TESTE 2 - DECLARACOES E NUMEROS

PROGRAM TESTE_NUMEROS
INTEGER N, I
REAL X, Y

N = 10
I = 25
X = 3.14
Y = 2.5E3

END


! TESTE 3 - OPERADORES ARITMETICOS

PROGRAM TESTE_ARITMETICA

INTEGER A, B, C

A = 10 + 5
B = 20 - 3
C = A * B
A = C / 2
B = A ** 2

END


! TESTE 4 - OPERADORES RELACIONAIS E LOGICOS

PROGRAM TESTE_LOGICA

LOGICAL A, B

A = .TRUE.
B = .FALSE.

IF (A .AND. B) THEN
    PRINT *, 'AND'
ENDIF

IF (A .OR. B) THEN
    PRINT *, 'OR'
ENDIF

IF (.NOT. A) THEN
    PRINT *, 'NOT'
ENDIF

IF (A .EQ. B) THEN
    PRINT *, 'EQ'
ENDIF

IF (A .NE. B) THEN
    PRINT *, 'NE'
ENDIF

IF (A .LT. B) THEN
    PRINT *, 'LT'
ENDIF

IF (A .LE. B) THEN
    PRINT *, 'LE'
ENDIF

IF (A .GT. B) THEN
    PRINT *, 'GT'
ENDIF

IF (A .GE. B) THEN
    PRINT *, 'GE'
ENDIF

END


! TESTE 5 - CICLOS E SALTOS

PROGRAM TESTE_CICLOS

INTEGER I, N

N = 10

DO 20 I = 1, N
    PRINT *, I
20 CONTINUE

GOTO 20

END


! TESTE 6 - CONDICOES IF, ELSE E ENDIF

PROGRAM TESTE_CONDICOES

INTEGER N

N = 5

IF (N .EQ. 5) THEN
    PRINT *, 'Igual a cinco'
ELSE
    PRINT *, 'Diferente de cinco'
ENDIF

END


! TESTE 7 - STRINGS

PROGRAM TESTE_STRINGS

PRINT *, 'Ola, Mundo!'
PRINT *, "Teste de strings"
PRINT *, 'Texto com ! no meio'

END


! TESTE 8 - MAIUSCULAS E MINUSCULAS

program teste_minusculas

integer numero
logical resultado

numero = 10
resultado = .true.

if (resultado .and. numero .gt. 5) then
    print *, 'Funcionou'
endif

end
"""

    lexer.lineno = 1
    lexer.input(codigo)

    print("========== TOKENS ENCONTRADOS ==========")

    for tok in lexer:
        print(tok)

    print("========== FIM DOS TESTES ==========")
