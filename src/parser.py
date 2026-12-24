"""
O texto todo depois eu ponho no relatorio, aqui é so para entenderem oq fiz

Compilador de Fortran 77 para a EWVM, com ply.lex e ply.yacc.

Segue o estilo do calc.py do professor (tradução dirigida pela sintaxe): não há
AST nem passes separados. Cada regra da gramática calcula, na sua ação, o
código EWVM correspondente (uma lista de instruções, como strings) e as
verificações semânticas são feitas ao mesmo tempo, com a tabela de símbolos
guardada em p.parser.estado.

  expr       ->  tuplo (tipo, codigo, endereco, array)
                   tipo      'INTEGER', 'REAL', 'DOUBLE', 'LOGICAL', 'CHARACTER'
                             (ou None se já houve um erro nesta expressão)
                   codigo    instruções que deixam o VALOR no topo da pilha
                   endereco  instruções que deixam o ENDEREÇO no topo da pilha
                             (só se a expressão for uma variável ou A(i);
                             serve para a passagem de argumentos por referência)
                   array     nome do array se a expressão é um array inteiro
  cmd, stmt  ->  lista de instruções
  unidade    ->  guarda o código em estado['codigo'][nome]

Memória: todas as variáveis de todas as unidades ficam numa zona global (gp),
cada uma com uma posição fixa; o Fortran 77 não tem recursão, por isso isto
chega. Um array com n elementos ocupa n posições seguidas (A(i) está em
base + i - 1). Os parâmetros de uma unidade guardam o ENDEREÇO do argumento
(passagem por referência); o chamador escreve esses endereços antes do CALL.
O valor de uma FUNCTION fica numa posição própria (a variável com o nome da
função, CONVRT = VAL) que o chamador lê depois do CALL.

Decisões: todas as variáveis têm de ser declaradas (sem tipos implícitos);
uma FUNCTION tem de ser declarada, com o seu tipo, na unidade que a chama
(como em INTEGER CONVRT no PROGRAM do enunciado); só se aceita ENDIF.
"""
import sys
import ply.yacc as yacc

from lexer import tokens, lexer


class ErroSintatico(ValueError):
    pass


class ErroSemantico(ValueError):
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

NUMERICOS = ['INTEGER', 'REAL', 'DOUBLE']
REAIS = ['REAL', 'DOUBLE']
#funções intrínsecas: nome -> nº de argumentos
INTRINSECAS = {'MOD': 2, 'ABS': 1, 'SQRT': 1, 'MAX': 2, 'MIN': 2}

ARIT_INT = {'+': 'ADD', '-': 'SUB', '*': 'MUL', '/': 'DIV'}
ARIT_REAL = {'+': 'FADD', '-': 'FSUB', '*': 'FMUL', '/': 'FDIV'}
REL_INT = {'.EQ.': ['EQUAL'], '.NE.': ['EQUAL', 'NOT'], '.LT.': ['INF'],
           '.LE.': ['INFEQ'], '.GT.': ['SUP'], '.GE.': ['SUPEQ']}
REL_REAL = {'.EQ.': ['EQUAL'], '.NE.': ['EQUAL', 'NOT'], '.LT.': ['FINF'],
            '.LE.': ['FINFEQ'], '.GT.': ['FSUP'], '.GE.': ['FSUPEQ']}


# ---------------------------------------------------------------------------
# Estado da compilação (p.parser.estado) e funções auxiliares
# ---------------------------------------------------------------------------
def novo_estado():
    return {
        'erros': [],          # pares (linha, mensagem)
        'unidades': {},       # nome -> {tipo_unidade, tipo, params, tab, linha}
        'ordem': [],          # nomes das unidades pela ordem do ficheiro
        'codigo': {},         # nome -> código da unidade
        'slots': [],          # tipo de cada posição global (para a inicializar)
        'param_slots': {},    # nome da unidade -> posições dos seus parâmetros
        'ret_slots': {},      # nome da FUNCTION -> posição do valor devolvido
        'chamadas': [],       # CALL e chamadas de FUNCTION, verificadas no fim
        'n_labels': 0,
        # unidade em análise
        'unidade': None, 'tipo_unidade': None, 'tab': {}, 'params': [],
        'labels': {}, 'gotos': [], 'do_stack': [],
    }


def erro(E, linha, msg):
    E['erros'].append((linha, f"Erro semântico na linha {linha}: {msg}"))


def novo_slot(E, tipo):
    E['slots'].append(tipo)
    return len(E['slots']) - 1


def novo_label(E):
    E['n_labels'] += 1
    return f"A_{E['n_labels']}"


def label_fortran(E, n):
    return f"L_{E['unidade']}_{n}"          #os labels do Fortran são por unidade


