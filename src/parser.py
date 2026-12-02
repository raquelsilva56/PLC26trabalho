import ply.yacc as yacc
#o ply le do menor p o maior, ent o OR fica em cima
#left agrupa da esquerda (a-b-c) fica ((a-b)-c)
precedence =(
    ('left','OR'),
    ('left', 'AND'),
    ('right', 'NOT'),
    ('nonassoc','EQ','NE','LT','LE','GT','GE'),
    ('left','ADD','SUB'),
    ('left','MUL','DIV'),
    ('right','UMINUS'), #para  o -
    ('right','POWER')
)

def p_expr_bin(p):
    '''expr : expr ADD expr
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
            | expr OR expr'''
    p[0] = ('bin', p[2], p[1], p[3]) #('bin', '+', 2, ('bin', '*', 3, 'X'))

def p_expr_uminus(p):
    'expr : SUB expr %prec UMINUS'
    p[0] = ('neg', p[2])
    def p_expr_not(p):
        'expr : NOT expr'
        p[0]=('not', p[2])