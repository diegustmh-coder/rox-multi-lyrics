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
4. Opcional: apaga LRCLIB en Settings > Providers. Rox también lo consulta por su cuenta, y esa copia puede traer tiempos por palabra.

El plugin funciona **sin confinar** (unconfined), fuera del sandbox de rox, porque el sandbox no permite guardar `.lrc` junto a tu música. Solo escribe `.lrc` en la carpeta que indiques, y sus informes y copias en la carpeta de datos de rox.

## Usar

Abre el panel desde el menú de rox: Ventana > Ventana nueva desde un panel > Plugins > Multi Lyrics. En rox 2.5.2 para Windows, añadirlo a la ventana principal desde el menú Paneles cerró rox, así que allí usa la ventana aparte.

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

Las dudosas de la última búsqueda esperan en **Requieren que elijas**. Las que ningún motor tiene están en **Sin encontrar**: haz doble clic en una para oírla. Una lista que ya está en pantalla muestra los cambios al volver a abrirla.

Las capturas son de las versiones 1.4 y 1.6, con rox en inglés; la página inicial tiene ahora una fila más, **Canción que suena ahora**. Las letras salen difuminadas porque pertenecen a sus dueños.

En Settings > Plugins eliges si aceptas letras palabra por palabra.

## Canciones que nadie tiene

Abre una canción en el panel, o busca su nombre, y pulsa **Buscar en Musixmatch**. También está en el menú del panel y en el clic derecho de cada canción. Se abre la búsqueda en la web de Musixmatch, donde compruebas si la letra corresponde. El plugin nunca consulta Musixmatch ni copia nada de allí: Musixmatch no lo permite sin licencia.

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
