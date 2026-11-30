#!/usr/bin/env python3
"""Check portable release files and links; never claim browser rendering."""
from pathlib import Path
from urllib.parse import urlsplit, unquote
from collections import Counter
import base64
import csv
import hashlib
import io
import json
import shutil

from bs4 import BeautifulSoup
from PIL import Image
import fitz

ROOT = Path(__file__).resolve().parents[1]

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def check_link(source, value, failures):
    parts=urlsplit(value)
    if parts.scheme or not parts.path:
        target=source
    else:
        target=(source.parent/unquote(parts.path)).resolve()
        if not target.exists():
            failures.append(f'Broken link: {source.relative_to(ROOT)} -> {value}')
            return
    if not parts.scheme and parts.fragment and target.suffix=='.html':
        if not BeautifulSoup(target.read_text(),'html.parser').find(id=unquote(parts.fragment)):
            failures.append(f'Broken anchor: {source.relative_to(ROOT)} -> {value}')

def main():
    failures=[];figures=[]
    for pdf in sorted((ROOT/'07_figures').glob('*/*.pdf')):
        prefix=pdf.with_suffix('')
        for ext in ['.pdf','.svg','.png','.manifest.json','.resolved-style.json','.qa.json','.alignment.json']:
            p=Path(str(prefix)+ext)
            if not p.is_file() or p.stat().st_size==0:failures.append(f'Missing output: {p.relative_to(ROOT)}')
        qa=json.loads(Path(str(prefix)+'.qa.json').read_text())
        if qa['status']=='FAIL':failures.append(f'Figure QA failed: {prefix.relative_to(ROOT)}')
        with fitz.open(pdf) as doc:
            if len(doc)!=1 or not doc[0].get_text().strip():failures.append(f'Unreadable PDF: {pdf.relative_to(ROOT)}')
        with Image.open(Path(str(prefix)+'.png')) as image:image.verify()
        manifest=json.loads(Path(str(prefix)+'.manifest.json').read_text())
        sources=manifest.get('panel_source_files',[]) if manifest['type']=='composition' else [prefix.name+'.source.csv']
        expected=[p['n_rows'] for p in manifest['panels']] if manifest['type']=='composition' else [manifest['n_rows']]
        if len(sources)!=len(expected):failures.append(f'Source count mismatch: {prefix.relative_to(ROOT)}')
        for source,n in zip(sources,expected):
            p=prefix.parent/source
            if not p.is_file():failures.append(f'Missing source: {p.relative_to(ROOT)}');continue
            with p.open() as handle:actual=sum(1 for _ in csv.DictReader(handle))
            if actual!=n:failures.append(f'Source row mismatch: {p.relative_to(ROOT)}')
        figures.append({'figure':str(prefix.relative_to(ROOT)),'automatic_status':qa['status'],'pdf_sha256':digest(pdf)})
    pages=[ROOT/folder/'index.html' for folder in ['00_overview','01_usage','02_main_style','03_supplementary_style','04_templates']]
    for page in pages:
        soup=BeautifulSoup(page.read_text(),'html.parser')
        for element in soup.select('[href],[src]'):
            for attr in ['href','src']:
                if element.get(attr):check_link(page,element[attr],failures)
        for element in soup.select('[data-main],[data-supplementary]'):
            for attr in ['data-main','data-supplementary']:
                if element.get(attr):check_link(page,element[attr],failures)
    if [p.name for p in (ROOT/'00_overview').glob('*.html')]!=['index.html']:failures.append('Overview must contain one index.html')
    shares=list((ROOT/'12_share').glob('*.html'))
    if len(shares)!=1:failures.append('Expected one current share HTML')
    share=ROOT/'12_share/research_figure_studio_summary.html'
    soup=BeautifulSoup(share.read_text(),'html.parser')
    if len(soup.find_all('img'))!=2:failures.append('Share should contain two selected synthetic images')
    for element in soup.select('[src],[srcset],link[href],iframe,object,embed'):
        if element.name=='img' and element.get('src','').startswith('data:image/'):
            with Image.open(io.BytesIO(base64.b64decode(element['src'].split(',',1)[1]))) as image:image.verify()
        else:failures.append('Share contains a required local/external resource')
    if soup.find('script') or soup.select('[hidden]') or 'url(' in ''.join(x.get_text() for x in soup.find_all('style')).lower():
        failures.append('Share contains script/hidden data or CSS resource URLs')
    for element in soup.find_all('a',href=True):
        if not element['href'].startswith('#'):failures.append('Share must use internal reading links only')
        check_link(share,element['href'],failures)
    if share.stat().st_size>5*1024*1024:failures.append('Share exceeds 5 MB')
    isolated=ROOT/'11_temp/share_offline_check';isolated.mkdir(parents=True,exist_ok=True)
    shutil.copy2(share,isolated/share.name)
    non_ascii=[str(p.relative_to(ROOT)) for p in ROOT.rglob('*') if '.git' not in p.parts and not p.name.isascii()]
    if non_ascii:failures.append('Non-English file/directory names remain')
    report={'date':'2026-11-30','status':'STATIC_PASS' if not failures else 'FAIL',
        'figures':figures,'automatic_qa_counts':dict(Counter(x['automatic_status'] for x in figures)),
        'html_pages_checked':len(pages),'failures':failures,'non_ascii_paths':non_ascii,
        'share':{'file':str(share.relative_to(ROOT)),'bytes':share.stat().st_size,'sha256':digest(share),
                 'embedded_images':2,'complete_tables_embedded':False,
                 'copied_to_empty_directory':str(isolated.relative_to(ROOT)),
                 'isolated_copy_matches':digest(isolated/share.name)==digest(share),
                 'required_external_or_local_resources':0},
        'browser_verification':{'status':'NOT_COMPLETED','coverage':'Static file/resource/link checks only. No browser/offline rendering claimed.'}}
    (ROOT/'09_docs/delivery_validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'status':report['status'],'figures':len(figures),'share_bytes':share.stat().st_size,'failures':failures},ensure_ascii=False))
    return bool(failures)

if __name__=='__main__':
    raise SystemExit(main())
