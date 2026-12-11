---
trigger: always_on
---

# Versiones del programa

El programa está instalado donde un cliente y se actualiza a mano, así que cada cambio que se le
entregue debe llevar un número de versión.

- El número y las novedades están SOLO en `frontend/src/version.ts` (la primera de la lista es la actual).
- Al terminar un cambio importante, agregar la versión al principio de esa lista:
  `1.0.X` corrección pequeña · `1.X.0` función nueva · `X.0.0` cambio muy grande.
- Si la versión actual ya tiene etiqueta en Git (`git tag`), ya se entregó: crear una nueva. Si no la
  tiene, agregar el cambio a esa misma versión.
- Las novedades las lee el cliente: lenguaje sencillo y sin términos técnicos. Si el cambio modifica la
  base de datos (migración nueva), decirlo en las novedades.
- `ALGORITHM_VERSION` (`backend/app/calculations/version.py`) solo cambia si cambian fórmulas o baremos.
- El procedimiento de entrega y actualización está en `README.md`; mantenerlo al día.