def label_unidade(nome, tipo_unidade):
    return ("FUN_" if tipo_unidade == 'function' else "SUB_") + nome


def slot_param(E, nome, i):
    """Posição do i-ésimo parâmetro da unidade 'nome' (criada à primeira vez que é pedida,
    porque o chamador pode aparecer antes da definição)."""
    lista = E['param_slots'].setdefault(nome, [])
    while len(lista) <= i:
        lista.append(novo_slot(E, 'INTEGER'))
    return lista[i]


def slot_ret(E, nome, tipo):
    if nome not in E['ret_slots']:
        E['ret_slots'][nome] = novo_slot(E, tipo)
    return E['ret_slots'][nome]


def val(E, e, linha):
    """(tipo, codigo) de uma expressão; um array inteiro só pode ser argumento."""
    tipo, cod, end, arr = e
    if arr:
        erro(E, linha, f"o array '{arr}' tem de ser usado com índice")
        return None, cod
    return tipo, cod


def converter(cod, de, para):
    if de == 'INTEGER' and para in REAIS:
        return cod + ['ITOF']
    if de in REAIS and para == 'INTEGER':
        return cod + ['FTOI']
    return cod


def constante_int(cod):
    """Valor, se o código for só 'PUSHI k'."""
    if len(cod) == 1 and cod[0].startswith('PUSHI '):
        return int(cod[0][6:])
    return None


def texto_vm(s):
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


# ---------------------------------------------------------------------------
# Programa e unidades
# ---------------------------------------------------------------------------
def p_programa(p):
    """
    programa : unidades
    """
    E = p.parser.estado
    if not any(u['tipo_unidade'] == 'program' for u in E['unidades'].values()):
        erro(E, 1, "falta a unidade PROGRAM")
    verificar_chamadas(E)
    if E['erros']:
        E['erros'].sort()
        raise ErroSemantico("\n".join(m for (_, m) in E['erros']))
    p[0] = montar(E)


def p_unidades(p):
    """
    unidades : unidades unidade
             | unidade
    """
    pass


def p_cab_program(p):
    """
    cab_program : PROGRAM VAR
    """
    p[0] = abrir_unidade(p.parser.estado, 'program', p[2].upper(), None, [], p.lineno(1))


def p_cab_function(p):
    """
    cab_function : tipo FUNCTION VAR params
    """
    p[0] = abrir_unidade(p.parser.estado, 'function', p[3].upper(), p[1], p[4], p.lineno(2))


def p_cab_subroutine(p):
    """
    cab_subroutine : SUBROUTINE VAR params
    """
    p[0] = abrir_unidade(p.parser.estado, 'subroutine', p[2].upper(), None, p[3], p.lineno(1))


def abrir_unidade(E, tipo_unidade, nome, tipo, params, linha):
    if nome in E['unidades']:
        erro(E, linha, f"a unidade '{nome}' já foi definida")
    E['unidades'][nome] = {'tipo_unidade': tipo_unidade, 'tipo': tipo, 'params': params,
                           'tab': {}, 'linha': linha}
    E['unidade'], E['tipo_unidade'], E['params'] = nome, tipo_unidade, params
    E['tab'] = E['unidades'][nome]['tab']
    E['labels'], E['gotos'], E['do_stack'] = {}, [], []
    return nome


def p_unidade(p):
    """
    unidade : cab_program decls fim_decls stmts END
            | cab_function decls fim_decls stmts END
            | cab_subroutine decls fim_decls stmts END
    """
    E = p.parser.estado
    nome, codigo = p[1], p[4]
    u = E['unidades'][nome]
    # DO sem o seu CONTINUE
    for d in E['do_stack']:
        erro(E, d['linha'], f"o ciclo DO não termina: falta a instrução '{d['label']} CONTINUE'")
    # GOTO para labels que existem
    for (n, linha) in E['gotos']:
        if n not in E['labels']:
            erro(E, linha, f"GOTO para o label {n}, que não existe")
    if u['tipo_unidade'] == 'program':
        codigo = codigo + ['STOP']
    else:
        codigo = [label_unidade(nome, u['tipo_unidade']) + ':'] + codigo + ['RETURN']
    E['codigo'][nome] = codigo
    E['ordem'].append(nome)
    p[0] = nome


def p_fim_decls(p):
    """
    fim_decls : empty
    """
    # reduz-se mesmo antes da 1ª instrução: as declarações já estão todas
    E = p.parser.estado
    u = E['unidades'][E['unidade']]
    for x in E['params']:
        if x not in E['tab']:
            erro(E, u['linha'], f"o parâmetro '{x}' de '{E['unidade']}' não tem declaração de tipo")
    if u['tipo_unidade'] == 'function' and E['unidade'] not in E['tab']:
        E['tab'][E['unidade']] = {'tipo': u['tipo'], 'dim': None, 'linha': u['linha'], 'param': False,
                                  'slot': slot_ret(E, E['unidade'], u['tipo'])}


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


