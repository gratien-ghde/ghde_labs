#!/usr/bin/env python3
"""Build three audience-specific offline manuals from the versioned Markdown.
Requires Pandoc on PATH only for regeneration; Graphviz dot optional.
No dependency or change to the GHDE-Labs runtime.
"""
from __future__ import annotations

import argparse
import base64
import html
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
# Three audiences; no administration chapter or navigation in participant.html.
MANUALS = {
    "architecture.html": {
        "title": "Architecture technique GHDE-Labs",
        "description": "Composants, données, réseau, cycle de vie, conception des labs et extensibilité.",
        "groups": {
            "Architecture": [
                ("docs/architecture/ARCHITECTURE.md", "Architecture générale"),
                ("docs/architecture/DOMAIN-MODEL.md", "Modèle conceptuel et vocabulaire"),
                ("docs/architecture/YAML-CONTRACTS.md", "Contrats YAML : rôle et champs"),
                ("docs/architecture/ARCHITECTURE-REVIEW.md", "Revue et critères de validation"),
                ("docs/architecture/COMPONENTS.md", "Composants"),
                ("docs/architecture/DATA-MODEL.md", "Modèle de données"),
                ("docs/architecture/SESSION-CONTRACT.md", "Cycle de vie"),
                ("docs/architecture/NETWORK-ARCHITECTURE.md", "Réseau et accès"),
                ("docs/architecture/EXTENSIBILITY.md", "Pédagogie et extensibilité"),
                ("docs/architecture/INTERFACES.md", "CLI et API"),
                ("docs/security/SECURITY.md", "Sécurité"),
            ],
            "Conception et évolution": [
                ("docs/user-guide/LAB-DESIGN-GUIDE.md", "Conception de labs"),
                ("docs/development/DOCUMENTATION.md", "Maintenance documentaire"),
                ("INSTALL-SPRINT-05.4.0.md", "Installation et recette 05.4.0"),
                ("ROADMAP.md", "Roadmap"),
                ("CHANGELOG.md", "Changelog"),
            ],
            "Décisions historiques": [
                (f"docs/architecture/ADR-000{i}.md", f"ADR-000{i}") for i in range(1, 6)
            ],
        },
    },
    "administrateur-formateur.html": {
        "title": "Manuel administrateur et formateur GHDE-Labs",
        "description": "Installation, exploitation du dashboard, animation pédagogique, sauvegarde et diagnostic.",
        "groups": {
            "Administration et exploitation": [
                ("docs/user-guide/INSTALLATION.md", "Installation et démarrage"),
                ("docs/user-guide/TRAINER-GUIDE.md", "Manuel formateur"),
                ("docs/user-guide/MAINTENANCE.md", "Maintenance et sauvegarde"),
                ("docs/user-guide/TROUBLESHOOTING.md", "Diagnostic et recette"),
            ],
        },
    },
    "participant.html": {
        "title": "Manuel participant GHDE-Labs",
        "description": "Accéder à son lab, utiliser le terminal et l’éditeur, suivre sa progression et remettre ses travaux.",
        "groups": {
            "Votre espace de formation": [
                ("docs/user-guide/PARTICIPANT-GUIDE.md", "Guide participant"),
            ],
        },
    },
}
PAGE_FILES = {
    ROOT / path: filename
    for filename, manual in MANUALS.items()
    for group in manual["groups"].values()
    for path, _ in group
}
PAGES = {path: "doc-" + path.relative_to(ROOT).as_posix().removesuffix(".md").lower().replace("/", "-").replace(".", "-")
         for path in PAGE_FILES}

