# Landing de Cabina

Página estática (HTML + CSS, sin build) para `cabina.daniel-pereda.dev`, con el sistema visual de daniel-pereda.dev.

- `index.html`: versión en inglés (principal y `x-default`). `es/index.html`: versión en español. Se enlazan con `hreflang`.
- `estilo.css`: tokens y componentes del portafolio (crema, tinta, azul `#3354e8`, Archivo condensada, Inter, Playfair cursiva, Caveat).
- `pagina.js`: botones «Copiar» de los comandos y pausa de la cinta con «reducir movimiento».
- `fonts/`: las fuentes recortadas del portafolio (OFL 1.1, ver `fonts/LICENCIAS.md`).
- `img/consola.jpg`: captura de la consola con la cámara simulada. `img/og.jpg` y `img/og-es.jpg`: imágenes para compartir (1200×630).

## Verla en local

```
python -m http.server 8767 --directory site
```

## Publicación

- **Vercel:** proyecto `cabina`, conectado a este repositorio, con *Root Directory* `site`, sin framework ni comando de build. Cada push a la rama de producción vuelve a publicar.
- **Dominio:** `cabina.daniel-pereda.dev`, con un CNAME en Cloudflare hacia Vercel (sin proxy, nube gris).
- **Descargas:** los botones apuntan a `https://github.com/Dagel4k/cabina` (atributo `data-repo`). Funcionan cuando el repositorio es público.
- **Medición:** la propiedad de dominio `daniel-pereda.dev` en Search Console cubre el subdominio; enviar `sitemap.xml` y avisar por IndexNow.
- Si cambia la consola, regenerar las capturas (`img/consola.jpg`, `img/og*.jpg`).