# ---------------------------------------------------------------------------
# Declarações: reservam as posições de memória
# ---------------------------------------------------------------------------
def p_decls(p):
    """
    decls : decls decl
          | empty
    """
    pass


def p_decl(p):
    """
    decl : tipo declaradores
    """
    E = p.parser.estado
    linha = p.lineno(1)
    nome_u = E['unidade']
    u = E['unidades'][nome_u]
    for (nome, dim) in p[2]:
        if nome == nome_u and u['tipo_unidade'] == 'function':
            # INTEGER CONVRT dentro da própria função: é o valor de retorno
            E['tab'][nome] = {'tipo': p[1], 'dim': None, 'linha': linha, 'param': False,
                              'slot': slot_ret(E, nome, p[1])}
            continue
        if nome in E['tab']:
            erro(E, linha, f"'{nome}' já foi declarado na linha {E['tab'][nome]['linha']}")
            continue
        if nome in E['params']:
            slot = slot_param(E, nome_u, E['params'].index(nome))
            E['tab'][nome] = {'tipo': p[1], 'dim': dim, 'linha': linha, 'param': True, 'slot': slot}
        else:
            slot = novo_slot(E, p[1])
            for _ in range((dim or 1) - 1):        # array: posições seguidas
                novo_slot(E, p[1])
            E['tab'][nome] = {'tipo': p[1], 'dim': dim, 'linha': linha, 'param': False, 'slot': slot}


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


# ---------------------------------------------------------------------------
# Instruções
# ---------------------------------------------------------------------------
def p_stmts(p):
    """
    stmts : stmts stmt
          | empty
    """
    p[0] = p[1] + p[2] if len(p) == 3 else []


#Instrução com label (10 CONTINUE): é aqui que se fecham os DO que acabam nesse label
def p_stmt_com_label(p):
    """
    stmt : INT cmd
    """
    E = p.parser.estado
    label, cmd, linha = p[1], p[2], p.lineno(1)
    if label in E['labels']:
        erro(E, linha, f"o label {label} já foi definido na linha {E['labels'][label]}")
    E['labels'][label] = linha
    codigo = [label_fortran(E, label) + ':'] + cmd

    pilha = E['do_stack']
    if any(d['label'] == label for d in pilha) and pilha[-1]['label'] != label:
        erro(E, linha, f"ciclos DO mal aninhados: o label {label} fecha um DO "
                       f"antes de terminar o DO interior")
        while pilha[-1]['label'] != label:
            pilha.pop()
    while pilha and pilha[-1]['label'] == label:
        d = pilha.pop()
        if cmd != []:        # CONTINUE não gera código, por isso "[]" quer dizer CONTINUE
            erro(E, linha, f"o ciclo DO {label} tem de terminar numa instrução CONTINUE")
        codigo += d['fim']
    p[0] = codigo


def p_stmt(p):
    """
    stmt : cmd
    """
    p[0] = p[1]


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


def p_cmd_continue(p):
    """
    cmd_simples : CONTINUE
    """
    p[0] = []


def p_cmd_stop(p):
    """
    cmd_simples : STOP
    """
    p[0] = ['STOP']


def p_cmd_return(p):
    """
    cmd_simples : RETURN
    """
    E = p.parser.estado
    p[0] = ['STOP'] if E['tipo_unidade'] == 'program' else ['RETURN']


# --- atribuição, variáveis e arrays ---------------------------------------
def p_lvalue_var(p):
    """
    lvalue : VAR
    """
    p[0] = ('var', p[1].upper(), None, p.lineno(1))


def p_lvalue_elem(p):
    """
    lvalue : VAR LPAREN expr RPAREN
    """
    p[0] = ('elem', p[1].upper(), p[3], p.lineno(1))


def resolver_lvalue(E, lv):
    """(tipo, prefixo, sufixo): o código de guardar um valor V em lv é prefixo + V + sufixo."""
    modo, nome, indice, linha = lv
    s = E['tab'].get(nome)
    if s is None:
        erro(E, linha, f"a variável '{nome}' não foi declarada")
        return None, [], []
    if modo == 'var':
        if s['dim'] is not None:
            erro(E, linha, f"o array '{nome}' tem de ser usado com índice")
            return None, [], []
        if s['param']:
            return s['tipo'], [f"PUSHG {s['slot']}", "PUSHI 0"], ["STOREN"]
        return s['tipo'], [], [f"STOREG {s['slot']}"]
    end = endereco_elemento(E, nome, s, indice, linha)
    if end is None:
        return None, [], []
    return s['tipo'], end, ["STOREN"]