CSS = """
:root{color-scheme:light;--ink:#172b42;--muted:#52677b;--line:#d8e2eb;--nav:#112337;--accent:#1c5fb0;--paper:#fff;--bg:#edf2f7}
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:14px}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.65 system-ui,-apple-system,Segoe UI,sans-serif}
aside{position:fixed;inset:0 auto 0 0;width:282px;overflow:auto;background:var(--nav);color:#e6f0fa;padding:24px 18px;z-index:2}
.brand{font-size:21px;font-weight:750;color:#fff;line-height:1.2}.version{color:#aac5df;font-size:12px;margin:6px 0 22px}
aside label{display:block;color:#cad9e8;font-size:12px}#query{width:100%;margin:5px 0 10px;padding:10px;border:1px solid #456078;border-radius:6px;background:#1f354c;color:white;font:inherit;font-size:14px}
aside nav h2{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:#9ebbd6;margin:20px 0 6px}
aside a{display:block;color:#dbe9f5;text-decoration:none;padding:6px 9px;border-radius:5px;font-size:13px;line-height:1.4}
aside a:hover,aside a:focus-visible{background:#294968;color:white;text-decoration:none}
#results{border-bottom:1px solid #456078;padding-bottom:8px}#results a{background:#233e56;margin-bottom:4px}#results small{display:block;color:#aac5df}
main{margin-left:282px;padding:36px 5vw 60px;max-width:1600px}.hero{max-width:1050px;margin:0 auto 26px;background:#1a3756;color:#fff;padding:30px 34px;border-radius:12px}
.hero h1{font-size:30px;margin:0 0 8px;line-height:1.2;color:white}.hero p{margin:0;color:#d7e7f8}
article{max-width:1050px;margin:0 auto 24px;padding:34px;background:var(--paper);border:1px solid var(--line);border-radius:11px;overflow-wrap:break-word}
article h1{font-size:29px;line-height:1.25;color:#113c69;margin:0 0 20px}
article h2{font-size:22px;line-height:1.35;color:#1b4f7d;margin:30px 0 12px;border-top:1px solid #e6edf3;padding-top:16px}
article h3{font-size:18px;color:#24567a;margin:22px 0 8px}
article p,article ul,article ol{margin:12px 0}article a{color:var(--accent);text-decoration-thickness:1px;text-underline-offset:2px}
article img{max-width:100%;height:auto;display:block;margin:20px auto;background:#fff;border:1px solid #e2e8f0;border-radius:8px}
figure{margin:16px 0}figcaption{text-align:center;color:var(--muted);font-size:13px}
.table-scroll{overflow:auto;margin:18px 0}table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;vertical-align:top;padding:10px 12px;border:1px solid var(--line)}th{background:#e6eff9;color:#123d66}tbody tr:nth-child(even){background:#f7fafc}
code{font:0.88em ui-monospace,SFMono-Regular,Consolas,monospace;background:#edf3f9;padding:2px 4px;border-radius:3px}pre{position:relative;background:#152b40;color:#e3effb;border-radius:8px;padding:18px;overflow:auto;line-height:1.55;font-size:13px}pre code{background:none;color:inherit;padding:0;white-space:pre}
.copy{display:block;margin-left:auto;border:1px solid #4f7390;color:white;background:#254662;padding:4px 10px;border-radius:5px;cursor:pointer;font:inherit;font-size:12px}
.back{display:inline-block;margin-top:24px;font-size:13px}.label{font-size:12px;color:var(--muted);margin:0 0 12px}.historical{color:#775522;background:#fff2cf;padding:8px 12px;border-radius:5px}
footer{max-width:1050px;color:var(--muted);margin:12px auto;font-size:13px}
:focus-visible{outline:2px solid #5ea7f3;outline-offset:3px}
@media(max-width:850px){aside{position:relative;width:auto;max-height:360px}main{margin-left:0;padding:16px}article{padding:22px}.hero{padding:24px}article h1{font-size:25px}table{min-width:560px}}
@media print{aside,.copy,.back{display:none}main{margin:0;padding:0}.hero{background:white;color:black;border-bottom:1px solid #999}.hero h1,.hero p{color:black}article{border:0;padding:12px;break-before:page}pre{background:#eee;color:black;white-space:pre-wrap}a{color:black}}
"""
SCRIPT = r"""
const query=document.getElementById('query'),results=document.getElementById('results');
const entries=[...document.querySelectorAll('article')].flatMap(a=>{
 const headings=[...a.querySelectorAll('h1,h2,h3')];
 return headings.map((h,i)=>{
  let content=h.textContent, n=h.nextElementSibling;
  while(n&&!/^H[123]$/.test(n.tagName)){content+=' '+n.textContent;n=n.nextElementSibling}
  return {id:h.id||a.id,title:h.textContent,doc:a.dataset.label,text:content.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase()};
 });
});
query.addEventListener('input',()=>{
 results.replaceChildren();
 const q=query.value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
 if(!q){results.hidden=true;return}
 results.hidden=false;
 const terms=q.split(/\s+/);
 const matches=entries.filter(e=>terms.every(t=>e.text.includes(t)));
 const count=document.createElement('small');count.textContent=matches.length+' section(s)';results.append(count);
 for(const e of matches.slice(0,40)){const a=document.createElement('a');a.href='#'+e.id;a.textContent=e.title;const s=document.createElement('small');s.textContent=e.doc;a.append(s);results.append(a)}
});
for(const pre of document.querySelectorAll('pre')){
 const code=pre.querySelector('code');if(!code)continue;
 const b=document.createElement('button');b.type='button';b.className='copy';b.textContent='Copier';
 b.addEventListener('click',async()=>{
  try{if(navigator.clipboard&&navigator.clipboard.writeText){await navigator.clipboard.writeText(code.textContent)}else{
    const t=document.createElement('textarea');t.value=code.textContent;document.body.append(t);t.select();const ok=document.execCommand('copy');t.remove();if(!ok)throw Error('copy');
  }b.textContent='Copié';setTimeout(()=>b.textContent='Copier',1200)}
  catch(e){const r=document.createRange();r.selectNodeContents(code);getSelection().removeAllRanges();getSelection().addRange(r);b.textContent='Sélectionné — Ctrl+C'}
 });pre.prepend(b);
}
"""


