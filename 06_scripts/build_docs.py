#!/usr/bin/env python3
"""Build local documentation and a self-contained user guide."""
from pathlib import Path
from collections import Counter
import base64
import html
import io
import json
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '06_scripts/python'))
from contracts import REGISTRY, load_style

DATE = '2026-11-30'
SECTIONS = ['00_overview', '01_usage', '02_main_style', '03_supplementary_style', '04_templates']
NAMES = ['总览', '使用说明', '正文主图', '补充图', '模板与调用']
E = lambda x: html.escape(str(x), quote=True)
CSS = '''
:root{--blue:#3552a4;--red:#db5143;--teal:#309d88;--ink:#202020;--muted:#686868;--line:#d9dcdf;--wash:#f4f6f8}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;color:var(--ink);background:white;font:16px/1.75 -apple-system,BlinkMacSystemFont,"PingFang SC","Noto Sans CJK SC",Arial,sans-serif}header,main,footer{max-width:1280px;margin:auto;padding:0 44px}header{padding-top:25px}a{color:var(--blue);text-underline-offset:4px}.topline{display:flex;justify-content:space-between;gap:20px;border-bottom:1px solid var(--ink);padding-bottom:18px}.wordmark{font:700 18px/1.3 Arial,sans-serif;letter-spacing:.04em}.edition,figcaption,.small{font-size:13px;color:var(--muted)}nav{display:flex;gap:24px;flex-wrap:wrap;margin:18px 0}nav a{font-size:13px}.active{font-weight:700}.kicker{font:600 12px Arial,sans-serif;letter-spacing:.12em;color:var(--blue);margin:38px 0 13px}h1{font-size:clamp(34px,4.5vw,58px);line-height:1.18;letter-spacing:-.04em;margin:0 0 24px;max-width:950px}h2{font-size:25px;margin:0 0 18px}h3{font-size:18px;margin:0 0 10px}p{max-width:950px;margin:0 0 17px}.lead{font-size:18px;color:#41464c}.band{border-top:1px solid var(--ink);margin-top:42px;padding-top:25px}.scope{display:flex;gap:30px;flex-wrap:wrap;border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:18px 0;margin:25px 0}.scope b{display:block;font:600 31px Arial,sans-serif}.scope span{font-size:12px;color:var(--muted)}.note{border-left:3px solid var(--teal);padding:12px 18px;background:#f4f8f7;margin:20px 0}.warning{border-color:var(--red);background:#fcf5f4}.swatches{display:flex;gap:3px;margin:20px 0}.swatches span{height:13px;flex:1}figure{margin:0 0 25px;min-width:0}figure img{width:100%;height:auto;border:1px solid #e8eaed;display:block}figcaption{margin-top:9px}.gallery{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:25px}.gallery article{border-top:2px solid var(--line);padding-top:15px;min-width:0}.gallery img{aspect-ratio:1.2;object-fit:contain}.controls{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:20px 0}button,select{font:inherit;font-size:13px;background:white;padding:8px 14px;border:1px solid #c4c9ce;color:var(--ink);cursor:pointer}button.active{background:var(--blue);color:white}.tag{display:inline-block;border:1px solid var(--line);font:600 11px Arial,sans-serif;padding:5px 7px;margin-bottom:10px}.downloads{display:flex;gap:12px;flex-wrap:wrap;font-size:12px}.tablewrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px;margin:16px 0 26px}th{text-align:left;border-top:1px solid var(--ink);border-bottom:1px solid var(--ink);padding:10px 12px}td{vertical-align:top;border-bottom:1px solid #e7e9ec;padding:11px 12px}pre,code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;padding:18px;background:var(--wash);border-left:2px solid var(--blue)}.rule{border-top:1px solid var(--line);margin-top:25px;padding-top:20px}footer{margin-top:65px;padding-bottom:25px;color:var(--muted);font-size:12px}footer div{border-top:1px solid var(--ink);padding-top:16px;display:flex;justify-content:space-between;gap:18px}[hidden]{display:none!important}@media(max-width:800px){header,main,footer{padding-left:22px;padding-right:22px}.gallery{grid-template-columns:repeat(2,minmax(0,1fr))}.topline{align-items:start}.edition{font-size:11px}.tablewrap table{min-width:600px}}@media(max-width:480px){.gallery{grid-template-columns:1fr}.edition{max-width:130px;text-align:right}nav{gap:14px}h1{font-size:38px}}@media print{nav,.controls{display:none}body{font-size:10pt}h1{font-size:26pt}figure,article{break-inside:avoid}}
'''
CSS += '\n.profile-preview{border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:22px 0;margin:20px 0 25px}.profile-preview figure{max-width:760px;margin-bottom:12px}.profile-preview img{max-height:460px;object-fit:contain}\n'
JS = '''
const profileButtons=document.querySelectorAll('button[data-profile]');
function setProfile(profile){
  profileButtons.forEach(button=>{const selected=button.dataset.profile===profile;button.classList.toggle('active',selected);button.setAttribute('aria-pressed',String(selected));});
  document.querySelectorAll('[data-main][data-supplementary]').forEach(element=>{
    const attribute=element.tagName==='A'?'href':'src';
    element.setAttribute(attribute,element.dataset[profile]);
  });
  document.querySelectorAll('[data-current-profile]').forEach(element=>element.textContent=profile==='main'?'正文主图':'补充图');
  document.querySelectorAll('[data-main-text][data-supplementary-text]').forEach(element=>element.textContent=element.dataset[profile+'Text']);
}
profileButtons.forEach(button=>button.addEventListener('click',()=>setProfile(button.dataset.profile)));
if(profileButtons.length)setProfile('main');
const filter=document.getElementById('template-filter');if(filter)filter.addEventListener('change',()=>{document.querySelectorAll('[data-backend]').forEach(x=>x.hidden=filter.value!=='all'&&filter.value!==x.dataset.backend)});
'''

