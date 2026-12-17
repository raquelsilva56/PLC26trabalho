"""
Análise semântica.

Percorre a AST do parser (o formato está explicado em parser.py) e verifica:
  1. Tabela de símbolos: variáveis redeclaradas ou não declaradas.
  2. Tipos: atribuições, operações aritméticas e expressões lógicas.
  3. Labels: cada DO tem o seu CONTINUE (label de fim) e cada GOTO
     salta para um label que existe; não pode haver labels repetidos.

Todas as variáveis têm de ser declaradas (não usamos os tipos implícitos
do Fortran, em que as variáveis começadas por I..N são INTEGER).

Os erros vão sendo guardados numa lista e, no fim, se houver algum,
levanta-se ErroSemantico com todos eles.
"""

NUMERICOS = ['INTEGER', 'REAL', 'DOUBLE']
ARITMETICOS = ['+', '-', '*', '/', '**']
RELACIONAIS = ['.EQ.', '.NE.', '.LT.', '.LE.', '.GT.', '.GE.']
LOGICOS = ['.AND.', '.OR.']

# Funções intrínsecas suportadas: nome -> (nº de argumentos, tipo do resultado)
# None no tipo do resultado quer dizer "o mesmo tipo do 1º argumento"
INTRINSECAS = {
    'MOD': (2, None),
    'ABS': (1, None),
    'SQRT': (1, 'REAL'),
}


class ErroSemantico(ValueError):
    pass # usa-se o pass pk funções no python nao podem ficar vazias 


# Estado da análise (variáveis globais do módulo, reiniciadas em analisar)
erros = []        # pares (linha, mensagem)
unidades = {}     # nome da unidade -> informação (ver registar_unidade)
simbolos = {}     # tabela de símbolos da unidade que está a ser analisada

# linha que escreve na tela o erro
def erro(linha, msg):
    erros.append((linha, f"Erro semântico na linha {linha}: {msg}")) #append é um método de listas em python para ir adicionando ao fim. É mais e é o mais natural de ler


# Ponto de entrada


def analisar(ast):
    """Devolve as tabelas de símbolos, ou levanta ErroSemantico."""
    global erros, unidades, simbolos # variáveis globais. todas as funções conseguem ver
    erros = []
    unidades = {}
    simbolos = {}
    lista_unidades = ast[1]

    # 1ª passagem: registar todas as unidades e as suas tabelas de símbolos.
    # Tem de ser antes de tudo, porque o programa principal pode chamar uma
    # função que só aparece mais abaixo no ficheiro.
    for u in lista_unidades:
        registar_unidade(u)

    # 2ª passagem: verificar as instruções de cada unidade
    for u in lista_unidades:
        nome = u[2]
        simbolos = unidades[nome]['simbolos']
        stmts = u[-1]          # as instruções são sempre o último elemento
        verificar_labels(stmts)
        verificar_instrucoes(stmts)

    if erros:
        erros.sort()      # ordena pela linha
        raise ErroSemantico("\n".join(msg for (linha, msg) in erros))
    return unidades



# 1. Tabela de símbolos

def registar_unidade(u):
    tipo_unidade = u[0]
    linha = u[1]
    nome = u[2]

    # cada tipo de unidade tem os campos em posições diferentes
    if tipo_unidade == 'program':
        tipo, params, decls = None, [], u[3]
    elif tipo_unidade == 'function':
        tipo, params, decls = u[3], u[4], u[5]
    else:  # subroutine
        tipo, params, decls = None, u[3], u[4]

    if nome in unidades:
        erro(linha, f"a unidade '{nome}' já foi definida")

    tabela = {}

    # dentro de uma FUNCTION, o nome da função funciona como uma variável:
    # é lá que se guarda o valor a devolver (CONVRT = VAL)
    if tipo_unidade == 'function':
        tabela[nome] = {'tipo': tipo, 'dimensao': None}

    for decl in decls:
        linha_decl, tipo_decl, lista = decl[1], decl[2], decl[3]
        for (var, dimensao) in lista:
            if var in tabela and var != nome:
                erro(linha_decl, f"a variável '{var}' já foi declarada")
            tabela[var] = {'tipo': tipo_decl, 'dimensao': dimensao}

    for p in params:
        if p not in tabela:
            erro(linha, f"o parâmetro '{p}' não tem tipo declarado")

    unidades[nome] = {
        'tipo_unidade': tipo_unidade,
        'tipo': tipo,              # tipo de retorno (só nas funções)
        'params': params,
        'simbolos': tabela,
    }


