# fragrance-shop

Sitio de Fragrance Shop SV (fragranceshopsv.com).

**No edites los `.html` a mano.** Se generan desde `productos.json` y `marcas.json`:

    python3 build.py

Necesita Python 3 y Pillow (`pip install pillow`).

- **Cambiar un precio:** cambia `precio` en `productos.json` y corre el script. Se actualiza en todo el sitio y en los mensajes de WhatsApp.
- **Quitar un perfume:** borra su bloque en `productos.json`. El script borra su página.
- **Agregar un perfume:** pon la foto (fondo blanco) en `imagesandstuff/catalogo/`, copia un bloque de `productos.json` y cambia los datos. `id` y `pagina` no se pueden repetir.
  - `genero`: `caballero`, `dama` o los dos.
  - `aromas`: `citrico`, `fresco`, `floral`, `amaderado`, `especiado`, `dulce`. El primero decide el color.
  - `notas`: `salida`, `corazon` y `base`. Si no se conoce ese orden, usa solo `general`.
- **Cambiar los seis perfumes de la portada:** edita la lista `REPISA` al inicio de `build.py`.
- **Cambiar la foto de un perfume:** reemplázala en `imagesandstuff/catalogo/`, borra su `.webp` de `imagesandstuff/web/` y corre `build.py`. El fondo blanco se quita solo, a tamaño original (en Mac; la primera vez necesita `pip3 install numpy opencv-python`). Si la foto trae sombra, agrega `"id": {"sombra": true}` en `herramientas/recortes.json`; las demás opciones están explicadas en `herramientas/recortar.py`.
  - Opcionales: `notas`, `arabe` (sale en Fragancias Árabes), `destacado` (orden en la página de inicio).
