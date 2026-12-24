"""Keep the two README files the same.

README.ko.md is the source of the folded Korean section at the top of README.md.
After changing either file, run `python3 docs/sync_readme.py --write`.
Without --write the script only checks and exits with 1 when something differs:
the folded copy, the number of sections, the commands, the tables and the link targets.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BEGIN = '<!-- Korean section: made from README.ko.md by docs/sync_readme.py --write. Edit README.ko.md instead. -->\n'
END = '<!-- End of the Korean section -->\n'
SUMMARY = '<b>한국어 설명</b> (펼치기 / 접기)'


def folded(korean):
    """README.ko.md without its title and language link, one heading level lower."""
    title, link, body = korean.split('\n\n', 2)
    if title != '# Morph2D' or link != '[English](README.md)':
        raise SystemExit('README.ko.md must start with its title and the link to README.md')
    lines, code = [], False
    for line in body.rstrip('\n').split('\n'):
        code ^= line.startswith('```')
        lines.append('#' + line if line.startswith('#') and not code else line)
    body = '\n'.join(lines).replace('](README.md#', '](#')
    return (f'{BEGIN}<details lang="ko">\n<summary>{SUMMARY}</summary>\n\n{body}\n\n'
            f'이 내용은 [README.ko.md](README.ko.md)와 같다.\n\n</details>\n{END}')


def split(english):
    """README.md before the folded section, the section itself, and the rest."""
    if english.count(BEGIN) != 1 or english.count(END) != 1:
        raise SystemExit('README.md must hold the two marks of the Korean section once each')
    start, stop = english.index(BEGIN), english.index(END) + len(END)
    return english[:start], english[start:stop], english[stop:]


def shape(text):
    """What must be equal in both languages."""
    links = set()
    for link in re.findall(r'\]\(([^)\s]+)\)', text):
        if link.startswith(('README', '#')):
            continue  # links between the two languages
        links.add(link.replace('.en.md', '.md').removesuffix('?lang=ko'))
    return {
        'sections': len(re.findall(r'^## ', text, re.M)),
        'commands': re.findall(r'^```.*?^```', text, re.M | re.S),
        'bullets': len(re.findall(r'^- ', text, re.M)),
        'table rows': len(re.findall(r'^\|', text, re.M)),
        'links': links,
    }


def main():
    readme = ROOT / 'README.md'
    korean = (ROOT / 'README.ko.md').read_text(encoding='utf-8')
    head, section, rest = split(readme.read_text(encoding='utf-8'))
    wanted, problems = folded(korean), []
    if section != wanted:
        if '--write' in sys.argv[1:]:
            readme.write_text(head + wanted + rest, encoding='utf-8')
            print('README.md: Korean section updated')
        else:
            problems.append('the Korean section of README.md is not README.ko.md; run docs/sync_readme.py --write')
    a, b = shape(head + rest), shape(korean)
    for name in a:
        if a[name] != b[name]:
            detail = f'{sorted(a[name] ^ b[name])}' if name == 'links' else f'{a[name]} / {b[name]}'
            problems.append(f'{name} differ between English and Korean: {detail}')
    print('\n'.join(problems) or 'README.md and README.ko.md match')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
