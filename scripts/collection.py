"""Build a browsable result collection from the successfully generated pages."""
from html import escape as h,unescape
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from search_metadata import add_search_metadata
FOLDER='procedures'
TITLE='Published surgical wait-time guides'
DESCRIPTION='Read procedure-specific facility results and histories with source units, definitions and reporting periods.'
def build_collection(stage,tool):
    directory=stage/FOLDER;pages=sorted(directory.glob('*/index.html'))
    if not pages:raise ValueError('No generated result pages for collection '+FOLDER)
    links=[]
    for path in pages:
        text=path.read_text();match=re.search(r'<h1[^>]*>(.*?)</h1>',text,re.S)
        if not match:raise ValueError('Result page lacks a heading: '+str(path))
        title=unescape(re.sub('<[^>]+>','',match[1])).strip()
        links.append('<li><a href="./'+path.parent.name+'/">'+h(title)+'</a></li>')
    page='<!doctype html><html lang="en-CA"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+h(TITLE)+' · '+h(tool['title'])+'</title><meta name="description" content="'+h(DESCRIPTION)+'"><link rel="stylesheet" href="../style.css"><script defer src="/assets/tool-metrics.js" referrerpolicy="no-referrer"></script></head><body data-tool-id="'+tool['id']+'"><header><a href="../">'+h(tool['title'])+'</a><a href="https://coolcode.ca/">CoolCode</a></header><main><h1>'+h(TITLE)+'</h1><p>'+h(DESCRIPTION)+'</p><p data-coolcode-commitments>No account · No ads · <a href="/about/#our-commitments">How CoolCode works</a></p><p>'+str(len(pages))+' guides generated from the same records as the explorer. Each page identifies its source dates, limitations and links.</p><ul>'+''.join(links)+'</ul><p><a href="../">Open the explorer and change the inputs</a> · <a href="https://coolcode.ca/field-notes/provincial-records-without-false-equivalence/">Reading provincial records</a></p></main></body></html>'
    url='https://coolcode.ca'+tool['url']+FOLDER+'/'
    (directory/'index.html').write_text(add_search_metadata(page,dict(tool,title=TITLE,description=DESCRIPTION,url=tool['url']+FOLDER+'/')))
    path=stage/'index.html';text=path.read_text();text=text.replace('</main>','<p><a href="./'+FOLDER+'/">Browse all '+h(TITLE.lower())+'</a></p></main>');path.write_text(text)
    ns='http://www.sitemaps.org/schemas/sitemap/0.9';ET.register_namespace('',ns);tree=ET.parse(stage/'sitemap.xml');node=ET.SubElement(tree.getroot(),'{'+ns+'}url');ET.SubElement(node,'{'+ns+'}loc').text=url;tree.write(stage/'sitemap.xml',encoding='utf-8',xml_declaration=True)