def render(path: Path) -> str:
    out = subprocess.run(
        ["pandoc", "--from=gfm", "--to=html5", "--no-highlight",
         "--id-prefix=" + PAGES[path] + "-", str(path)],
        check=True, stdout=subprocess.PIPE, encoding="utf-8"
    ).stdout

    def rewrite(match):
        attr, raw = match.group(1), match.group(2)
        url = html.unescape(raw)
        parts = urlsplit(url)
        if parts.scheme or parts.netloc:
            return match.group(0)
        if not parts.path:
            if attr == "href" and parts.fragment:
                # Pandoc may already have prefixed an internal link.
                prefix = PAGES[path] + "-"
                fragment = parts.fragment if parts.fragment.startswith(prefix) else prefix + parts.fragment
                return f'href="#{html.escape(fragment, quote=True)}"'
            return match.group(0)
        target = (path.parent / unquote(parts.path)).resolve()
        if not target.is_file() or ROOT not in target.parents:
            return match.group(0)
        if attr == "src" and target.suffix.lower() == ".png":
            payload = base64.b64encode(target.read_bytes()).decode("ascii")
            return f'src="data:image/png;base64,{payload}"'
        if attr == "href" and target in PAGES:
            fragment = ("-" + parts.fragment) if parts.fragment else ""
            other = PAGE_FILES[target]
            file_prefix = "" if other == PAGE_FILES[path] else other
            return f'href="{file_prefix}#{PAGES[target]}{html.escape(fragment, quote=True)}"'
        if attr == "href" and target == DOCS / "README.md":
            return 'href="index.html"'
        import os
        from urllib.parse import quote
        rel = quote(Path(os.path.relpath(target, DOCS / "html")).as_posix(), safe="/")
        return f'{attr}="{rel}"'

    out = re.sub(r'\b(href|src)="([^"]+)"', rewrite, out)
    out = out.replace("<table>", '<div class="table-scroll"><table>').replace("</table>", "</table></div>")
    return out


