# iRiS local

Estos cambios son para un fork personal de iNiR Hub. La rama integra iRiS 2.33.177 de `snowarch/inir-hub` en `edfd44b`.
El instalador también admite el diseño anterior de iRiS 2.33.170 en `71212db`.
El parche de geometría viene del [cambio oficial de snowarch](https://github.com/snowarch/inir-hub/commit/ceb3f1b3ae1b790d60ee01a806c203f1c365301f).

## Cómo se actualiza

Cada seis horas, con hasta diez minutos de margen, el temporizador consulta ambas ramas oficiales y el catálogo.
En el perfil con `~/.local/state/iris-lothe/forks-enabled`, integra cada `main` de Snowarch en la rama `iris-lothe` de su fork.
Usa copias independientes en `~/.local/state/iris-lothe/repos`. Las carpetas de desarrollo quedan fuera.
Antes de subir cambios a las dos ramas personales, prueba la pareja en un entorno aislado con Bubblewrap.
Un conflicto o una prueba fallida detiene el ciclo. Cada repositorio recibe su propio envío.
Si solo se completa el primero, el instalador espera a que ambos coincidan con la pareja probada.

El instalador oficial conserva los permisos y las versiones del catálogo. Puede reiniciar iNiR cuando cambia el motor.
El temporizador aplaza la instalación si la sesión está bloqueada o iNiR no responde.
El perfil usa los archivos probados de los forks cuando coinciden los originales. Los demás perfiles siguen usando los parches.
El registro de cambios está en `~/.local/state/iris-lothe/forks.json` y las copias en `~/work/_backups/AAAA-MM/iris-lothe/`.
`python3 -B test_fork_sync.py` prueba las fusiones y los conflictos con repositorios locales desechables.

### Cambios en iRiS 2.33.177

El parche 250 conserva la última curva de Signos vitales mientras las ventanas cubren el escritorio.
La gráfica retoma las muestras actuales al volver, al editar, al pasar el puntero o al abrir la vista general.
Los números, los colores de alerta y el historial del servicio siguen activos.
Comprueba ambos ciclos con `python3 test_trends.py`.

La versión oficial ya reserva el espacio de desplazamiento y elige un solo efecto para el vidrio de los widgets.
Con `IrisThemeStage.qml` presente, el instalador usa los parches `177-gallery`, `177-island` y `177-blur` para las partes que cambiaron.
La galería conserva la proporción nueva y comparte el tamaño de decodificación entre las tarjetas visibles.
Otras vistas conservan su tamaño original. El nuevo panel de tipo dashboard se carga solo al abrirlo.

### Agentes

Los iconos de Claude y Codex son adaptaciones locales de [LobeHub](https://github.com/lobehub/lobe-icons) con licencia MIT. El de [OpenCode](https://opencode.ai/brand) usa la versión para fondo claro. Si el proveedor no se reconoce, se muestran las terminales de Agentes.

El parche `260-agents` añade tres vistas en iRiS 2.33.177. En Ajustes → Fuentes → Signos vitales puedes activar cada una por separado.

- En Signos vitales, pulsa **Agentes** para ordenar la lista por CPU, RAM o tiempo abierto. Pulsa una fila para ver su historial.
- En la isla, pulsa las dos terminales superpuestas para ver los tres primeros. **Ver todos** abre la lista completa. También puedes usar `inir iris page agents`.
- En el monitor del escritorio, pulsa el icono de las terminales que aparece al pasar el puntero. Las flechas cambian de agente y el pulso vuelve a los sensores. El nombre abre el detalle si activaste Agentes en la isla.

El lector usa los grupos de procesos de Linux de Claude Desktop y T3. Cuenta cada proceso de Claude en el árbol de su sesión más cercana. Excluye la interfaz de Claude Desktop. Cada grupo de T3 puede reunir varias conversaciones del mismo proveedor. El tiempo abierto incluye las pausas.

El 100 % equivale a un núcleo lógico. La CPU usa diferencias entre muestras cada dos segundos. En Claude se cuentan los procesos observados en ambas muestras. En T3 se usa el contador del grupo. Los gráficos de las filas siempre muestran CPU. El detalle usa hasta 30 intervalos. La RAM proporcional (PSS) reparte las páginas compartidas. Se actualiza cada 20 segundos y muestra una raya si falta una lectura.

Las tres vistas comparten un proceso que se detiene cuando se oculta la última vista o se bloquea la pantalla. El historial solo vive en memoria. El lector no abre los mensajes, los títulos ni los argumentos de los procesos.

Pruebas locales desde esta carpeta

```sh
python3 -B test_agents.py
python3 -B test_overlay.py
python3 -B test_update.py
```

### Widget Espacios de trabajo

Si instalaste el widget, el parche `140-lanes` guarda hasta 64 resultados de búsqueda de iconos, incluidos los fallidos.
El widget descarta esos resultados al cambiar el catálogo, las opciones de búsqueda o el tema de iconos.

### Widget Red

El parche `230-traffic` conserva el último minuto de tráfico cuando iNiR considera que las ventanas cubren el fondo.
Al mostrar el escritorio, abrir la vista general, editar el widget o apuntarlo con el ratón, actualiza las curvas con esas muestras.
Si configuras el fondo para que nunca se pause, la gráfica sigue activa. La pausa por pantalla completa sigue las reglas de energía de iNiR.

El Hub actualiza cada widget y la familia por separado. El instalador omite los widgets ausentes y conserva cada original para restaurarlos juntos.
Si hay un conflicto, revisa el registro antes de volver a aplicar los cambios.

## Consultar el estado

```bash
systemctl --user list-timers iris-lothe-update.timer
journalctl --user -u iris-lothe-update.service -n 25
journalctl --user -u inir.service -n 50
python3 ~/.local/share/iris-lothe/overlay.py status
```

El último comando devuelve 0 si los archivos coinciden con el último ajuste y 3 si han cambiado.

## Pausar y revertir

Espera a que termine cualquier actualización en curso. Si quieres pausar solo las actualizaciones, ejecuta únicamente el primer comando.
Para volver a la versión oficial, ejecuta el resto con la pantalla desbloqueada. Recarga la interfaz solo si la restauración termina sin errores.

```bash
systemctl --user disable --now iris-lothe-update.timer
touch ~/.local/state/iris-lothe/disabled
python3 ~/.local/share/iris-lothe/overlay.py restore &&
    ~/.local/share/inir/runtime/current/bin/qs -p ~/.config/quickshell/inir ipc call dev reload
```

El comando de restauración rechaza los archivos modificados por terceros. Nunca copies una versión antigua sobre otra nueva.

## Reactivar

```bash
rm -f ~/.local/state/iris-lothe/disabled
systemctl --user enable --now iris-lothe-update.timer
systemctl --user start iris-lothe-update.service
```

## Pruebas locales

Ejecuta estos comandos desde esta carpeta. Necesitas `qml6`, el entorno de Qt de iNiR y el commit base en Git.

```bash
python3 test_gallery.py
python3 test_idle.py
python3 test_glass.py
python3 test_blur.py
python3 test_controls.py
python3 test_open.py
python3 test_icons.py
python3 test_icons.py ../../widgets/workspaces/WorkspaceLanes.qml
python3 test_vitals.py
python3 test_workspaces.py
python3 test_dock.py
python3 test_joins.py
python3 test_traffic.py
python3 test_overlay.py
python3 test_update.py
```

La primera prueba usa la cuadrícula y el reloj reales con tarjetas simplificadas en Qt fuera de pantalla.
Las otras pruebas usan copias temporales. La última simula Git remoto, el instalador y la comunicación con el escritorio.
Si cambias los módulos, actualiza también los parches y repite las pruebas antes de copiarlos a la instalación.

## Ahorro de trabajo en las islas

El parche 40-idle evita mantener capas de animación para indicadores inmóviles. Suspende el visualizador oculto y concentra cada actualización de audio en un solo cálculo.

En iRiS 2.33.177, el parche `170-playback.patch` reutiliza el límite de cada banda para calcular la siguiente.
Compara los niveles durante ese mismo recorrido y conserva el objetivo si nada cambia.
El visualizador de la isla y el de la burbuja lateral comparten este cálculo.

El parche `180-camera.patch` ajusta el paso entre el reloj y la cámara en iRiS 2.33.177.
Solo el punto verde de la fila de cámara toma muestras de brillo cada 16 ms. Conserva la fase y el ciclo de 1,4 segundos.
Cuando la cámara ocupa la isla, el reloj oculto deja de reservar espacio para otro punto verde.
La detección de cámara y los avisos visibles siguen activos.

En Halo, si el reloj ya tenía su panel preparado, lo conserva hasta ocho segundos durante un aviso de cámara.
Los botones ocultos se actualizan al acercar el puntero o al abrir el panel.
Al interactuar, la isla sigue abriendo la actividad. La pantalla de bloqueo y el modo de pantalla completa cancelan la precarga.
`python3 test_open.py` comprueba la reutilización, el destino del clic y el vencimiento con los controles QML de la isla y páginas simuladas.

Ejecuta `python3 test_idle.py` para comprobar el reposo, la reactivación, el cambio de estilo y la condición de carga de la capa auxiliar. La prueba usa los dos componentes QML reales, con una fuente de audio y una capa de ventana simuladas. El instalador repite la prueba con los archivos de cada actualización antes de aplicarlos.

Las barras, los puntos y el anillo usan las muestras de audio como reloj. Cada muestra actualiza la forma con la curva cúbica de iRiS. Si dejan de llegar cambios, un temporizador termina el movimiento y se detiene. El modo de onda conserva su trazo directo. La pantalla mantiene su frecuencia. En pantallas de alta frecuencia, el visualizador muestra menos posiciones intermedias entre muestras.

La prueba incluye una nota sostenida, el fin del movimiento, la pausa durante una transición y el modo sin animaciones.

## Vidrio de las islas

En esta versión, las islas usan `IrisField`. La condición auxiliar que prueba `test_idle.py` en `IrisMorphSurface` no demuestra un ahorro de vidrio en las islas.

El parche `50-glass.patch` evita recorrer las uniones si la pieza y el marco ya usan el mismo material.
Prepara los datos de las piezas presentes y limpia los espacios libres al retirar una pieza.

En Liquid sin desenfoque ni ajustes de color, iRiS puede reutilizar la textura que ya preparó al encuadrar el fondo.
Debe tener la resolución exacta y los niveles de detalle que necesita la lente. Las fotos sin ese paso mantienen el filtro original.

`test_glass.py` comprueba la selección de textura, el color, las uniones y la retirada de piezas.
Usa los dos archivos QML del parche con un fondo y estilos simulados. No mide la GPU.
El instalador repite esta prueba antes de aplicar cambios y conserva la copia oficial para restaurarla.

## Desenfoque

El parche `60-blur.patch` ajusta las capas que Qt prepara al crear el vidrio de fondo.
Con el control de iRiS entre el 20 % y el 30 %, prepara tres niveles. Del 35 % al 55 %, prepara cuatro.
Desde el 60 % mantiene los cinco niveles originales. El radio efectivo se conserva.
Al bajar la intensidad, Qt puede mantener capas creadas antes. Liquid conserva su propio radio.

Los widgets que dibujan su propia superficie cargan solo la lente Liquid o el desenfoque normal.
Los widgets sin sombra de texto omiten su efecto hasta que lo necesitan.

`test_glass.py` comprueba los radios y los cambios de intensidad.
`test_blur.py` ejecuta las secciones del widget que eligen el efecto y la sombra, con una lente simulada.

## Movimiento de las islas

El parche `50-glass.patch` también ajusta el dibujo con el vidrio apagado.
Cuando una isla se mueve, Qt solo consulta los datos de las posiciones ocupadas.
Las posiciones vacías conservan el valor cero hasta que cambia el número de piezas.
Las piezas con un solo radio comparten ese valor en las cuatro esquinas.
El marco elige la misma zona libre sin crear cuatro objetos temporales por intersección.

`test_glass.py` cuenta las lecturas durante el movimiento y comprueba los cambios de tamaño del grupo.
Si todos los archivos instalados coinciden con el registro, el instalador prueba cada actualización sobre la copia original.
`test_overlay.py` comprueba que al deshacer el cambio se recuperan los archivos oficiales.

## Centro de control

El parche `70-controls.patch` crea las listas de audio, pantalla, sistema, Wi-Fi y Bluetooth al abrirlas por primera vez.
Cada lista conserva su estado mientras exista el panel. El brillo se consulta solo si está disponible en los controles visibles.
El reproductor conserva los botones del diseño visible y cambia el icono de pausa sin reconstruirlos.
La ficha omite las consultas periódicas de posición porque carece de línea de tiempo.

`test_controls.py` ejecuta los fragmentos QML del panel con servicios y listas simulados.
Comprueba la primera apertura, el cambio de lista, la edición, los controles de reproducción y el temporizador de brillo.

## Apertura del reloj

El parche de la isla prepara el panel central de Halo cuando iNiR termina el arranque diferido.
Solo lo conserva si la isla agrupada está visible en la pantalla activa y el reloj abre el escritorio.
Al ocultarlo, iRiS conserva los objetos del panel en memoria. Los módulos personalizados deben detener sus consultas cuando el panel está cerrado.
El centro de control y las otras páginas conservan su plazo de ocho segundos tras la interacción.

`python3 test_open.py` comprueba la selección del reloj con música, los cambios de pantalla, el bloqueo y el vencimiento del plazo.
El instalador repite la prueba en cada actualización que cambia los archivos.

## Iconos al cambiar de ventana

El parche `90-icons.patch` evita que el dock y el buscador repitan la misma búsqueda de iconos al cambiar el foco.
iRiS sigue dando prioridad al icono que declara cada aplicación. Si falta, guarda el resultado de la búsqueda alternativa.
Conserva hasta 64 resultados en memoria. Los descarta cuando cambia el catálogo de aplicaciones, la configuración de búsqueda o el tema de iconos.

Si el catálogo no encuentra nada, iRiS usa el icono genérico sin repetir la búsqueda en el servicio de temas.
La primera búsqueda de una aplicación desconocida aún puede tardar. `python3 test_icons.py` comprueba la reutilización, los cambios de catálogo y tema, y el límite de memoria.

### Indicador de CPU en la barra

El parche `240-hidden-vitals` libera la gráfica y las filas de «Signos vitales» al terminar el cierre de la tarjeta flotante.
Los anillos del reloj siguen precargados, pero dejan de recibir datos cuando Qt oculta la página.
La primera lectura al volver aparece de inmediato. Las siguientes conservan su animación.
El servicio común mantiene su historial y su frecuencia de lectura.

En iRiS 2.33.177, `100-vitals.patch` conserva la lectura numérica y la frecuencia de los sensores.
Si el cambio mueve la punta menos de un píxel de Qt, el indicador pasa directamente al valor exacto.
En movimientos mayores, conserva la curva y la duración. Dibuja el arco al avanzar al menos un píxel y al llegar al valor final.
El umbral tiene en cuenta el radio del arco y la escala que Qt indica para la pantalla.
El ajuste solo afecta al indicador de CPU de dos filas.

`python3 test_vitals.py` prueba los cambios pequeños y grandes, una lectura nueva durante la animación y el valor final.
También comprueba el indicador oculto y el modo sin animaciones.

### Cambio de ventana con el reloj cerrado

En iRiS 2.33.177, `110-workspaces.patch` conserva cada tarjeta por el identificador del espacio de trabajo.
Conserva también los iconos de las aplicaciones que siguen en la cuadrícula. La tarjeta actualiza la ventana activa y su nombre.
La precarga del reloj y los tiempos de animación se mantienen.

`python3 test_workspaces.py` usa Quickshell sin pantalla. Comprueba la identidad de las tarjetas y los iconos al cambiar de ventana.
También prueba el orden, el traslado y el cierre de ventanas, así como los espacios vacíos. La prueba simula los datos de Niri y Jay.

### Indicadores del dock oculto

En iRiS 2.33.177, `120-dock.patch` actualiza el ancho y el color de cada indicador sin animarlos cuando el dock queda oculto.
Las alertas vuelven a pulsar al mostrarlo. El dock conserva las animaciones mientras entra y sale de la pantalla.

`python3 test_dock.py` prueba la cuadrícula de indicadores en Quickshell sin pantalla.
Simula dos ventanas del mismo programa y comprueba el foco, las alertas, la minimización y la orientación vertical.

### Bordes de la isla y los avisos

En iRiS 2.33.177, `130-joins.patch` filtra una vez las formas que pueden unirse al marco cada vez que cambia la geometría.
El cálculo descarta una pareja si la separación horizontal o vertical ya supera o iguala el límite.
Mantiene el orden de las formas y la primera coincidencia en caso de empate.

`python3 test_joins.py` comprueba el cálculo en Quickshell con avisos, uniones múltiples, distancias límite y formas superpuestas.

### Procesos auxiliares de iNiR

El parche opcional `150-sensors.patch` afecta a servicios compartidos de iNiR 3.2.1, fuera del catálogo del Hub.
Si detecta una única tarjeta gráfica NVIDIA principal, reutiliza `nvidia-smi` con el intervalo configurado.
Detiene el proceso al apagar la medición o cambiar el intervalo. Si falla o deja de responder, recupera la consulta individual.
Los equipos con varias tarjetas conservan la consulta original.

Para la cámara, iNiR usa la ruta que ya conoce para ejecutar `camera-snapshot`.
Conserva el control cada cinco segundos, los avisos al conectar dispositivos y la alternativa para instalaciones antiguas.
La prueba `python3 test_sensors.py` simula las lecturas y los fallos en una sesión temporal sin pantalla.

El instalador comprueba por separado el contenido y la entrada de cada archivo en `.inir-manifest`.
Omite las versiones desconocidas y las ediciones locales. El estado 0 admite esas omisiones.
El temporizador restaura los originales antes de ejecutar el instalador oficial. Si este falla, intenta recuperar los ajustes compatibles.
El repositorio oficial y el manifiesto quedan intactos. Para una actualización manual, ejecuta primero
`python3 ~/.local/share/iris-lothe/overlay.py restore-sensors`. El próximo inicio vuelve a aplicar los cambios compatibles.

### Visualizador de audio

El parche opcional `160-cava.patch` elige una copia privada de CAVA para iNiR 3.2.1.
Mantiene la selección de salida, las aplicaciones bloqueadas, los canales, la frecuencia y las barras.
El cierre del último visualizador conserva la espera de 800 ms. La salida ASCII agrupa en una escritura hasta 320 barras.
El programa prepara los cálculos de audio habituales al compilar. Para otros tamaños usa la estimación de FFTW.

La compilación local requiere Linux x86-64-v3, GCC, Autotools, Git, pkg-config, FFTW con `fftw-wisdom`, iniparser, PipeWire y PulseAudio.
Usa el [archivo de CAVA 1.0.0](https://codeload.github.com/karlstav/cava/tar.gz/15f89867908fa66baaaec8d4b9a2d684a329a0fb).
Desde este directorio, elige una carpeta de destino nueva. El script comprueba el archivo y prueba la salida y el espectro.

```sh
cava/build /ruta/cava.tar.gz ~/.local/share/iris-lothe/cava
python3 -B test_cava.py
```

El segundo comando requiere el servicio instalado. Simula los cambios de visibilidad y de filtros sin capturar sonido.
El repositorio conserva los parches y la licencia. Cada equipo genera su propio ejecutable.
El inicio y el temporizador no descargan ni compilan CAVA.

El lanzador comprueba la huella de `/usr/bin/cava` de CachyOS 1.0.0-2.1 y la de la copia privada.
Si cambia el paquete, se antepone otro programa en `PATH` o falla la comprobación, el próximo inicio usa el CAVA del sistema.
Para desactivar solo esta mejora, cambia el nombre de `~/.local/share/iris-lothe/cava/run`.
Antes de admitir otra versión, valida de nuevo el código de CAVA y las pruebas. Si cambia el servicio oficial, el instalador omite su parche.
