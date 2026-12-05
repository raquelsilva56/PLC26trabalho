"""
Análise sintática (ply.yacc).

Só valida a estrutura do programa e constrói a AST. NÃO faz verificações
semânticas (declarações, tipos, labels): isso é feito a seguir, em cima desta
AST. parse(texto) devolve a AST; 
Se o programa estiver mal formado levanta ErroSintatico (um ValueError, como no calc.py do professor), com a linha, a
coluna e a linha de código onde o erro foi detetado.

Formato da AST(recurso a IA para fazer a tabela em forma de comentário)
--------------
programa  = ('programa', [unidade, ...])
unidade   = ('program',    linha, nome, decls, stmts)
          | ('function',   linha, nome, tipo, params, decls, stmts)
          | ('subroutine', linha, nome, params, decls, stmts)
decl      = ('decl', linha, tipo, [(nome, dimensao|None), ...])
stmt      = ('stmt', label|None, linha, cmd)

cmd       = ('assign', lvalue, expr)
          | ('print', [expr, ...])            | ('read', [lvalue, ...])
          | ('if', cond, stmts_then, stmts_else)          # IF ... THEN ... ENDIF
          | ('logif', cond, cmd)                          # IF (cond) cmd
          | ('do', label_fim, var, ini, fim, passo|None, None)
          | ('goto', label) | ('call', nome, [expr, ...])
          | ('continue',) | ('stop',) | ('return',)

lvalue    = ('var', nome) | ('ref', nome, [expr])          # X  ou  NUMS(I)
expr      = ('int', v) | ('real', v) | ('str', s) | ('bool', b)
          | ('var', nome) | ('ref', nome, [expr, ...])     # array OU chamada
          | ('bin', op, esq, dir) | ('neg', e) | ('not', e)

tipo      = 'INTEGER' | 'REAL' | 'DOUBLE' | 'LOGICAL' | 'CHARACTER'

Notas
-----
-Nomes e operadores vêm em MAIÚSCULAS ('x' -> 'X', '.eq.' -> '.EQ.').
-NUMS(I) e MOD(A, B) têm a mesma sintaxe, por isso ambos saem como
  ('ref', nome, args): quem decide se é array, intrínseca ou FUNCTION é a
  tabela de símbolos, na análise semântica.
-O ciclo DO sai só com o cabeçalho (o último elemento, o corpo, é None). O
  parser não consegue emparelhar o DO com o label onde termina, porque teria
  de lembrar um número visto antes (não é livre de contexto). As instruções
  do ciclo ficam a seguir ao DO, na mesma lista, até ao stmt com esse label.
-Não se aceita 'STOP n', GOTO computado nem 'END IF' (duas palavras).
"""
import sys
import ply.yacc as yacc

from lexer import tokens, lexer


class ErroSintatico(ValueError):
    pass


#O ply lê do MENOR para o MAIOR, por isso OR fica em cima.
# left agrupa à esquerda (a-b-c = (a-b)-c); right à direita (a**b**c = a**(b**c)).
#nonassoc proíbe encadear: A .LT. B .LT. C não é válido.
precedence = (
    ('left', 'OR'),
    ('left', 'AND'),
    ('right', 'NOT'),
    ('nonassoc', 'EQ', 'NE', 'LT', 'LE', 'GT', 'GE'),
    ('left', 'ADD', 'SUB'),
    ('left', 'MUL', 'DIV'),
    ('right', 'UMINUS'),   #não é um token: serve só para o %prec do '-' unário
    ('right', 'POWER'),    #-2**2 = -(2**2)
)

start = "programa"


def p_programa(p):
    """
    programa : unidades
    """
    p[0] = ("programa", p[1])


def p_unidades(p):
    """
    unidades : unidades unidade
             | unidade
    """
    p[0] = [p[1]] if len(p) == 2 else p[1] + [p[2]]


def p_unidade_program(p):
    """
    unidade : PROGRAM VAR decls stmts END
    """
    p[0] = ("program", p.lineno(1), p[2].upper(), p[3], p[4])


def p_unidade_function(p):
    """
    unidade : tipo FUNCTION VAR params decls stmts END
    """
    p[0] = ("function", p.lineno(2), p[3].upper(), p[1], p[4], p[5], p[6])


def p_unidade_subroutine(p):
    """
    unidade : SUBROUTINE VAR params decls stmts END
    """
    p[0] = ("subroutine", p.lineno(1), p[2].upper(), p[3], p[4], p[5])


def p_params(p):
    """
    params : LPAREN lista_ids RPAREN
           | LPAREN RPAREN
           | empty
    """
    p[0] = p[2] if len(p) == 4 else []


def p_lista_ids(p):
    """
    lista_ids : VAR
              | lista_ids COMMA VAR
    """
    p[0] = [p[1].upper()] if len(p) == 2 else p[1] + [p[3].upper()]


#as declarações vêm antes das instruções executáveis
def p_decls(p):
    """
    decls : decls decl
          | empty
    """
    p[0] = p[1] + [p[2]] if len(p) == 3 else []


def p_decl(p):
    """
    decl : tipo declaradores
    """
    p[0] = ("decl", p.lineno(1), p[1], p[2])