def build(regenerate_diagrams: bool = False):
    if not shutil.which("pandoc"):
        raise SystemExit("Pandoc is required only to regenerate HTML (install on PATH).")
    if regenerate_diagrams:
        if not shutil.which("dot"):
            raise SystemExit("Graphviz dot is required to regenerate diagrams.")
        for path in sorted((DOCS / "diagrams").glob("*.dot")):
            subprocess.run(["dot", "-Tpng", "-Gdpi=126", str(path), "-o", str(path.with_suffix(".png"))], check=True)
    dest_dir = DOCS / "html"
    dest_dir.mkdir(parents=True, exist_ok=True)
    for filename, manual in MANUALS.items():
        nav, articles = [], []
        for group, pages in manual["groups"].items():
            nav.append(f"<h2>{html.escape(group)}</h2>")
            for rel, title in pages:
                path = ROOT / rel
                key = PAGES[path]
                rendered = render(path)
                nav.append(f'<a href="#{key}">{html.escape(title)}</a>')
                if filename == "participant.html":
                    # The single participant chapter has a dedicated section-level TOC.
                    for heading_id, heading_text in re.findall(r'<h2\s+id="([^"]+)">(.*?)</h2>', rendered, re.S):
                        nav.append(f'<a class="subnav" href="#{heading_id}">{html.escape(html.unescape(re.sub(r"<[^>]+>", "", heading_text)))}</a>')
                notice = '<p class="historical">Document historique : la baseline actuelle prime.</p>' if group == "Décisions historiques" else ""
                source_label = "" if filename == "participant.html" else f'<p class="label">{html.escape(rel)}</p>'
                articles.append(f'<article id="{key}" data-label="{html.escape(title, quote=True)}">{source_label}{notice}{rendered}<a class="back" href="#top">↑ Retour au début</a></article>')
        title = html.escape(manual["title"])
        description = html.escape(manual["description"])
        home = "" if filename == "participant.html" else '<a href="index.html">← Accueil de la documentation</a>'
        page = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} · 05.3.5.5</title><style>{CSS}
.subnav{{padding-left:22px;font-size:12px}}</style></head>
<body><aside><div class="brand">GHDE-Labs</div><div class="version">Documentation · 05.4.0<br>Baseline fonctionnelle 05.3.6.4.2</div>
{home}<label for="query">Rechercher dans ce manuel</label><input id="query" type="search" placeholder="Rechercher une rubrique"><div id="results" role="status" hidden></div><nav aria-label="Sommaire">{''.join(nav)}</nav></aside>
<main id="top"><header class="hero"><h1>{title}</h1><p>{description} Référence : 18 décembre 2026.</p></header>
{''.join(articles)}
<footer>GHDE Formation · Documentation locale · 05.3.5.5</footer></main>
<script>{SCRIPT}</script></body></html>"""
        dest = dest_dir / filename
        dest.write_text(page, encoding="utf-8", newline="\n")
        print(f"Generated {dest.relative_to(ROOT)} ({len(articles)} chapters, {dest.stat().st_size} bytes)")
    # The index is a directory, not a fourth combined manual.
    cards = []
    for filename, manual in MANUALS.items():
        audience = {
            "architecture.html": "Développeur, architecte, concepteur",
            "administrateur-formateur.html": "Administrateur, formateur",
            "participant.html": "Participant — document distribuable seul",
        }[filename]
        cards.append(f'<a class="manual" href="{filename}"><small>{html.escape(audience)}</small><h2>{html.escape(manual["title"])}</h2><p>{html.escape(manual["description"])}</p><strong>Ouvrir le manuel →</strong></a>')
    index = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>GHDE-Labs · Documentation</title><style>{CSS}
main{{margin:0 auto;max-width:1120px;padding:36px 22px}}.manual-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:18px}}
.manual{{display:flex;flex-direction:column;background:#fff;border:1px solid var(--line);border-radius:11px;padding:24px;color:var(--ink);text-decoration:none}}
.manual:hover{{border-color:var(--accent);box-shadow:0 6px 20px #163b6614}}
.manual h2{{font-size:21px;line-height:1.28;margin:10px 0;color:#113c69}}.manual p{{margin:8px 0 24px;color:var(--muted)}}.manual small{{color:var(--muted)}}.manual strong{{color:var(--accent);margin-top:auto}}
</style></head><body><main><header class="hero"><h1>Documentation GHDE-Labs</h1><p>Choisissez le manuel correspondant à votre rôle · 05.3.5.5.</p></header>
<section class="manual-grid" aria-label="Manuels">{''.join(cards)}</section><footer>GHDE Formation · Les trois manuels sont consultables hors ligne.</footer></main></body></html>"""
    (dest_dir / "index.html").write_text(index, encoding="utf-8", newline="\n")
    print("Generated docs/html/index.html (directory of manuals)")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--diagrams", action="store_true", help="Regenerate PNG diagrams from .dot (Graphviz)")
    build(p.parse_args().diagrams)