def link(path, text):
    return f'<a href="../{E(path)}">{E(text)}</a>'

def profile_link(main, supplementary, text):
    return f'<a href="../{E(main)}" data-main="../{E(main)}" data-supplementary="../{E(supplementary)}">{E(text)}</a>'

def table(headers, rows):
    return '<div class="tablewrap"><table><thead><tr>'+''.join(f'<th>{E(x)}</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{x}</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table></div>'

def figure(path, caption, extra=''):
    return f'<figure><img src="../{E(path)}" alt="{E(caption)}" {extra}><figcaption>{E(caption)}</figcaption></figure>'

def document(title, body, navigation='', interactive=False):
    script=f'<script>{JS}</script>' if interactive else ''
    return f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{E(title)} · Research Figure Studio</title><style>{CSS}</style></head><body><header><div class="topline"><div class="wordmark">FIGURE STUDIO / RESEARCH</div><div class="edition">PERSONAL FIGURE TOOLKIT<br>{DATE} · R first / Python</div></div>{navigation}</header><main>{body}</main><footer><div><span>Research Figure Studio · 可复用科研图形规则</span><a href="#overview">回到顶部</a></div></footer>{script}</body></html>'

def page(index, title, lead, body):
    nav='<nav>'+''.join(f'<a class="{"active" if i==index else ""}" href="../{folder}/index.html">{i:02d} / {NAMES[i]}</a>' for i,folder in enumerate(SECTIONS))+'</nav>'
    body=f'<div class="kicker">{index:02d} / {NAMES[index]}</div><h1>{title}</h1><p class="lead">{lead}</p><div id="overview"></div>'+body
    folder=ROOT/SECTIONS[index];folder.mkdir(exist_ok=True)
    (folder/'index.html').write_text(document(NAMES[index],body,nav,True),encoding='utf-8')

def embedded(path):
    with Image.open(path) as source:
        im=source.convert('RGB');im.thumbnail((1400,1400));buf=io.BytesIO();im.save(buf,format='PNG',optimize=True)
    return 'data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()

def main():
    qa = json.loads((ROOT / '09_docs/final_qa.json').read_text())
    counts = Counter(x['qa']['status'] for x in qa['figures'])
    style = load_style()
    supp = load_style('supplementary')
    n = len(qa['figures'])
    qa_note = f'{n} 套合成示例：自动 PASS {counts["PASS"]}、REVIEW_REQUIRED {counts["REVIEW_REQUIRED"]}、FAIL {counts["FAIL"]}。人工审读记录与自动警告分别保留；新数据或尺寸须重新审图。'
    scope = '<div class="scope"><div><b>11</b><span>图型 / R 为主</span></div><div><b>2</b><span>主图与补图配置</span></div><div><b>4</b><span>配色与布局分支</span></div><div><b>3</b><span>PDF / SVG / PNG</span></div></div>'
    swatches = '<div class="swatches">' + ''.join(f'<span style="background:{c}"></span>' for c in style['colors']['categorical']) + '</div>'
    controls = '<div class="controls" role="group" aria-label="选择图形用途"><button type="button" class="active" data-profile="main" aria-pressed="true">正文主图</button><button type="button" data-profile="supplementary" aria-pressed="false">补充图</button><span class="small" role="status" aria-live="polite">当前：<strong data-current-profile>正文主图</strong></span></div>'
    prompt = '使用 $figure-studio 根据我的数据绘图。\n用途：正文主图 / 补充图\n输入文件、图型、颜色意义：……\n独立单位、n、区间/P 定义：……\n输出目录：……；导出 PDF/SVG/PNG、输入副本、参数和 QA。'
    command = './figstudio doctor\n./figstudio validate --spec 05_data/examples/forest.json\n./figstudio plot --spec 05_data/examples/forest.json --out 07_figures/my_demo/forest\n./figstudio compose --spec 05_data/examples/supplementary_grid.json --out 07_figures/my_demo/supplementary'

    overview = scope + swatches + controls + figure('07_figures/main/composition.png', '固定种子合成数据，仅作版式演示。', 'data-main="../07_figures/main/composition.png" data-supplementary="../07_figures/supplementary/composition.png"')
    overview += '<section class="band"><h2>从参数到图片</h2><p>YAML 保存风格，JSON 描述图型与输入，R/Python 执行渲染。每次输出保留输入副本、参数、软件版本与 QA；数据及统计定义由输入明确指定。</p><pre>' + E(prompt) + '</pre></section>'
    overview += '<section class="band"><h2>常用入口</h2>' + table(['文件', '用途'], [
        [link('01_usage/index.html', '使用说明'), '输入准备、命令与输出'],
        [link('04_templates/index.html', '模板画廊'), '11 图型与主补切换'],
        [link('09_docs/calling_guide.md', '调用手册'), '真实输入与 R API'],
        [link('10_resources/styles/style.base.yaml', '风格配置'), '字体、颜色、线条与尺寸'],
        [link('12_share/research_figure_studio_summary.html', '单文件使用摘要'), '两张组合示例与调用方式']]) + '</section>'
    overview += '<section class="band"><h2>图形检查</h2><p>' + qa_note + '</p><p>' + link('09_docs/final_qa.json', '示例 QA 记录') + ' · ' + link('09_docs/data_contract.md', '数据合同') + '</p></section>'
    page(0, '科研绘图，<br>按同一套规则复用', '正文与补充分开配置；R 为主、Python 补充；使用自己的数据生成可编辑图片。', overview)

    usage = '<section class="band"><h2>准备输入</h2><p>将 CSV/TSV 数据与 JSON 绘图规格放入自己的工作目录。指定图型、main 或 supplementary、颜色含义、独立单位、样本量及区间/P 定义。规格中的数据路径相对规格文件解析。</p><p>可从合成示例复制规格；用于真实数据时移除 options.demo、示例 seed 与 synthetic 标识。</p></section>'
    usage += '<section class="band"><h2>运行</h2><pre>' + E(command) + '</pre><p>同名前缀默认拒绝覆盖；需要覆盖时显式传入 --overwrite。运行环境与 R 接口见 ' + link('09_docs/calling_guide.md', '调用手册') + '。</p></section>'
    usage += '<section class="band"><h2>检查输出</h2>' + table(['文件', '用途'], [
        ['PDF / SVG / PNG', '投稿、编辑与预览'],
        ['.source.csv / .sources', '单图输入副本或组合图各面板输入'],
        ['.manifest.json', '输入信息、统计定义、软件与尺寸'],
        ['.resolved-style.json', '本次使用的完整风格参数'],
        ['.qa.json / .alignment.json', '字形、碰撞与多面板对齐检查']]) + '<p>最终 PDF 按实际尺寸审读，处理裁切、遮挡和含义不清的标注；REVIEW_REQUIRED 需要人工确认。</p></section>'
    usage += '<section class="band"><h2>通过提示词调用</h2><pre>' + E(prompt) + '</pre><p>' + link('09_docs/prompts/drawing_prompts.md', '生成与修改提示词') + ' · ' + link('09_docs/prompts/style_extension_prompts.md', '扩展风格提示词') + '</p></section>'
    page(1, '准备数据，<br>生成并检查图片', '先校验规格，再生成单图或组合图；输入与参数随输出保存。', usage)

    main_body = swatches + figure('07_figures/main/composition.png', '四面板合成演示，各面板仅展示对应图型。')
    main_body += '<section class="band"><h2>默认参数</h2>' + table(['参数', 'main'], [
        ['基础字号', E(f'{style["typography"]["base_pt"]:g} pt')],
        ['组合列数', E(style['layout']['columns'])],
        ['面板间隔', E(f'{style["layout"]["gap_mm"]:g} mm')],
        ['组合画幅', E(f'{style["layout"]["composite_width_mm"]:g} × {style["layout"]["composite_height_mm"]:g} mm')],
        ['字体', E(style['typography']['family'])]]) + '<p>围绕核心比较安排面板，维持清晰层级、坐标与图例。尺寸与字号可按最终用途调整。</p></section>'
    main_body += '<section class="band"><h2>风格分支</h2>' + table(['family', '设置'], [
        ['atlas', '白底；蓝、红、青绿类别配色'],
        ['clinical_blue', '深蓝估计值；森林图不加行底色'],
        ['effect_blue_red', '负效应蓝、正效应红；圆形估计点'],
        ['legacy_dense_dark', '深色面板；浅色类别标记与大写面板标签']]) + '<p>类别配色与效应方向分别定义，不按颜色自动推断统计含义。完整参数见 ' + link('10_resources/styles/style.main.yaml', 'main profile') + '。</p></section>'
    page(2, '正文主图：<br>层级、留白与清晰比较', '按最终尺寸安排核心结果；保留可读的标签、区间和图例。', main_body)

    supp_body = table(['维度', 'main', 'supplementary'], [
        ['基础字号', E(f'{style["typography"]["base_pt"]:g} pt'), E(f'{supp["typography"]["base_pt"]:g} pt')],
        ['列数与间隔', E(f'{style["layout"]["columns"]} 列 / {style["layout"]["gap_mm"]:g} mm'), E(f'{supp["layout"]["columns"]} 列 / {supp["layout"]["gap_mm"]:g} mm')],
        ['颜色', '显式类别或效应意义', '同篇维持语义映射'],
        ['内容', '核心比较', '扩展结果、重复面板与补充检查']])
    supp_body += figure('07_figures/supplementary/composition.png', '六个合成终点；y 轴范围独立，不能跨面板比较效应高度。')
    supp_body += '<section class="band"><h2>排版</h2><p>先保证单面板可读，再按内容增加列数或分页。重复面板保持标签、图例和颜色一致；轴范围独立时须明确标注。正文与补图分别保存规格。</p><p>' + link('10_resources/styles/style.supplementary.yaml', 'supplementary profile') + ' · ' + link('05_data/examples/supplementary_grid.json', '组合图规格') + '</p></section>'
    page(3, '补充图：<br>扩展覆盖，维持语义', '独立配置列数、间隔与画幅；沿用基础字号和颜色定义。', supp_body)

    cards = []
    for kind, item in REGISTRY.items():
        img = figure(f'07_figures/main/{kind}.png', f'合成演示 · {item["backend"]}', f'data-main="../07_figures/main/{kind}.png" data-supplementary="../07_figures/supplementary/{kind}.png"')
        downloads = ''.join(profile_link(f'07_figures/main/{kind}.{ext}', f'07_figures/supplementary/{kind}.{ext}', ext.upper()) for ext in ['pdf', 'svg', 'png']) + profile_link(f'05_data/examples/{kind}.json', f'05_data/examples/{kind}.supplementary.json', '规格')
        cards.append(f'<article data-backend="{item["backend"]}"><span class="tag">{kind}</span><h3>{E(item["description"])}</h3>{img}<p class="small"><strong data-current-profile>正文主图</strong> · 必填：{E(", ".join(item["required"]))}</p><div class="downloads">{downloads}</div></article>')
    preview = '<section class="profile-preview"><h2><span data-current-profile>正文主图</span> · 组合预览</h2>'
    preview += '<p class="small" data-main-text="正文主图：两列四面板，突出核心比较。" data-supplementary-text="补充图：三列六面板，扩展结果覆盖。">正文主图：两列四面板，突出核心比较。</p>'
    preview += figure('07_figures/main/composition.png', '合成组合示例，仅用于展示版式。', 'data-main="../07_figures/main/composition.png" data-supplementary="../07_figures/supplementary/composition.png"')
    preview += '<div class="downloads">' + ''.join(profile_link(f'07_figures/main/composition.{ext}', f'07_figures/supplementary/composition.{ext}', ext.upper()) for ext in ['pdf', 'svg', 'png']) + profile_link('05_data/examples/composition.json', '05_data/examples/supplementary_grid.json', '组合规格') + '</div></section>'
    gallery = controls + preview + '<div class="controls"><label for="template-filter">后端</label><select id="template-filter"><option value="all">全部</option><option value="r">R</option><option value="python">Python</option></select></div><p class="small">切换同步更新预览、下载与规格。单图沿用相同的字号和配色，外观可能一致；主补布局见上方组合预览。</p><div class="gallery">' + ''.join(cards) + '</div>'
    gallery += '<section class="band"><h2>调用</h2><pre>./figstudio validate --spec my_figure.json\n./figstudio plot --spec my_figure.json --out 07_figures/my_study/figure1\n./figstudio compose --spec my_panels.json --out 07_figures/my_study/figure2</pre><p>' + link('09_docs/data_contract.md', '数据合同') + ' · ' + link('09_docs/skill/figure-studio/SKILL.md', 'skill') + '</p><div class="note">真实数据规格须移除演示标识；输入校验检查结构与必要统计定义，不代替统计分析。</div></section>'
    page(4, '提供自己的数据，<br>调用同一套规则', '11 图型保留输入、参数、版本与图形检查记录。', gallery)

    nav = '<nav>' + ''.join(f'<a href="#{anchor}">{label}</a>' for anchor, label in [('overview', '概览'), ('main', '正文示例'), ('supp', '补图示例'), ('use', '调用方式'), ('limits', '图形检查')]) + '</nav>'
    body = '<div id="overview" class="kicker">RESEARCH FIGURE STUDIO</div><h1>个人科研绘图工具</h1><p class="lead">R 为主、Python 补充；正文与补充图独立配置。</p>' + nav + scope
    body += '<section class="band"><h2>配置与输出</h2><p>11 种图型、4 个风格分支，导出 PDF、可编辑 SVG 与 PNG。YAML 保存字体、配色、点线和布局；JSON 指定输入与图型。每次绘图保留输入副本、参数和 QA。</p></section>'
    for ident, label, caption in [('main', '正文主图', '四面板合成演示，各面板仅展示对应图型。'), ('supp', '补充图', '六个合成终点，y 轴独立；不跨面板比较效应高度。')]:
        profile = 'main' if ident == 'main' else 'supplementary'
        body += f'<section id="{ident}" class="band"><h2>{label}</h2><figure><img src="{embedded(ROOT / f"07_figures/{profile}/composition.png")}" alt="{E(caption)}"><figcaption>{caption}</figcaption></figure></section>'
    body += '<section id="use" class="band"><h2>调用方式</h2><pre>' + E(prompt) + '</pre><p>R 提供九种通用模板及多面板组合；Python 提供显式坐标网络与图像面板。此文件包含使用摘要与两张合成示例，绘图需完整工程及运行环境。</p></section>'
    body += '<section id="limits" class="band"><h2>图形检查</h2><p>' + qa_note + '</p><p>数据和统计定义由输入提供；不自动拟合、检验、补 P/CI/AUC、聚类、标准化或删行。专门脑表面、Manhattan/QQ、UpSet/Venn、UMAP 编码与生存风险表需增加模板。</p></section>'
    share = ROOT / '12_share/research_figure_studio_summary.html'
    share.parent.mkdir(exist_ok=True)
    share.write_text(document('使用摘要', body), encoding='utf-8')
    print(json.dumps({'sections': 5, 'share_file': str(share.relative_to(ROOT)), 'share_bytes': share.stat().st_size}, ensure_ascii=False))

if __name__ == '__main__':
    main()