def endereco_elemento(E, nome, s, indice, linha):
    """Código que empilha (endereço do array, índice-1), ou None se houver erro."""
    if s['dim'] is None:
        erro(E, linha, f"'{nome}' não é um array nem uma FUNCTION")
        return None
    t, cod = val(E, indice, linha)
    if t is None:
        return None
    if t != 'INTEGER':
        erro(E, linha, f"o índice do array '{nome}' tem de ser INTEGER (é {t})")
        return None
    k = constante_int(cod)
    if k is not None and not 1 <= k <= s['dim']:
        erro(E, linha, f"índice {k} fora dos limites do array '{nome}' (1..{s['dim']})")
        return None
    base = [f"PUSHG {s['slot']}"] if s['param'] else ["PUSHGP", f"PUSHI {s['slot']}", "PADD"]
    return base + cod + ["PUSHI 1", "SUB"]


def p_atribuicao(p):
    """
    atribuicao : lvalue ASSIGN expr
    """
    E = p.parser.estado
    lv, linha = p[1], p[1][3]
    t_dest, prefixo, sufixo = resolver_lvalue(E, lv)
    t_val, cod = val(E, p[3], linha)
    if t_dest is None or t_val is None:
        p[0] = []
        return
    if t_dest != t_val and not (t_dest in NUMERICOS and t_val in NUMERICOS):
        erro(E, linha, f"não se pode atribuir {t_val} a '{lv[1]}', que é {t_dest}")
        p[0] = []
        return
    p[0] = prefixo + converter(cod, t_val, t_dest) + sufixo


# --- PRINT / READ -----------------------------------------------------------
def p_cmd_print(p):
    """
    cmd_print : PRINT MUL COMMA lista_expr
              | PRINT MUL
              | WRITE LPAREN MUL COMMA MUL RPAREN lista_expr
    """
    E = p.parser.estado
    linha = p.lineno(1)
    itens = p[4] if len(p) == 5 else p[7] if len(p) == 8 else []
    cod = []
    for e in itens:
        t, c = val(E, e, linha)
        cod += c
        if t == 'CHARACTER':
            cod.append("WRITES")
        elif t in REAIS:
            cod.append("WRITEF")
        elif t == 'LOGICAL':               # o Fortran escreve T ou F
            falso, fim = novo_label(E), novo_label(E)
            cod += [f"JZ {falso}", 'PUSHS "T"', "WRITES", f"JUMP {fim}",
                    f"{falso}:", 'PUSHS "F"', "WRITES", f"{fim}:"]
        elif t == 'INTEGER':
            cod.append("WRITEI")
    p[0] = cod + ["WRITELN"]


def p_cmd_read(p):
    """
    cmd_read : READ MUL COMMA lista_lvalue
    """
    E = p.parser.estado
    cod = []
    for lv in p[4]:
        t, prefixo, sufixo = resolver_lvalue(E, lv)
        if t == 'LOGICAL':
            erro(E, lv[3], f"não se pode fazer READ da variável LOGICAL '{lv[1]}'")
        elif t == 'INTEGER':
            cod += prefixo + ["READ", "ATOI"] + sufixo
        elif t in REAIS:
            cod += prefixo + ["READ", "ATOF"] + sufixo
        elif t == 'CHARACTER':
            cod += prefixo + ["READ"] + sufixo
    p[0] = cod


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


# --- GOTO e CALL --------------------------------------------------------------
def p_cmd_goto(p):
    """
    cmd_goto : GOTO INT
    """
    E = p.parser.estado
    E['gotos'].append((p[2], p.lineno(1)))
    p[0] = [f"JUMP {label_fortran(E, p[2])}"]


def p_cmd_call(p):
    """
    cmd_call : CALL VAR LPAREN args RPAREN
             | CALL VAR LPAREN RPAREN
             | CALL VAR
    """
    E = p.parser.estado
    args = p[4] if len(p) == 6 else []
    p[0] = codigo_chamada(E, p[2].upper(), args, p.lineno(1), 'sub')


def p_args(p):
    """
    args : expr
         | args COMMA expr
    """
    p[0] = [p[1]] if len(p) == 2 else p[1] + [p[3]]


def codigo_chamada(E, nome, args, linha, tipo_unidade):
    """
    Passagem por referência: empilha o ENDEREÇO de cada argumento (uma expressão que
    não é variável é calculada para uma posição temporária), guarda-os nas posições
    dos parâmetros do chamado e faz CALL.
    """
    cod, tipos = [], []
    for e in args:
        t, c, end, arr = e
        tipos.append(t)
        if end is not None:
            cod += end
        else:
            tmp = novo_slot(E, t or 'INTEGER')
            cod += c + [f"STOREG {tmp}", "PUSHGP", f"PUSHI {tmp}", "PADD"]
    for i in reversed(range(len(args))):
        cod.append(f"STOREG {slot_param(E, nome, i)}")
    cod += [f"PUSHA {label_unidade(nome, tipo_unidade)}", "CALL"]
    E['chamadas'].append((linha, nome, tipos, tipo_unidade))
    return cod


