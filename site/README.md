# The PlantBot homepage

A static website: `index.html`, `style.css`, `main.js`, `favicon.svg` and the fonts in `fonts/` (Young Serif, JetBrains Mono, Caveat and Space Grotesk, kept here under the SIL Open Font License so visitors' browsers never contact another site). No build step and no outside scripts. `vercel.json` sets a strict security policy and passes `/penny` and everything under it through to Penny's blog.

PlantBot itself never reads anything in this folder.

## Preview it on your computer

In a terminal, in the PlantBot folder:

```
python3 -m http.server 8000 --directory site
```

Then open http://localhost:8000. (Penny's blog at `/penny` only works once it's online.)

## Put it online with Vercel (once)

1. On vercel.com, choose **Add New**, then **Project**, and import the PlantBot repository.
2. Next to **Root Directory**, press **Edit** and choose `site`.
3. Set the project name to `plantbot`, then press **Deploy**.

After that, every change to this folder on GitHub goes online by itself a minute or so later.

## Penny's blog at /penny

`vercel.json` passes `/penny` and everything under it to Penny's blog (penny-blog-tawny.vercel.app). For her links to work there, her Settings need **Blog folder** set to `/penny` and **Blog site address** set to the homepage's address followed by `/penny`. Then press **Update** on one of her published posts so every page is rebuilt.
