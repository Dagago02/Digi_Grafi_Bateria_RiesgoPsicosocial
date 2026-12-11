# Plataforma de Digitalización y Análisis de Batería de Riesgo Psicosocial

Aplicación web local para digitalizar, almacenar, procesar y visualizar los cuestionarios de riesgo psicosocial aplicados a trabajadores de empresas colombianas, basada en los instrumentos oficiales del Ministerio de Trabajo.

**Contenido**

1. [Arquitectura](#arquitectura)
2. [Instalación por primera vez](#instalación-por-primera-vez)
3. [Actualizar el programa donde el cliente](#actualizar-el-programa-donde-el-cliente)
4. [Versiones](#versiones)
5. [Copias de seguridad](#copias-de-seguridad)
6. [Base de Datos Externa](#base-de-datos-externa)
7. [Pruebas automáticas](#pruebas-automáticas)
8. [Preguntas y motor de cálculo](#preguntas-y-motor-de-cálculo)
9. [Comandos útiles de Docker](#comandos-útiles-de-docker)

---

## Arquitectura

- **Frontend**: React + TypeScript + Vite + Recharts (gráficas).
- **Backend**: Python + FastAPI + SQLAlchemy + Alembic.
- **Base de datos**: PostgreSQL 15.
- **Contenedores**: Docker Compose. No hay que instalar nada más en el computador.

---

## Instalación por primera vez

**Requisitos:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) instalado y encendido, y conexión a internet.

1. Descomprime o clona el programa en una carpeta. **No cambies después el nombre de esa carpeta**: la base de datos queda asociada a él ([ver por qué](#regla-de-oro-la-misma-carpeta)).

2. (Opcional) Configuración. `docker-compose.yml` trae valores que funcionan de inmediato. Para cambiar las credenciales, crea el archivo `.env` **antes** del primer arranque:
   ```powershell
   Copy-Item .env.example .env
   ```

3. Abre PowerShell en la carpeta del programa y ejecuta:
   ```powershell
   docker-compose up --build -d
   ```
   La primera vez tarda unos minutos. El programa crea solo las tablas y carga las preguntas oficiales.

4. Abre [http://localhost:5173](http://localhost:5173). La documentación de la API está en [http://localhost:8000/docs](http://localhost:8000/docs).

---

## Actualizar el programa donde el cliente

El programa **no se actualiza solo**. Los datos del cliente se conservan, porque están en un espacio de Docker aparte de los archivos del programa.

### Antes de ir: preparar el paquete (en tu PC)

1. Guarda los cambios en Git y márcalos con su versión ([ver Versiones](#versiones)).
2. Genera el paquete:
   ```powershell
   git archive --format=zip -o ..\Bateria_v1.1.0.zip v1.1.0
   ```
   Queda al lado de la carpeta del proyecto. Es mejor que copiar tu carpeta a mano, porque **no incluye tu `.env` ni tus copias de seguridad**, que podrían reemplazar los del cliente.

### En el computador del cliente

Con Docker Desktop encendido y PowerShell abierto **en la carpeta donde ya está instalado el programa**:

1. **Anota la versión actual** (abajo en el menú lateral; si no aparece, es la 1.0.0) y cuántas empresas y participantes hay, para comparar al final.

2. **Haz la copia de seguridad.** No sigas si este paso falla:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\backup.ps1
   ```
   Debe terminar en `Backup creado: ...`. Guarda también ese archivo fuera del computador (por ejemplo, en una USB): contiene datos confidenciales.

3. **Guarda el programa anterior**, por si hay que devolverse. Copia la carpeta completa a otro lugar. Es solo un respaldo de archivos: **no ejecutes `docker-compose` desde esa copia**.

4. **Reemplaza los archivos.** Descomprime el paquete en otra parte y copia su contenido **dentro de la carpeta de siempre**, aceptando reemplazar. Conserva el `.env` y la carpeta `backups` del cliente, si existen.

5. **Reconstruye y enciende** (necesita internet):
   ```powershell
   docker-compose up --build -d
   ```
   Si la versión nueva trae cambios en la base de datos, se aplican solos al arrancar.

6. **Comprueba:**
   - Abre [http://localhost:5173](http://localhost:5173) y recarga con `Ctrl + F5`.
   - Abajo en el menú debe aparecer el número nuevo. Al hacer clic se ven las novedades.
   - Deben estar las mismas empresas y participantes que anotaste en el paso 1.

### Regla de oro: la misma carpeta

Docker nombra la base de datos según la **carpeta** desde la que se enciende el programa. Si la carpeta se llama distinto (por ejemplo `Dig_Grafi_Bateria-main`, como sale el ZIP de GitHub), el programa puede abrir con una base **vacía**. Los datos no se borraron: están en la base de la otra carpeta.

Para saber qué base se está usando (conviene mirarlo antes y después de actualizar; debe ser igual):
```powershell
docker inspect bateria_db --format "{{range .Mounts}}{{.Name}}{{end}}"
```

### Recomendaciones

- ⚠️ **Nunca ejecutes `docker-compose down -v`.** La `-v` **borra la base de datos** del cliente.
- En Docker Desktop, tampoco borres nada de la sección *Volumes*.
- No cambies la contraseña de la base en el `.env` de una instalación que ya tiene datos: el programa no podría conectarse.
- Prueba la versión en tu PC antes de llevarla.
- Actualiza cuando nadie esté digitando.

### Si algo sale mal

1. Mira el error:
   ```powershell
   docker-compose logs --tail 50 backend
   docker-compose logs --tail 50 frontend
   ```
2. Para volver a la versión anterior, copia los archivos que guardaste en el paso 3 de nuevo en la carpeta de siempre y ejecuta `docker-compose up --build -d`.
3. Si la versión nueva cambió la base de datos (lo dirán sus novedades), restaura además la copia del paso 2 siguiendo [GUIA_BACKUP.md](GUIA_BACKUP.md).

---

## Versiones

La versión instalada se ve abajo en el menú lateral. Al hacer clic se abre la lista de novedades.

| Cambia | Cuándo | Ejemplo |
|---|---|---|
| 1.0.**1** | Corrección pequeña | Arreglar una gráfica |
| 1.**1**.0 | Función nueva | Mostrar la versión en pantalla |
| **2**.0.0 | Cambio muy grande | Rediseño o nueva forma de trabajar |

**Para sacar una versión nueva:**

1. Agrega la versión **al principio** de la lista en `frontend/src/version.ts`, con su fecha y sus cambios en lenguaje sencillo. De ahí salen el número en pantalla y las novedades. Si cambia la base de datos, dilo en las novedades.
2. Ejecuta las [pruebas](#pruebas-automáticas).
3. Guarda y marca la versión en Git:
   ```powershell
   git add -A
   git commit -m "Version 1.1.0"
   git tag -a v1.1.0 -m "Version 1.1.0"
   git push origin main --tags
   ```

`git tag` muestra las versiones marcadas.

> [!CAUTION]
> Nunca subas a GitHub copias de la base de datos ni Excel con personas, aunque sean de prueba. Borrarlos después **no** los quita del historial. El `.gitignore` ya bloquea `.sql`, `.xlsx` y `.csv`.

La **versión del motor de cálculo** (`backend/app/calculations/version.py`) es independiente. Se guarda con cada resultado y solo cambia si cambian las fórmulas o los baremos.

---

## Copias de seguridad

Con el programa encendido, desde su carpeta:
```powershell
powershell -ExecutionPolicy Bypass -File .\backup.ps1
```
Crea `backups\backup_AAAA-MM-DD_HHMM.sql` y conserva los 30 más recientes. Se puede programar a diario con el Programador de tareas de Windows (instrucciones dentro del script).

Para **restaurar** una copia o **pasar los datos a otro computador**, sigue [GUIA_BACKUP.md](GUIA_BACKUP.md).

> [!WARNING]
> No extraigas ni restaures la base de datos con `>` o `<` en la terminal de Windows: daña las tildes y las eñes. Usa `backup.ps1` y la guía.

> [!CAUTION]
> Las copias contienen información confidencial de los trabajadores. No las subas a internet ni las envíes sin protección.

---

## Base de Datos Externa

Muestra los dashboards a partir de un Excel, sin guardar nada en el sistema. El archivo debe ser el que genera el propio programa en **Resultados → Exportar Base de Datos Excel (.xlsx)**.

Las columnas se leen **por su posición**: no agregues, borres ni cambies de orden las columnas del Excel.

---

## Pruebas automáticas

Con el programa encendido, desde su carpeta:

```powershell
# Motor de cálculo, API y base de datos
docker run --rm -v "${PWD}/backend:/app" -v "${PWD}/official_data:/app/official_data:ro" -w /app dig_grafi_bateria-backend python -m pytest -q

# El Excel exportado, cargado en Base Externa, da lo mismo que el dashboard normal
docker exec bateria_frontend npm test
```

La segunda solo lee datos, y necesita al menos una evaluación con participantes completados.

---

## Preguntas y motor de cálculo

Según la **Regla 1** del proyecto, los cálculos y las opciones de respuesta se basan **únicamente** en la documentación oficial de `official_data/`. Esos archivos son la fuente de verdad y no se modifican.

**Semáforos** (pestaña Baremos, en Resultados y en Base Externa): hay uno intralaboral, uno extralaboral y uno de estrés. Cada celda es el promedio de la sección, clasificado con los baremos oficiales. La columna **TOTAL** es toda la empresa: el **promedio de los promedios de las secciones**, así que cada sección pesa igual aunque tenga distinto número de personas. No cambia al filtrar secciones.

**Cuestionarios** (en `official_data/`):
- Ficha de datos generales: `ficha_datos_generales.json`
- Intralaboral Forma A: `cuestionario_intralaboral_forma_a.json`
- Intralaboral Forma B: `cuestionario_intralaboral_forma_b.json`
- Extralaboral: `cuestionario_factores_extralaborales.json`
- Estrés: `cuestionario_estres.json`

**Fórmulas y baremos:** están en `backend/app/calculations/`. Convierten las respuestas en puntajes y estos en niveles de riesgo. Para auditar cómo se puntúa a una persona, consulta los PDF del Ministerio. No están en GitHub: guárdalos en la carpeta `official_data/` de tu PC.

---

## Comandos útiles de Docker

| Para | Comando |
|---|---|
| Encender | `docker-compose up -d` |
| Encender aplicando cambios del programa | `docker-compose up --build -d` |
| Apagar (los datos se conservan) | `docker-compose stop` |
| Apagar y quitar los contenedores (los datos se conservan) | `docker-compose down` |
| Ver si está encendido | `docker-compose ps` |
| Ver los registros (salir con `Ctrl + C`) | `docker-compose logs -f` |
| ⚠️ **No usar: borra la base de datos** | `docker-compose down -v` |