# --- IF -------------------------------------------------------------------------
def condicao(E, e, linha):
    t, cod = val(E, e, linha)
    if t is not None and t != 'LOGICAL':
        erro(E, linha, f"a condição do IF tem de ser LOGICAL (é {t})")
    return cod


#IF em bloco, sempre fechado por ENDIF, e IF lógico com uma só instrução
#simples: não há "dangling else", porque cada ELSE pertence ao IF...THEN
#aberto mais recente
def p_cmd_if_bloco(p):
    """
    cmd_if : IF LPAREN expr RPAREN THEN stmts ENDIF
           | IF LPAREN expr RPAREN THEN stmts ELSE stmts ENDIF
    """
    E = p.parser.estado
    cond = condicao(E, p[3], p.lineno(1))
    l_senao = novo_label(E)
    if len(p) == 8:
        p[0] = cond + [f"JZ {l_senao}"] + p[6] + [f"{l_senao}:"]
    else:
        l_fim = novo_label(E)
        p[0] = (cond + [f"JZ {l_senao}"] + p[6] + [f"JUMP {l_fim}", f"{l_senao}:"]
                + p[8] + [f"{l_fim}:"])


def p_cmd_if_logico(p):
    """
    cmd_if : IF LPAREN expr RPAREN cmd_simples
    """
    E = p.parser.estado
    cond = condicao(E, p[3], p.lineno(1))
    salto = novo_label(E)
    p[0] = cond + [f"JZ {salto}"] + p[5] + [f"{salto}:"]


# --- DO ---------------------------------------------------------------------------
# O cabeçalho gera o início do ciclo; o código de fecho (incremento e salto) fica
# numa pilha e só é acrescentado quando aparece a instrução com o label final.
def p_cmd_do(p):
    """
    cmd_do : DO INT VAR ASSIGN expr COMMA expr
           | DO INT VAR ASSIGN expr COMMA expr COMMA expr
    """
    E = p.parser.estado
    linha, label, var = p.lineno(1), p[2], p[3].upper()
    s = E['tab'].get(var)
    if s is None:
        erro(E, linha, f"a variável '{var}' não foi declarada")
    elif s['tipo'] != 'INTEGER' or s['dim'] is not None:
        erro(E, linha, f"a variável '{var}' do ciclo DO tem de ser INTEGER")
    t_var, pref, suf = resolver_lvalue(E, ('var', var, None, linha))
    valor_var = [f"PUSHG {s['slot']}"] + (["LOAD 0"] if s['param'] else []) if s else []

    def inteiro(e):
        t, c = val(E, e, linha)
        if t is not None and t not in NUMERICOS:
            erro(E, linha, "os limites do DO têm de ser numéricos")
        return converter(c, t, 'INTEGER')

    ini, lim = inteiro(p[5]), inteiro(p[7])
    passo = inteiro(p[9]) if len(p) == 10 else ["PUSHI 1"]
    c = constante_int(passo)
    if c == 0:
        erro(E, linha, "o passo de um DO não pode ser 0")

    t_lim = novo_slot(E, 'INTEGER')
    cod = pref + ini + suf + lim + [f"STOREG {t_lim}"]
    t_passo = None
    if c is None:                       # passo só conhecido em execução
        t_passo = novo_slot(E, 'INTEGER')
        cod += passo + [f"STOREG {t_passo}"]
    teste, fim = novo_label(E), novo_label(E)
    cod.append(f"{teste}:")
    if c is not None:                   # sentido conhecido: uma só comparação
        cod += valor_var + [f"PUSHG {t_lim}", "INFEQ" if c > 0 else "SUPEQ"]
    else:                               # (passo>0 e i<=lim) ou (passo<0 e i>=lim)
        cod += [f"PUSHG {t_passo}", "PUSHI 0", "SUP"] + valor_var + [f"PUSHG {t_lim}", "INFEQ", "AND"]
        cod += [f"PUSHG {t_passo}", "PUSHI 0", "INF"] + valor_var + [f"PUSHG {t_lim}", "SUPEQ", "AND", "OR"]
    cod.append(f"JZ {fim}")
    incr = [f"PUSHG {t_passo}"] if c is None else passo
    fecho = pref + valor_var + incr + ["ADD"] + suf + [f"JUMP {teste}", f"{fim}:"]
    E['do_stack'].append({'label': label, 'linha': linha, 'fim': fecho})
    p[0] = cod