#CHARACTER*n: aceita-se a sintaxe mas o comprimento n não é guardado
def p_tipo(p):
    """
    tipo : INTEGER
         | REAL
         | LOGICAL
         | CHARACTER
         | CHARACTER MUL INT
         | DOUBLE PRECISION
    """
    p[0] = p.slice[1].type      #'INTEGER', 'REAL', 'LOGICAL', 'CHARACTER' OU 'DOUBLE'


def p_declaradores(p):
    """
    declaradores : declarador
                 | declaradores COMMA declarador
    """
    p[0] = [p[1]] if len(p) == 2 else p[1] + [p[3]]


def p_declarador(p):
    """
    declarador : VAR
               | VAR LPAREN INT RPAREN
    """
    p[0] = (p[1].upper(), p[3] if len(p) == 5 else None)


def p_stmts(p):
    """
    stmts : stmts stmt
          | empty
    """
    p[0] = p[1] + [p[2]] if len(p) == 3 else []


#Uma instrução pode ter um label à frente: 10 CONTINUE
def p_stmt_com_label(p):
    """
    stmt : INT cmd
    """
    p[0] = ("stmt", p[1], p.lineno(1), p[2])


def p_stmt(p):
    """
    stmt : cmd
    """
    p[0] = ("stmt", None, p.lineno(1), p[1])


def p_cmd(p):
    """
    cmd : cmd_simples
        | cmd_if
        | cmd_do
    """
    p[0] = p[1]


#"simples" = pode ser o corpo de um IF lógico: IF (c) GOTO 20
def p_cmd_simples(p):
    """
    cmd_simples : atribuicao
                | cmd_print
                | cmd_read
                | cmd_goto
                | cmd_call
    """
    p[0] = p[1]


def p_cmd_simples_kw(p):
    """
    cmd_simples : CONTINUE
                | STOP
                | RETURN
    """
    p[0] = (p.slice[1].type.lower(),)


def p_atribuicao(p):
    """
    atribuicao : lvalue ASSIGN expr
    """
    p[0] = ("assign", p[1], p[3])


def p_lvalue_var(p):
    """
    lvalue : VAR
    """
    p[0] = ("var", p[1].upper())


def p_lvalue_elem(p):
    """
    lvalue : VAR LPAREN expr RPAREN
    """
    p[0] = ("ref", p[1].upper(), [p[3]])


def p_cmd_print(p):
    """
    cmd_print : PRINT MUL COMMA lista_expr
              | PRINT MUL
              | WRITE LPAREN MUL COMMA MUL RPAREN lista_expr
    """
    if len(p) == 5:
        p[0] = ("print", p[4])
    elif len(p) == 3:
        p[0] = ("print", [])
    else:
        p[0] = ("print", p[7])


def p_cmd_read(p):
    """
    cmd_read : READ MUL COMMA lista_lvalue
    """
    p[0] = ("read", p[4])


def p_cmd_goto(p):
    """
    cmd_goto : GOTO INT
    """
    p[0] = ("goto", p[2])


def p_cmd_call(p):
    """
    cmd_call : CALL VAR LPAREN args RPAREN
             | CALL VAR LPAREN RPAREN
             | CALL VAR
    """
    p[0] = ("call", p[2].upper(), p[4] if len(p) == 6 else [])


def p_lista_expr(p):
    """
    lista_expr : expr
               | lista_expr COMMA expr
    """
    p[0] = [p[1]] if len(p) == 2 else p[1] + [p[3]]


def p_lista_lvalue(p):
    """
    lista_lvalue : lvalue
                 | lista_lvalue COMMA lvalue
    """
    p[0] = [p[1]] if len(p) == 2 else p[1] + [p[3]]


#IF em bloco, sempre fechado por ENDIF, e IF lógico com uma só instrução
#simples: não há "dangling else", porque cada ELSE pertence ao IF...THEN
#aberto mais recente
def p_cmd_if_bloco(p):
    """
    cmd_if : IF LPAREN expr RPAREN THEN stmts ENDIF
           | IF LPAREN expr RPAREN THEN stmts ELSE stmts ENDIF
    """
    p[0] = ("if", p[3], p[6], [] if len(p) == 8 else p[8])


def p_cmd_if_logico(p):
    """
    cmd_if : IF LPAREN expr RPAREN cmd_simples
    """
    p[0] = ("logif", p[3], p[5])


# só o cabeçalho: o corpo (último elemento) fica a None
def p_cmd_do(p):
    """
    cmd_do : DO INT VAR ASSIGN expr COMMA expr
           | DO INT VAR ASSIGN expr COMMA expr COMMA expr
    """
    p[0] = ("do", p[2], p[3].upper(), p[5], p[7], p[9] if len(p) == 10 else None, None)


def p_expr_bin(p):
    """
    expr : expr ADD expr
         | expr SUB expr
         | expr MUL expr
         | expr DIV expr
         | expr POWER expr
         | expr EQ expr
         | expr NE expr
         | expr LT expr
         | expr LE expr
         | expr GT expr
         | expr GE expr
         | expr AND expr
         | expr OR expr
    """
    p[0] = ("bin", p[2].upper(), p[1], p[3])#('bin', '+', ('int', 2), ('var', 'X'))


