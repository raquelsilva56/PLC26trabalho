C     SUBROTINA (ARGUMENTOS POR REFERENCIA) E FUNCAO
C     ESPERADO: 2 1 E DEPOIS 120
      PROGRAM SUBFUN
      INTEGER I, K, FACT
      I = 1
      K = 2
      CALL TROCA(I, K)
      PRINT *, I, K
      PRINT *, FACT(5)
      END

      SUBROUTINE TROCA(A, B)
      INTEGER A, B, T
      T = A
      A = B
      B = T
      RETURN
      END

      INTEGER FUNCTION FACT(N)
      INTEGER N, I
      FACT = 1
      DO 100 I = 2, N
         FACT = FACT * I
  100 CONTINUE
      RETURN
      END