# ---------------------------------------------------------------------------
# Expressões
# ---------------------------------------------------------------------------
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
    E = p.parser.estado
    linha, op = p.lineno(2), p[2].upper()
    t1, c1 = val(E, p[1], linha)
    t2, c2 = val(E, p[3], linha)
    if t1 is None or t2 is None:
        p[0] = (None, c1 + c2, None, None)
        return

    if op in ('.AND.', '.OR.'):
        if t1 != 'LOGICAL' or t2 != 'LOGICAL':
            erro(E, linha, f"o operador '{op}' exige operandos LOGICAL (recebeu {t1} e {t2})")
            p[0] = (None, [], None, None)
        else:
            p[0] = ('LOGICAL', c1 + c2 + ["AND" if op == '.AND.' else "OR"], None, None)
        return

    if op in REL_INT:
        if t1 not in NUMERICOS or t2 not in NUMERICOS:
            erro(E, linha, f"o operador '{op}' não pode comparar {t1} com {t2}")
            p[0] = (None, [], None, None)
            return
        real = t1 in REAIS or t2 in REAIS
        comum = 'REAL' if real else 'INTEGER'
        cod = converter(c1, t1, comum) + converter(c2, t2, comum)
        p[0] = ('LOGICAL', cod + (REL_REAL if real else REL_INT)[op], None, None)
        return

    # + - * / **
    if t1 not in NUMERICOS or t2 not in NUMERICOS:
        erro(E, linha, f"o operador '{op}' exige operandos numéricos (recebeu {t1} e {t2})")
        p[0] = (None, [], None, None)
        return
    real = t1 in REAIS or t2 in REAIS
    comum = 'REAL' if real else 'INTEGER'
    if op == '**':
        if t2 != 'INTEGER':
            erro(E, linha, "o operador '**' só é suportado com expoente INTEGER")
            p[0] = (None, [], None, None)
            return
        p[0] = (comum, potencia(E, converter(c1, t1, comum), c2, comum), None, None)
        return
    cod = converter(c1, t1, comum) + converter(c2, t2, comum)
    p[0] = (comum, cod + [(ARIT_REAL if real else ARIT_INT)[op]], None, None)


def potencia(E, base, expoente, tipo):
    """base ** expoente (INTEGER >= 0): multiplica 'expoente' vezes, porque a VM não tem **."""
    t_base, t_exp, t_res = novo_slot(E, tipo), novo_slot(E, 'INTEGER'), novo_slot(E, tipo)
    teste, fim = novo_label(E), novo_label(E)
    mul = "FMUL" if tipo == 'REAL' else "MUL"
    return (base + [f"STOREG {t_base}"] + expoente + [f"STOREG {t_exp}"]
            + ["PUSHF 1.0" if tipo == 'REAL' else "PUSHI 1", f"STOREG {t_res}", f"{teste}:",
               f"PUSHG {t_exp}", "PUSHI 0", "SUP", f"JZ {fim}",
               f"PUSHG {t_res}", f"PUSHG {t_base}", mul, f"STOREG {t_res}",
               f"PUSHG {t_exp}", "PUSHI 1", "SUB", f"STOREG {t_exp}", f"JUMP {teste}",
               f"{fim}:", f"PUSHG {t_res}"])


def p_expr_uminus(p):
    """
    expr : SUB expr %prec UMINUS
    """
    E = p.parser.estado
    t, c = val(E, p[2], p.lineno(1))
    if t is None:
        p[0] = (None, c, None, None)
    elif t not in NUMERICOS:
        erro(E, p.lineno(1), f"o operador '-' exige um operando numérico (recebeu {t})")
        p[0] = (None, [], None, None)
    elif constante_int(c) is not None:
        p[0] = (t, [f"PUSHI {-constante_int(c)}"], None, None)
    elif t in REAIS:
        p[0] = (t, ["PUSHF 0.0"] + c + ["FSUB"], None, None)
    else:
        p[0] = (t, ["PUSHI 0"] + c + ["SUB"], None, None)


def p_expr_uplus(p):
    """
    expr : ADD expr %prec UMINUS
    """
    t, c = val(p.parser.estado, p[2], p.lineno(1))
    p[0] = (t, c, None, None)


def p_expr_not(p):
    """
    expr : NOT expr
    """
    E = p.parser.estado
    t, c = val(E, p[2], p.lineno(1))
    if t is not None and t != 'LOGICAL':
        erro(E, p.lineno(1), f"o operador .NOT. exige um operando LOGICAL (recebeu {t})")
        t = None
    p[0] = (t, c + ["NOT"], None, None)