def procurar(nome, linha):
    """Devolve o símbolo, ou None (com erro) se não estiver declarado."""
    if nome not in simbolos:
        erro(linha, f"a variável '{nome}' não foi declarada")
        return None
    return simbolos[nome]


# 3. Labels (DO / CONTINUE / GOTO)

def verificar_labels(stmts):
    # Primeiro juntam-se todos os labels da unidade (incluindo os que estão
    # dentro de IFs) para ver se há repetidos e para os GOTO consultarem.
    labels = set()
    for (_, label, linha, cmd) in todas_as_instrucoes(stmts):
        if label is not None:
            if label in labels:
                erro(linha, f"o label {label} está repetido")
            labels.add(label)

    # Cada GOTO tem de ir para um label que existe
    for (_, _, linha, cmd) in todas_as_instrucoes(stmts):
        if cmd[0] == 'logif':      # IF (cond) GOTO 20
            cmd = cmd[2]
        if cmd[0] == 'goto' and cmd[1] not in labels:
            erro(linha, f"GOTO {cmd[1]}: o label {cmd[1]} não existe")

    verificar_do(stmts)


def todas_as_instrucoes(stmts):
    """Lista com as instruções todas, incluindo as que estão dentro de IFs."""
    resultado = []
    for s in stmts:
        resultado.append(s)
        cmd = s[3]
        if cmd[0] == 'if':
            resultado += todas_as_instrucoes(cmd[2])   # bloco THEN
            resultado += todas_as_instrucoes(cmd[3])   # bloco ELSE
    return resultado


def verificar_do(stmts):
    """
    O parser não liga o DO ao seu CONTINUE: as instruções do ciclo vêm
    a seguir ao DO, na mesma lista. Usa-se uma pilha com os labels dos DO
    que estão abertos:
      - ao encontrar 'DO 10 ...' mete-se o 10 na pilha;
      - ao encontrar uma instrução com label 10, fecha-se esse DO.
    Assim os ciclos encaixados têm de fechar pela ordem certa.
    Cada bloco (o THEN e o ELSE de um IF) tem a sua pilha, porque um
    DO não pode começar fora de um IF e acabar lá dentro.
    """
    pilha = []
    for (_, label, linha, cmd) in stmts:
        # fechar DOs (pode haver vários a acabar no mesmo CONTINUE)
        while label is not None and pilha and pilha[-1][0] == label:
            pilha.pop()
        if label is not None and any(l == label for (l, _) in pilha):
            erro(linha, f"ciclos DO mal encaixados: o label {label} "
                             f"fecha um DO antes de o DO interior terminar")
            while pilha[-1][0] != label:
                pilha.pop()
            pilha.pop()

        if cmd[0] == 'do':
            pilha.append((cmd[1], linha))
        elif cmd[0] == 'if':
            verificar_do(cmd[2])
            verificar_do(cmd[3])

    # o que ficou na pilha são DOs que nunca foram fechados
    for (label, linha) in pilha:
        erro(linha, f"o DO {label} não tem a instrução '{label} CONTINUE' "
                         f"a seguir, no mesmo bloco")


# ------------------------------------------------------------------
# 2. Instruções e tipos
# ------------------------------------------------------------------


def verificar_instrucoes(stmts):
    for (_, label, linha, cmd) in stmts:
        verificar_comando(cmd, linha)


