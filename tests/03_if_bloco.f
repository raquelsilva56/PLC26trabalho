C     IF EM BLOCO. ENTRADA: UM INTEIRO N
      PROGRAM IFBLOCO
      INTEGER N
      READ *, N
      IF (N .GT. 0) THEN
         PRINT *, 'POSITIVO'
      ELSE IF (N .EQ. 0) THEN
         PRINT *, 'ZERO'
      ELSE
         PRINT *, 'NEGATIVO'
      END IF
      END