def p_expr_parenteses(p):
    """
    expr : LPAREN expr RPAREN
    """
    t, c = val(p.parser.estado, p[2], p.lineno(1))
    p[0] = (t, c, None, None)          # (X) já é uma expressão: perde o endereço


def p_expr_int(p):
    """
    expr : INT
    """
    p[0] = ('INTEGER', [f"PUSHI {p[1]}"], None, None)


def p_expr_real(p):
    """
    expr : REAL_CONST
    """
    p[0] = ('REAL', [f"PUSHF {p[1]!r}"], None, None)


#Tira as aspas e desfaz as aspas duplicadas ('' -> ')
def p_expr_string(p):
    """
    expr : STRING
    """
    delim = p[1][0]
    p[0] = ('CHARACTER', [f"PUSHS {texto_vm(p[1][1:-1].replace(delim * 2, delim))}"], None, None)


def p_expr_logico(p):
    """
    expr : TRUE
         | FALSE
    """
    p[0] = ('LOGICAL', ["PUSHI 1" if p.slice[1].type == "TRUE" else "PUSHI 0"], None, None)


def p_expr_var(p):
    """
    expr : VAR
    """
    E = p.parser.estado
    nome = p[1].upper()
    s = E['tab'].get(nome)
    if s is None:
        erro(E, p.lineno(1), f"a variável '{nome}' não foi declarada")
        p[0] = (None, [], None, None)
        return
    if s['param']:                      # a posição guarda o endereço do argumento
        end = [f"PUSHG {s['slot']}"]
        valor = end + ["LOAD 0"]
    else:
        end = ["PUSHGP", f"PUSHI {s['slot']}", "PADD"]
        valor = [f"PUSHG {s['slot']}"]
    if s['dim'] is not None:            # array inteiro: só serve de argumento
        p[0] = (s['tipo'], [], end, nome)
    else:
        p[0] = (s['tipo'], valor, end, None)


#NOME(args) pode ser um elemento de array, uma função intrínseca ou uma
#chamada a uma FUNCTION: decide-se pela tabela de símbolos
def p_expr_ref(p):
    """
    expr : VAR LPAREN args RPAREN
    """
    E = p.parser.estado
    nome, args, linha = p[1].upper(), p[3], p.lineno(1)
    s = E['tab'].get(nome)

    if s is not None and s['dim'] is not None:                      # A(I)
        if len(args) != 1:
            erro(E, linha, f"o array '{nome}' só tem uma dimensão")
            p[0] = (None, [], None, None)
            return
        end = endereco_elemento(E, nome, s, args[0], linha)
        if end is None:
            p[0] = (None, [], None, None)
        else:
            p[0] = (s['tipo'], end + ["LOADN"], end + ["PADD"], None)
    elif nome in INTRINSECAS and s is None:
        p[0] = intrinseca(E, nome, args, linha)
    elif s is not None:                                              # FUNCTION declarada
        cod = codigo_chamada(E, nome, args, linha, 'function')
        cod.append(f"PUSHG {slot_ret(E, nome, s['tipo'])}")
        p[0] = (s['tipo'], cod, None, None)
    else:
        erro(E, linha, f"'{nome}' não foi declarada (nem é um array ou função intrínseca)")
        p[0] = (None, [], None, None)