def verificar_comando(cmd, linha):
    tipo_cmd = cmd[0]

    if tipo_cmd == 'assign':           # X = expr
        t_var = tipo_expr(cmd[1], linha)
        t_valor = tipo_expr(cmd[2], linha)
        if not compativeis(t_var, t_valor):
            erro(linha, f"não se pode atribuir um valor {t_valor} "
                             f"a '{cmd[1][1]}', que é {t_var}")

    elif tipo_cmd == 'print':
        for e in cmd[1]:
            tipo_expr(e, linha)

    elif tipo_cmd == 'read':
        for var in cmd[1]:
            tipo_expr(var, linha)

    elif tipo_cmd == 'if':             # IF (cond) THEN ... ELSE ... ENDIF
        verificar_condicao(cmd[1], linha)
        verificar_instrucoes(cmd[2])
        verificar_instrucoes(cmd[3])

    elif tipo_cmd == 'logif':          # IF (cond) instrução
        verificar_condicao(cmd[1], linha)
        verificar_comando(cmd[2], linha)

    elif tipo_cmd == 'do':             # DO 10 I = ini, fim, passo
        simbolo = procurar(cmd[2], linha)
        if simbolo and simbolo['tipo'] != 'INTEGER':
            erro(linha, f"a variável do DO ('{cmd[2]}') tem de ser INTEGER")
        for limite in cmd[3:6]:       # início, fim e passo (pode ser None)
            if limite is not None:
                t = tipo_expr(limite, linha)
                if t is not None and t not in NUMERICOS:
                    erro(linha, f"os limites do DO têm de ser numéricos")

    elif tipo_cmd == 'call':           # CALL TROCA(A, B)
        nome, args = cmd[1], cmd[2]
        u = unidades.get(nome)
        if u is None or u['tipo_unidade'] != 'subroutine':
            erro(linha, f"CALL {nome}: não existe nenhuma SUBROUTINE '{nome}'")
        else:
            verificar_argumentos(nome, u, args, linha)

    # goto já foi verificado em verificar_labels; continue, stop e return
    # não têm nada para verificar


def verificar_condicao(expr, linha):
    t = tipo_expr(expr, linha)
    if t is not None and t != 'LOGICAL':
        erro(linha, f"a condição do IF tem de ser LOGICAL (é {t})")


def compativeis(t_destino, t_valor):
    """Pode-se guardar um valor do tipo t_valor numa variável t_destino?"""
    if t_destino is None or t_valor is None:   # já houve um erro antes
        return True
    if t_destino == t_valor:
        return True
    # entre números converte-se (ex.: X = 1 com X REAL)
    return t_destino in NUMERICOS and t_valor in NUMERICOS


def verificar_argumentos(nome, u, args, linha):
    """Mesmo número de argumentos e com os tipos dos parâmetros."""
    if len(args) != len(u['params']):
        erro(linha, f"'{nome}' espera {len(u['params'])} argumento(s) "
                         f"mas recebeu {len(args)}")
        return
    for arg, param in zip(args, u['params']):
        t_arg = tipo_expr(arg, linha, pode_ser_array=True)
        t_param = u['simbolos'].get(param, {}).get('tipo')
        # a passagem é por referência, por isso os tipos têm de ser iguais
        if t_arg is not None and t_param is not None and t_arg != t_param:
            erro(linha, f"o argumento '{param}' de '{nome}' é {t_param} "
                             f"mas recebeu {t_arg}")

# ------------------------------------------------------------------
# Tipo de uma expressão. Devolve None quando há erro, para não dar
# vários erros seguidos por causa do mesmo problema.
# ------------------------------------------------------------------


def tipo_expr(e, linha, pode_ser_array=False):
    tipo_no = e[0]

    if tipo_no == 'int':
        return 'INTEGER'
    if tipo_no == 'real':
        return 'REAL'
    if tipo_no == 'str':
        return 'CHARACTER'
    if tipo_no == 'bool':
        return 'LOGICAL'

    if tipo_no == 'var':               # X
        simbolo = procurar(e[1], linha)
        if simbolo is None:
            return None
        if simbolo['dimensao'] is not None and not pode_ser_array:
            erro(linha, f"o array '{e[1]}' tem de ser usado com índice")
            return None
        return simbolo['tipo']

    if tipo_no == 'ref':               # NUMS(I) ou MOD(A, B) ou CONVRT(N, B)
        return tipo_ref(e[1], e[2], linha)

    if tipo_no == 'neg':               # -X
        t = tipo_expr(e[1], linha)
        if t is not None and t not in NUMERICOS:
            erro(linha, f"o '-' só se aplica a números (recebeu {t})")
            return None
        return t

    if tipo_no == 'not':               # .NOT. X
        t = tipo_expr(e[1], linha)
        if t is not None and t != 'LOGICAL':
            erro(linha, f".NOT. só se aplica a LOGICAL (recebeu {t})")
            return None
        return 'LOGICAL'

    if tipo_no == 'bin':               # A op B
        return tipo_binaria(e[1], e[2], e[3], linha)

    return None


