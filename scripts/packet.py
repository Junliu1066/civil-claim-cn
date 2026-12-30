"""离线排版：从用户核对的案件记录生成可独立打印的文书。"""
import argparse
import base64
import hashlib
import json
from html import escape
from pathlib import Path

STYLE = '''<style>
@page{size:A4;margin:25mm 23mm}
body{margin:auto;max-width:164mm;font:14pt/1.85 SimSun,'Songti SC',serif;overflow-wrap:anywhere}
h1{text-align:center;font-size:21pt}h2{font-size:15pt;break-after:avoid}
p{margin:4pt 0;white-space:pre-wrap;orphans:2;widows:2}
section{text-align:right;break-inside:avoid;margin-top:8mm}
span{display:inline-block;width:38mm;height:16mm;vertical-align:middle;text-align:center}
img{max-width:100%;max-height:100%;vertical-align:middle}
table{border-collapse:collapse;width:100%;font-size:11pt;line-height:1.5}
td,th{border:1px solid;padding:5pt;text-align:left}tr{break-inside:avoid}
aside{border:1px dashed;padding:8pt;color:#922}
</style>'''


def paragraphs(lines):
    return ''.join('<p>' + escape(line) + '</p>' for line in lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--signature', type=Path)
    parser.add_argument('--approved')
    args = parser.parse_args()
    data = json.loads(args.case.read_text(encoding='utf-8'))
    for key in ('parties', 'claims', 'facts', 'attachments', 'issues', 'guide', 'evidence'):
        if not isinstance(data.get(key), list) or (key != 'issues' and not data[key]):
            parser.error('请检查列表：' + key)
    if any(len(row) != 5 for row in data['evidence']):
        parser.error('每条证据需要五列')
    if not data['court'].strip() or not data['date'].strip() or len(data['parties']) < 2:
        parser.error('请列明双方、法院和日期，未知项标待核并列入 issues')
    claims = [f'{i}. {text}' for i, text in enumerate(data['claims'], 1)]
    body = (paragraphs(data['parties']) + '<h2>诉讼请求</h2>' + paragraphs(claims)
            + '<h2>事实与理由</h2>' + paragraphs(data['facts'])
            + paragraphs(['此致', data['court'], '附：'] + data['attachments']))
    date = escape(data['date'])
    version = hashlib.sha256((STYLE + body + date).encode()).hexdigest()[:16]
    image = ''
    if args.signature:
        if data['issues'] or args.approved != version:
            parser.error('尚有待核事项或不是本人确认的文书版本，不能嵌入签名')
        raw = args.signature.read_bytes()
        if raw.startswith(b'\x89PNG\r\n\x1a\n'):
            kind = 'png'
        elif raw.startswith(b'\xff\xd8\xff'):
            kind = 'jpeg'
        else:
            parser.error('请提供 PNG 或 JPEG 手签图片')
        image = f'<img alt="签名未显示，请检查" src="data:image/{kind};base64,{base64.b64encode(raw).decode()}">'
    body += f'<section>具状人：<span>{image}</span><br>{date}</section>'
    rows = ''.join('<tr>' + ''.join(f'<td>{escape(x)}</td>' for x in row) + '</tr>'
                   for row in data['evidence'])
    table = ('<table><thead><tr><th>编号</th><th>名称及日期</th><th>来源</th>'
             '<th>证明事项</th><th>文件及定位</th></tr></thead><tbody>' + rows + '</tbody></table>')
    warning = '<aside>草稿 · 不可直接提交' + paragraphs(data['issues']) + '</aside>' if data['issues'] else ''
    state = '草稿' if warning else ('含本人手签图' if image else '未签名')
    guide = paragraphs(['仅供本人核对，不上传。起诉状版本：' + version, state] + data['guide'])
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    for filename, title, content in [(f'01_民事起诉状_{state}', '民事起诉状', body),
                                     ('02_证据目录', '证据目录', table),
                                     ('自用_上传对照', '上传对照', guide)]:
        html = f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>{title}</title>{STYLE}<body>{warning}<h1>{title}</h1>{content}</body></html>'
        (args.out / (filename + '.html')).write_text(html, encoding='utf-8')
    print(version)


if __name__ == '__main__':
    main()