def intrinseca(E, nome, args, linha):
    if len(args) != INTRINSECAS[nome]:
        erro(E, linha, f"{nome} recebe {INTRINSECAS[nome]} argumento(s)")
        return (None, [], None, None)
    pares = [val(E, a, linha) for a in args]
    tipos = [t for (t, _) in pares]
    if None in tipos:
        return (None, [], None, None)
    if any(t not in NUMERICOS for t in tipos):
        erro(E, linha, f"{nome} só aceita argumentos numéricos")
        return (None, [], None, None)

    if nome == 'MOD':
        if tipos != ['INTEGER', 'INTEGER']:
            erro(E, linha, "MOD só é suportado com argumentos INTEGER")
            return (None, [], None, None)
        return ('INTEGER', pares[0][1] + pares[1][1] + ["MOD"], None, None)

    if nome == 'ABS':
        t, c = pares[0]
        positivo = novo_label(E)
        zero, menos1, comp, mul = (("PUSHF 0.0", "PUSHF -1.0", "FINF", "FMUL") if t in REAIS
                                   else ("PUSHI 0", "PUSHI -1", "INF", "MUL"))
        return (t, c + ["DUP 1", zero, comp, f"JZ {positivo}", menos1, mul, f"{positivo}:"], None, None)

    if nome in ('MAX', 'MIN'):
        real = any(t in REAIS for t in tipos)
        comum = 'REAL' if real else 'INTEGER'
        ta, tb = novo_slot(E, comum), novo_slot(E, comum)
        outro, fim = novo_label(E), novo_label(E)
        if nome == 'MAX':
            comp = "FSUP" if real else "SUP"
        else:
            comp = "FINF" if real else "INF"
        cod = (converter(pares[0][1], tipos[0], comum) + [f"STOREG {ta}"]
               + converter(pares[1][1], tipos[1], comum) + [f"STOREG {tb}"]
               + [f"PUSHG {ta}", f"PUSHG {tb}", comp, f"JZ {outro}", f"PUSHG {ta}", f"JUMP {fim}",
                  f"{outro}:", f"PUSHG {tb}", f"{fim}:"])
        return (comum, cod, None, None)

    # SQRT: método de Newton, x = (x + a/x) / 2, com 50 iterações
    t_a, t_x, t_i = novo_slot(E, 'REAL'), novo_slot(E, 'REAL'), novo_slot(E, 'INTEGER')
    zero, ciclo, fim, saida = (novo_label(E) for _ in range(4))
    cod = (converter(pares[0][1], tipos[0], 'REAL')
           + [f"STOREG {t_a}", f"PUSHG {t_a}", "PUSHF 0.0", "FSUP", f"JZ {zero}",
              f"PUSHG {t_a}", "PUSHF 1.0", "FADD", "PUSHF 2.0", "FDIV", f"STOREG {t_x}",
              "PUSHI 0", f"STOREG {t_i}",
              f"{ciclo}:", f"PUSHG {t_i}", "PUSHI 50", "INF", f"JZ {fim}",
              f"PUSHG {t_x}", f"PUSHG {t_a}", f"PUSHG {t_x}", "FDIV", "FADD", "PUSHF 2.0", "FDIV",
              f"STOREG {t_x}", f"PUSHG {t_i}", "PUSHI 1", "ADD", f"STOREG {t_i}", f"JUMP {ciclo}",
              f"{fim}:", f"PUSHG {t_x}", f"JUMP {saida}",
              f"{zero}:", "PUSHF 0.0", f"{saida}:"])
    return ('REAL', cod, None, None)


def p_empty(p):
    """
    empty :
    """
    pass


# ---------------------------------------------------------------------------
# Verificações que só se podem fazer no fim (a unidade chamada pode vir depois)
# e montagem do programa final
# ---------------------------------------------------------------------------
def verificar_chamadas(E):
    for (linha, nome, tipos, tipo_unidade) in E['chamadas']:
        u = E['unidades'].get(nome)
        if tipo_unidade == 'sub' and (u is None or u['tipo_unidade'] != 'subroutine'):
            erro(E, linha, f"CALL {nome}: não existe nenhuma SUBROUTINE com esse nome")
            continue
        if tipo_unidade == 'function' and (u is None or u['tipo_unidade'] != 'function'):
            erro(E, linha, f"'{nome}' não é um array nem uma FUNCTION")
            continue
        if len(tipos) != len(u['params']):
            erro(E, linha, f"'{nome}' espera {len(u['params'])} argumento(s), mas recebeu {len(tipos)}")
            continue
        for i, (t_arg, param) in enumerate(zip(tipos, u['params']), start=1):
            t_param = u['tab'].get(param, {}).get('tipo')
            if t_arg is not None and t_param is not None and t_arg != t_param:
                erro(E, linha, f"argumento {i} de '{nome}': esperado {t_param}, recebido {t_arg}")


def montar(E):
    """Reserva as posições globais, START e o código (programa principal primeiro)."""
    linhas, inteiros = [], 0
    for t in E['slots'] + [None]:
        if t in ('INTEGER', 'LOGICAL'):
            inteiros += 1
            continue
        if inteiros == 1:
            linhas.append("PUSHI 0")
        elif inteiros > 1:
            linhas.append(f"PUSHN {inteiros}")
        inteiros = 0
        if t in REAIS:
            linhas.append("PUSHF 0.0")
        elif t == 'CHARACTER':
            linhas.append('PUSHS ""')
    linhas.append("START")
    principal = [n for n in E['ordem'] if E['unidades'][n]['tipo_unidade'] == 'program']
    outras = [n for n in E['ordem'] if n not in principal]
    for nome in principal + outras:
        linhas += E['codigo'][nome]
    return "\n".join(linhas) + "\n"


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


def compilar(text):
    """Texto Fortran -> texto EWVM. Levanta ErroSintatico ou ErroSemantico (ValueError)."""
    global _fonte
    _fonte = text
    parser.estado = novo_estado()
    lx = lexer.clone()
    lx.lineno = 1
    return parser.parse(text, lexer=lx, tracking=True)


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        try:
            print(compilar(f.read()), end="")
        except ValueError as e:
            print(e)
            sys.exit(1)