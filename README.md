# plantiYA!

*(antes Cartel Express)*

Cartelería por proyectos y cierres de vídeos promocionales, manejable desde el móvil.

- **Proyectos → piezas** en 16:9, 9:16, Stories, Feed 4:5, Feed 1:1, A4 o tamaño personalizado.
- **Tipos de pieza**: 🖼️ Cartel (estático), 🎬 Animación (MP4 con entradas/salidas animadas por caja, fondo con Ken Burns o degradado en movimiento y música; también foto de cualquier instante) 🔚 Cierre animado (la animación encima de los últimos segundos de tu vídeo o añadida al final, con el audio respetado) y 📸 Portada de reel (plantilla encima de un fotograma de tu vídeo; se exporta a 1080×1920, cuadrícula 3:4 o tamaño libre).
- **Fondo** de color, degradado (2–3 colores con dirección) o imagen. **Formas** (rectángulo, círculo, línea, triángulo, estrella, flecha y bocadillo, con texto dentro), **marcos**, **fotos redondas** y **giro** de cualquier caja.
- **Textos animados** (máquina de escribir, palabra a palabra) y **estilos de animación de un toque** (Elegante, Cómico, Cine, Dinámico…).
- **Guías** por formato: centro, tercios, márgenes, zonas que tapa Instagram, recorte 3:4 del perfil, zona segura 16:9 y sangrado A4.
- **Editor táctil**: cajas de texto e imagen, fondo de color o foto, fuentes propias, ajuste automático del texto, borde, sombra, interlineado, espacio entre letras y palabras…
- **Usar una pieza**: exportar PNG/JPG o añadirla a un vídeo (encima del final con el audio intacto, o añadida al final).
- **Copia automática en Google Drive** (Mi unidad › plantiYA! › proyecto) si Google Drive para ordenador está instalado.
- **Actualización desde la propia app** (⚙️ Ajustes → Buscar actualización).

## Instalar (Windows)

1. Instalar Python desde python.org marcando **"Add python.exe to PATH"**.
2. Instalar FFmpeg: `winget install Gyan.FFmpeg`
3. Descargar este repositorio (botón verde **Code → Download ZIP**) y descomprimirlo.
4. Doble clic en **Arrancar Cartel Express.bat**.
5. Abrir en el navegador `http://localhost:5080` (o desde el móvil con Tailscale: `http://IP-DEL-SERVIDOR:5080`).

## Instalarla como app en el móvil

Chrome solo permite instalar apps desde direcciones seguras (`https://`). Con Tailscale:
1. En el panel de Tailscale (login.tailscale.com/admin/dns) activar **MagicDNS** y **HTTPS Certificates**.
2. En el servidor, en una ventana de comandos como administrador: `tailscale serve --bg --https=8443 5080`
   (el puerto 8443 evita pisar otras apps que ya usen la dirección principal, como BEA).
3. Abrir en el móvil `https://NOMBRE-DEL-SERVIDOR.TU-RED.ts.net:8443` → menú de Chrome → **Instalar aplicación**.

Archivos útiles:
- `Arrancar escondido.vbs` — arranca sin ventana (ideal para el inicio de Windows).
- `Parar Cartel Express.bat` — la detiene.
- `Abrir puerto (como administrador).bat` — abre el puerto 5080 en el firewall.

Los datos (proyectos, fuentes, imágenes subidas) se guardan en la carpeta `cartel_datos`, que no forma parte del repositorio.