def tipo_binaria(op, esq, dir, linha):
    t1 = tipo_expr(esq, linha)
    t2 = tipo_expr(dir, linha)
    if t1 is None or t2 is None:
        return None

    if op in ARITMETICOS:              # + - * / **
        if t1 not in NUMERICOS or t2 not in NUMERICOS:
            erro(linha, f"'{op}' precisa de números (recebeu {t1} e {t2})")
            return None
        # o resultado tem o tipo "maior": INTEGER + REAL dá REAL
        return t1 if NUMERICOS.index(t1) >= NUMERICOS.index(t2) else t2

    if op in RELACIONAIS:              # .EQ. .LT. ...
        if t1 in NUMERICOS and t2 in NUMERICOS:
            return 'LOGICAL'
        if t1 == t2 == 'CHARACTER':
            return 'LOGICAL'
        erro(linha, f"'{op}' não pode comparar {t1} com {t2}")
        return None

    if op in LOGICOS:                  # .AND. .OR.
        if t1 != 'LOGICAL' or t2 != 'LOGICAL':
            erro(linha, f"'{op}' precisa de LOGICAL (recebeu {t1} e {t2})")
            return None
        return 'LOGICAL'

    return None


def tipo_ref(nome, args, linha):
    """
    NOME(...) pode ser três coisas, e o parser não as distingue:
      - um elemento de um array:     NUMS(I)
      - uma chamada a uma FUNCTION:  CONVRT(N, B)
      - uma função intrínseca:       MOD(A, B)
    """
    simbolo = simbolos.get(nome)

    # array
    if simbolo is not None and simbolo['dimensao'] is not None:
        if len(args) != 1:
            erro(linha, f"o array '{nome}' só tem uma dimensão")
            return simbolo['tipo']
        t_indice = tipo_expr(args[0], linha)
        if t_indice is not None and t_indice != 'INTEGER':
            erro(linha, f"o índice de '{nome}' tem de ser INTEGER")
        # índice constante: dá para ver já se está dentro do array (1..n)
        if args[0][0] == 'int' and not 1 <= args[0][1] <= simbolo['dimensao']:
            erro(linha, f"índice {args[0][1]} fora do array '{nome}' "
                             f"(vai de 1 a {simbolo['dimensao']})")
        return simbolo['tipo']

    # FUNCTION definida no programa
    u = unidades.get(nome)
    if u is not None and u['tipo_unidade'] == 'function':
        verificar_argumentos(nome, u, args, linha)
        return u['tipo']

    # função intrínseca
    if nome in INTRINSECAS:
        n_args, t_resultado = INTRINSECAS[nome]
        tipos = [tipo_expr(a, linha) for a in args]
        if len(args) != n_args:
            erro(linha, f"{nome} recebe {n_args} argumento(s)")
            return None
        if None in tipos:
            return None
        if any(t not in NUMERICOS for t in tipos):
            erro(linha, f"{nome} só aceita números")
            return None
        return t_resultado or tipos[0]

    erro(linha, f"'{nome}' não é um array nem uma função")
    return None


if __name__ == "__main__":
    import sys
    from parser import parse

    with open(sys.argv[1]) as f:
        codigo = f.read()
    try:
        tabelas = analisar(parse(codigo))
    except ValueError as e:          # ErroSintatico ou ErroSemantico
        print(e)
        sys.exit(1)

    print("Sem erros semânticos.\n")
    for nome, u in tabelas.items():
        print(u['tipo_unidade'].upper(), nome)
        for var, s in u['simbolos'].items():
            dim = f"({s['dimensao']})" if s['dimensao'] else ""
            print(f"   {var}{dim}: {s['tipo']}")
