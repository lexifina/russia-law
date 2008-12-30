"""Add the texts of the constitutional amendment laws and the 2022 admission laws, as signed, from kremlin.ru.

Run from the repository root, with standard-library Python 3.10 or later:

    python -X utf8 tools/constitution/kremlin_acts.py --src DIR            # fetch, write, check
    python -X utf8 tools/constitution/kremlin_acts.py --src DIR --commit   # ... and commit, one commit per act

The Constitution's history in конституция/ is dated by these laws, but their own texts were not in the tree. For each
act in ACTS this:

1. Fetches its page in the President's bank of documents (http://kremlin.ru/acts/bank/<id>, and any further pages
   /page/N) into DIR (unless already there).
2. Takes the act's text block (`div.reader_act_body`): every heading and paragraph in order, `<br>` as a space,
   empty paragraphs dropped, a paragraph cut by a page break joined with its continuation, the "next page" button
   left out, and writes федеральные-конституционные-законы/<year>/<n>-ФКЗ/text.md, one paragraph per
   line with a blank line between, as the other acts in that folder.
3. Checks that the file holds every word of the text block, in order (letters and digits), and prints "N/N match".
4. --commit: one commit per act, oldest first, authored by the act (as the Constitution's history names it, at an
   address that cannot exist), dated noon Moscow time on the day this repository's history of the Constitution
   dates its change (IN_FORCE), committer Lexifina dated now (never earlier than HEAD's); `Kind: amendment` for
   the amendment laws, `Kind: law` for the admission laws.
"""
import argparse
import datetime as dt
import html
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path('федеральные-конституционные-законы')
POPR = 'Закон Российской Федерации о поправке к Конституции Российской Федерации'
FKZ = 'Федеральный конституционный закон'
# year, number, kremlin.ru bank id, title, signing date, in force (as dated in конституция/ history), kind
ACTS = [
    (2008, 6, 28713, POPR, '30.12.2008', '2008-12-30', 'amendment'),
    (2008, 7, 28714, POPR, '30.12.2008', '2008-12-30', 'amendment'),
    (2014, 2, 38110, POPR, '05.02.2014', '2014-02-05', 'amendment'),
    (2014, 11, 38735, POPR, '21.07.2014', '2014-07-21', 'amendment'),
    (2020, 1, 45280, POPR, '14.03.2020', '2020-07-04', 'amendment'),
    (2022, 5, 48365, FKZ, '04.10.2022', '2022-10-05', 'law'),
    (2022, 6, 48367, FKZ, '04.10.2022', '2022-10-05', 'law'),
    (2022, 7, 48355, FKZ, '04.10.2022', '2022-10-05', 'law'),
    (2022, 8, 48356, FKZ, '04.10.2022', '2022-10-05', 'law'),
]


def get(url, f):
    if not f.exists():
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        f.write_bytes(urllib.request.urlopen(req, timeout=90).read())
    return f.read_text(encoding='utf-8')


def body(page):
    i = page.index('>', page.index('reader_act_body')) + 1
    j = page.find('</article>', i)
    s = page[i:j if j > 0 else len(page)]
    s = s[:s.find('<div class="read__bottommeta') if '<div class="read__bottommeta' in s else len(s)]
    return re.sub(r'(?s)<a [^>]*more-next-acts[^>]*>.*?</a>', '', s)   # the "next page" button


def paras(block):
    out = []
    for m in re.finditer(r'(?s)<(p|h\d|li)\b[^>]*>(.*?)</\1>', block):
        t = re.sub(r'<br\s*/?>', ' ', m.group(2))
        t = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', t))).replace('\xa0', ' ').strip()
        if t:
            out.append(t)
    return out


def words(s):
    return re.findall(r'\w+', s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--commit', action='store_true')
    a = ap.parse_args()
    src = Path(a.src); src.mkdir(parents=True, exist_ok=True)
    done = []
    for year, n, bid, title, signed, inforce, kind in ACTS:
        url = 'http://kremlin.ru/acts/bank/%d' % bid
        first = get(url, src / ('kremlin-%d.html' % bid))
        pages = [first]
        for p in sorted({int(x) for x in re.findall(r'/acts/bank/%d/page/(\d+)' % bid, first)}):
            pages.append(get(url + '/page/%d' % p, src / ('kremlin-%d-%d.html' % (bid, p))))
        blocks = [body(p) for p in pages]
        lines = []
        for b in blocks:   # a paragraph cut by a page break goes on with the next page's first paragraph
            ps = paras(b)
            if lines and ps and not re.search(r'[.;:!?»"”)]$', lines[-1]):
                lines[-1] += ' ' + ps.pop(0)
            lines += ps
        if '№ %d-ФКЗ' % n not in ' '.join(lines[-6:]) and '%d-ФКЗ' % n not in ' '.join(lines[-6:]):
            sys.exit('%d/%d: signature line with the number not found' % (year, n))
        out = ROOT / str(year) / ('%d-ФКЗ' % n) / 'text.md'
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text('\n\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
        want = words(' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'<br\s*/?>', ' ', b))) for b in blocks))
        got = words(out.read_text(encoding='utf-8'))
        ok = sum(1 for x, y in zip(want, got) if x == y) if len(want) == len(got) else 0
        print('%d/%d-ФКЗ: %d paragraphs; %d/%d match (words)' % (year, n, len(lines), ok, len(want)))
        if ok != len(want):
            sys.exit('mismatch')
        done.append((year, n, url, title, signed, inforce, kind, out, len(lines), ok, len(want), lines))
    if not a.commit:
        return
    for year, n, url, title, signed, inforce, kind, out, np_, ok, tot, lines in done:
        head_cd = int(subprocess.check_output(['git', 'log', '-1', '--format=%ct'], text=True).strip())
        now = max(int(dt.datetime.now(dt.timezone.utc).timestamp()), head_cd)
        name = '%s от %s № %d-ФКЗ' % (title, signed, n)
        heading = next((x for x in lines[2:8] if not x.isupper() and not x.startswith('Одобрен')), '')
        msg = ('%s: text as signed\n\n%s «%s».\nText from the President\'s bank of documents, %d paragraphs; every word '
               'checked against\nthe page (%d/%d).\n\nIn-force: %s\nIn-force-basis: the date this repository\'s '
               'history of the Constitution gives the change\nSource: %s\nKind: %s\n'
               % (name, name, heading, np_, ok, tot, inforce, url, kind))
        email = ('popravka-%d-%d-fkz@pravo.invalid' if kind == 'amendment' else 'fkz-%d-%d@pravo.invalid') % (year, n)
        env = dict(os.environ, GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=email,
                   GIT_AUTHOR_DATE='%sT12:00:00+03:00' % inforce, GIT_COMMITTER_NAME='Lexifina',
                   GIT_COMMITTER_EMAIL='russia-law@lexifina.com', GIT_COMMITTER_DATE='@%d +0000' % now)
        files = [str(out).replace(os.sep, '/')]
        if (year, n) == done[0][:2]:
            files.append('tools/constitution/kremlin_acts.py')
        subprocess.run(['git', 'add', *files], check=True)
        subprocess.run(['git', '-c', 'user.name=Lexifina', '-c', 'user.email=russia-law@lexifina.com',
                        '-c', 'core.autocrlf=false', 'commit', '-q', '-F', '-'], input=msg, text=True, env=env,
                       check=True)
        print(subprocess.check_output(['git', 'log', '-1', '--format=%h %ad', '--date=short'], text=True).strip())


if __name__ == '__main__':
    main()
