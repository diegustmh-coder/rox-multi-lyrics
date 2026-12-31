# Multi Lyrics para rox

[English](README.md)

Plugin para el reproductor [rox](https://github.com/zealsprince/rox) que busca letras sincronizadas en LRCLIB, NetEase, QQ Music y Kugou.

- Comprueba título, artista, duración y versión, y compara las fuentes entre sí. Solo guarda por su cuenta las coincidencias claras; las dudosas las eliges tú.
- Usa los motores en el orden que elijas.
- Llena una carpeta entera de archivos `.lrc`, con o sin subcarpetas. Las canciones repetidas se consultan una sola vez.
- Nunca reemplaza un `.lrc` con tiempos. Si no los tiene, antes guarda una copia.
- Prefiere la letra sincronizada que ya trae la canción. Si una coincidencia clara la contradice, eliges tú.
- Quita por defecto los tiempos palabra por palabra, para reproductores que no los leen.

![Página inicial del panel](docs/images/home.png)

## Instalar

**¿Usas un agente de IA?** Dale esto: `Instala este plugin siguiendo https://github.com/diegustmh-coder/rox-multi-lyrics/blob/main/AGENTS.md`

Necesitas rox 2.5 o posterior y Python 3.9 o posterior.

1. Descarga [`multi-lyrics.roxp`](https://github.com/diegustmh-coder/rox-multi-lyrics/raw/main/dist/multi-lyrics.roxp).
2. En rox, abre Settings > Plugins, activa Enable Plugins, pulsa Install y elige el archivo.
3. Activa el plugin y después su interruptor Lyrics.
4. Abre [la ventana de Multi Lyrics](#abrir-la-ventana-de-multi-lyrics) y activa [la letra en el panel Lyrics](#ver-la-letra-mientras-suena-la-canción).
5. Opcional: apaga LRCLIB en Settings > Providers. Rox también lo consulta por su cuenta, y esa copia puede traer tiempos por palabra.

El plugin funciona **sin confinar** (unconfined), fuera del sandbox de rox, porque el sandbox no permite guardar `.lrc` junto a tu música. Solo escribe `.lrc` en la carpeta que indiques, y sus informes y copias en la carpeta de datos de rox.

Al instalar una versión nueva, rox apaga el plugin. Vuelve a encenderlo en Settings > Plugins.

## Abrir la ventana de Multi Lyrics

En el menú de rox: **Window > New Window from Panel > Plugins > Multi Lyrics** (en español, Ventana > Ventana nueva desde un panel).

¿La prefieres como pestaña, junto a Library y Playlists? En rox 2.5.2 para Windows, añadirla desde el menú Paneles cerró rox. Un agente de IA puede ponerla con rox cerrado: los pasos están en [AGENTS.md](AGENTS.md#optional-put-the-panel-in-a-tab).

## Ver la letra mientras suena la canción

1. En **Settings > Plugins**, enciende **Multi Lyrics** y su interruptor **Lyrics**.
2. En **Settings > Providers**, sección **Lyrics**, enciende **Look Up When a Track Starts** (en español, Buscar al empezar una pista). **Sin esto el panel dirá siempre «No lyrics»**, aunque la canción tenga su `.lrc`.
3. Abre la pestaña **Lyrics** de rox.
4. En Multi Lyrics, abre **Already have lyrics**, luego una canción, y haz doble clic en la primera fila.

La primera vez tarda unos 2 segundos. La línea que suena se marca, y al hacer clic en otra la canción salta ahí.

![La letra en el panel Lyrics, a la izquierda, y Multi Lyrics a la derecha](docs/images/panel-lyrics.png)

Con esa opción encendida, rox también busca y guarda por su cuenta letras para las canciones de tu biblioteca que no tengan. Si escuchas línea por línea, la línea se marca en la lista de Multi Lyrics y el panel Lyrics queda vacío.

## Usar

Haz clic derecho en una parte vacía del panel para ver su menú:

- **Buscar letras de una carpeta...** te pide la carpeta y guarda un archivo .lrc junto a cada canción. El avance se ve en la ventana de tareas.
- **Orden de los motores...** decide cuál gana y apaga los que no quieras.
- **Probar los motores**.

![Menú del panel](docs/images/menu.png)

### Buscar y comprobar la letra de una canción

1. Abre **Canción que suena ahora** (solo en Windows), escribe un nombre en el buscador o abre una carpeta. Después abre la canción.
2. Verás la letra de cada motor, con su duración y por qué encaja o no.

   ![Letras encontradas de una canción](docs/images/choices.png)
3. Abre una y haz doble clic en una línea. La canción suena desde ahí y el color avanza con cada línea.

   ![La línea que suena aparece resaltada](docs/images/lines.png)
4. Si es la correcta, haz clic derecho en cualquier línea y elige **Guardar esta letra**.

Si la canción ya tiene letra, sale primero **Tu letra guardada** y debajo las demás, por si la tuya está mal. Al guardar otra se hace antes una copia.

Las canciones con letra están en **Ya tienen letra**. Las dudosas de la última búsqueda esperan en **Requieren que elijas**. Las que ningún motor tiene están en **Sin encontrar**: haz doble clic en una para oírla. Una lista que ya está en pantalla muestra los cambios al volver a abrirla.

La mayoría de las capturas son de las versiones 1.4 y 1.6, con rox en inglés. Desde entonces la página inicial tiene la fila **Canción que suena ahora**, y las letras guardadas están todas en **Ya tienen letra**. Las letras salen difuminadas porque pertenecen a sus dueños.

En Settings > Plugins eliges si aceptas letras palabra por palabra.



## Canciones que nadie tiene: Musixmatch

El plugin no consulta Musixmatch: solo te abre su búsqueda. Para guardar una letra que estás viendo allí hay un script aparte para el navegador, [`musixmatch-guardar-lrc.user.js`](extras/musixmatch-guardar-lrc.user.js).

### Instalar el script, una sola vez

1. Instala [Tampermonkey](https://www.tampermonkey.net/) en tu navegador.
2. En Chrome, haz clic derecho en su icono, elige **Administrar extensión** y activa **Permitir secuencias de comandos del usuario** (Allow User Scripts). Sin ese permiso el script no aparece.
3. Abre [este enlace](https://github.com/diegustmh-coder/rox-multi-lyrics/raw/main/extras/musixmatch-guardar-lrc.user.js) y pulsa **Instalar**. Si solo ves el código, cópialo todo, crea un script nuevo en Tampermonkey, pégalo y guarda con Ctrl+S.

### Descargar una letra

1. En Multi Lyrics, abre **Sin encontrar** (Not found), haz clic derecho en la canción y elige **Buscar en Musixmatch**. Busca su título y artista. Pulsa **Abrir enlace** (Open Link) en el aviso. Para cambiar antes la búsqueda, elige **Editar la búsqueda y abrir Musixmatch...**: escoge otro artista o título, o escribe la tuya.
2. En la web, abre la canción correcta. Abajo a la derecha sale un cuadro con el número de líneas y la duración.
3. **Compara la duración con la de tu archivo.** Si no coincide, es otra versión y la letra irá desfasada.
4. Pulsa **Descargar .lrc**. Si el cuadro pide reproducir la canción, inicia sesión y dale a reproducir.
5. Pon el archivo en la carpeta de la canción, con el mismo nombre que ella: `Artista - Título.mp3` y `Artista - Título.lrc`.
6. Abre de nuevo Multi Lyrics: la canción pasa sola a **Ya tienen letra**.

El script lee solo la canción que tienes abierta, y no descarga en masa. Si Musixmatch cambia su página puede dejar de funcionar. Las letras tienen derechos de autor: revisa las condiciones de Musixmatch, úsalas solo para ti y no las publiques.

## Conviene saber

Si se mete otra canción mientras escuchas línea por línea, la cola aún tiene líneas añadidas con Reproducir a continuación o Añadir a la cola. Pulsa **Reproducir** encima de la letra: reemplaza la cola. Saltar por líneas requiere un MP3; los demás formatos suenan enteros, con una marca por línea en la barra de avance.

Salvo LRCLIB, son API privadas sin soporte público: pueden cambiar o dejar de funcionar, y sus condiciones quizá no permitan este uso. El artista, el título y la duración de lo que buscas se envían a las fuentes activas. Las letras pertenecen a sus dueños.

## Desarrollo

```sh
python -B -m unittest discover -s tests   # las pruebas de carpeta necesitan ffmpeg
python -B tests/live.py                   # consulta los servicios reales
python tools/build.py                     # crea dist/multi-lyrics.roxp, que se guarda en el repositorio
rox --check dist/multi-lyrics.roxp
```

Licencia MIT.