def p_expr_uminus(p):
    """
    expr : SUB expr %prec UMINUS
    """
    p[0] = ("neg", p[2])


def p_expr_uplus(p):
    """
    expr : ADD expr %prec UMINUS
    """
    p[0] = p[2]


def p_expr_not(p):
    """
    expr : NOT expr
    """
    p[0] = ("not", p[2])


def p_expr_parenteses(p):
    """
    expr : LPAREN expr RPAREN
    """
    p[0] = p[2]


def p_expr_int(p):
    """
    expr : INT
    """
    p[0] = ("int", p[1])


def p_expr_real(p):
    """
    expr : REAL_CONST
    """
    p[0] = ("real", p[1])


#Tira as aspas e desfaz as aspas duplicadas ('' -> ')
def p_expr_string(p):
    """
    expr : STRING
    """
    delim = p[1][0]
    p[0] = ("str", p[1][1:-1].replace(delim * 2, delim))


def p_expr_logico(p):
    """
    expr : TRUE
         | FALSE
    """
    p[0] = ("bool", p.slice[1].type == "TRUE")


def p_expr_var(p):
    """
    expr : VAR
    """
    p[0] = ("var", p[1].upper())


#Array ou chamada de função: a semântica decide
def p_expr_ref(p):
    """
    expr : VAR LPAREN args RPAREN
    """
    p[0] = ("ref", p[1].upper(), p[3])


def p_args(p):
    """
    args : expr
         | args COMMA expr
    """
    p[0] = [p[1]] if len(p) == 2 else p[1] + [p[3]]


def p_empty(p):
    """
    empty :
    """
    pass


# ---------------------------------------------------------------------------
#Erros sintáticos: linha, coluna, a linha de código e o que poderia seguir-se.
#Para no primeiro erro (sem token de fim de linha não há ponto seguro para
#retomar a análise).
# ---------------------------------------------------------------------------
_NOMES = {
    'VAR': 'identificador', 'INT': 'constante inteira', 'REAL_CONST': 'constante real',
    'STRING': 'texto', '$end': 'fim de ficheiro',
    'ASSIGN': "'='", 'LPAREN': "'('", 'RPAREN': "')'", 'COMMA': "','",
    'ADD': "'+'", 'SUB': "'-'", 'MUL': "'*'", 'DIV': "'/'", 'POWER': "'**'",
    'EQ': '.EQ.', 'NE': '.NE.', 'LT': '.LT.', 'LE': '.LE.', 'GT': '.GT.', 'GE': '.GE.',
    'AND': '.AND.', 'OR': '.OR.', 'NOT': '.NOT.', 'TRUE': '.TRUE.', 'FALSE': '.FALSE.',
}

_fonte = ""


def p_error(p):
    #Só se listam os tokens que o parser consegue consumir (shift) neste estado:
    #os de redução (valor <= 0 na tabela) são um conjunto e enganariam.
    esperados = []
    try:
        acoes = parser.action[parser.statestack[-1]]
        esperados = sorted({_NOMES.get(t, t) for t, a in acoes.items() if a > 0})
    except (NameError, AttributeError, IndexError, KeyError):
        pass
    dica = ""
    if esperados:
        dica = "\n  Poderia seguir-se: " + ", ".join(esperados[:12]) + (", ..." if len(esperados) > 12 else "")

    if p is None:
        linha = _fonte.count("\n") + 1
        raise ErroSintatico(f"Erro sintático na linha {linha}: fim de ficheiro inesperado "
                            f"(falta um END, ENDIF ou outro fecho?){dica}")

    inicio = _fonte.rfind("\n", 0, p.lexpos) + 1
    fim = _fonte.find("\n", p.lexpos)
    fim = len(_fonte) if fim == -1 else fim
    coluna = p.lexpos - inicio + 1
    texto = _fonte[inicio:fim].rstrip("\r")
    raise ErroSintatico(f"Erro sintático na linha {p.lineno}, coluna {coluna}: "
                        f"token inesperado '{p.value}' ({_NOMES.get(p.type, p.type)})\n"
                        f"  {texto}\n  {' ' * (coluna - 1)}^{dica}")


def construir_parser(debug=False):
    """debug=True escreve parser.out e mostra os conflitos da gramática."""
    return yacc.yacc(module=sys.modules[__name__], debug=debug, write_tables=False,
                     errorlog=None if debug else yacc.NullLogger())


parser = construir_parser()


def parse(text):
    global _fonte
    _fonte = text
    lx = lexer.clone()
    lx.lineno = 1
    return parser.parse(text, lexer=lx, tracking=True)


if __name__ == "__main__":
    import os
    from pprint import pprint
    files = sorted(f for f in os.listdir() if f.endswith('.f'))
    for filename in files:
        with open(filename, 'r') as f:
            data = f.read()
            try:
                result = parse(data)
                print(f"Result for {filename}:")
                pprint(result, width=100)
            except ValueError as e:
                print(f"Error parsing {filename}: {e}")