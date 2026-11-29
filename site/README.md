# Landing de Osmo Studio

Página estática (HTML + CSS, sin build) para `osmo.daniel-pereda.dev`, con el sistema visual de daniel-pereda.dev.

- `index.html`: texto, metadatos, datos estructurados (SoftwareApplication) y el script de los botones «Copiar».
- `estilo.css`: tokens y componentes del portafolio (crema, tinta, azul `#3354e8`, Archivo condensada, Inter, Playfair cursiva, Caveat).
- `fonts/`: las fuentes recortadas del portafolio (OFL 1.1, ver `fonts/LICENCIAS.md`).
- `img/consola.jpg`: captura de la consola con la cámara simulada. `img/og.jpg`: imagen para compartir (1200×630).

## Verla en local

```
python -m http.server 8767 --directory site
```

## Antes de publicar

1. **Repositorio público.** Los botones de descarga apuntan a `https://github.com/Dagel4k/osmo-control` (atributo `data-repo`). Ese repositorio todavía no existe: créalo o cambia la URL en los 4 enlaces.
2. **Nombre del producto.** «Osmo» es marca de DJI. Ver la nota en el reporte antes de publicar con ese nombre y ese subdominio.
3. **Vercel.** Proyecto nuevo con este repo, *Root Directory* `site`, sin framework ni comando de build. Dominio `osmo.daniel-pereda.dev` (CNAME a `cname.vercel-dns.com` en el DNS del dominio).
4. **Medición.** Dar de alta el subdominio en Search Console (la propiedad de dominio `daniel-pereda.dev` ya lo cubre si es de tipo «Dominio»), enviar `sitemap.xml` y avisar por IndexNow.
5. **Captura.** Si cambia la consola, regenerar `img/consola.jpg` y `img/og.jpg`.
