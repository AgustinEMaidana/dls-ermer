# Subí acá los archivos del juego

Arrastrá a esta carpeta (botón **Add file → Upload files** en GitHub) los archivos que sacás del APK de Dream League Soccer:
`split_InstallTimePack.apk` → `assets` → `data`

| Archivo | Para qué sirve | ¿Obligatorio? |
|---|---|---|
| `game.pak` | jugadores, atributos, equipos | sí (junto con `text.pak`) |
| `text.pak` | nombres de equipos y la letra del juego | sí (junto con `game.pak`) |
| `playerphotos.pak` | fotos de jugadores | no |
| `playerphotos_special.pak` | fotos de cartas especiales | no |
| `fe.pak` | marcos de las cartas y banderas | no (solo si cambiaron) |
| `version.txt` | una línea con el nombre de la versión, ej: `DLS 27 v170` | no |

**`fe.pak` pesa más de 25 MB** y GitHub no deja subir archivos tan grandes desde el navegador.
Partilo en pedazos (por ejemplo con 7-Zip → "Dividir en volúmenes: 20M") y subí todas las partes:
`fe.zip.001`, `fe.zip.002`… o `fe.pak.part0`, `fe.pak.part1`…

Cuando confirmes la subida (**Commit changes**), GitHub procesa todo solo y en unos minutos la página se actualiza.
Podés ver el avance en la pestaña **Actions**. Al terminar, esta carpeta queda vacía otra vez.
