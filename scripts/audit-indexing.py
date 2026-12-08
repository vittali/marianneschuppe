#!/usr/bin/env python3
"""Audit public sitemap URLs and optional Search Console URL exports (stdlib only)."""
import argparse
import concurrent.futures
import csv
from html.parser import HTMLParser
import json
import re
import zipfile
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonicals = []
        self.robots = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'link' and 'canonical' in attrs.get('rel', '').lower().split():
            self.canonicals.append(attrs.get('href', ''))
        if tag == 'meta' and attrs.get('name', '').lower() in ('robots', 'googlebot'):
            self.robots.append(attrs.get('content', ''))


class Redirects(urllib.request.HTTPRedirectHandler):
    def __init__(self):
        self.chain = []

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.chain.append({'url': req.full_url, 'status': code, 'target': newurl})
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, timeout):
    # Search Console exports may contain literal spaces in PDF filenames.
    url = urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%")
    redirects = Redirects()
    opener = urllib.request.build_opener(redirects)
    request = urllib.request.Request(url, headers={'User-Agent': 'SiteIndexingAudit/1.0'})
    try:
        response = opener.open(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        return (response.status, response.url, response.headers,
                response.read(), redirects.chain)


def sitemap_urls(url, timeout, seen=None):
    seen = set() if seen is None else seen
    if url in seen:
        return set()
    seen.add(url)
    status, _, _, body, _ = fetch(url, timeout)
    if status != 200:
        raise ValueError(f'Sitemap {url} returned HTTP {status}')
    root = ET.fromstring(body)
    locations = {element.text.strip() for element in root.iter()
                 if element.tag.split('}')[-1] == 'loc' and element.text}
    if root.tag.split('}')[-1] == 'sitemapindex':
        return set().union(*(sitemap_urls(child, timeout, seen) for child in locations))
    if root.tag.split('}')[-1] != 'urlset':
        raise ValueError(f'{url} is not a sitemap')
    return locations


def exported_urls(filename):
    # Accept a one-URL-per-line file or Google's CSV export with a URL column.
    if zipfile.is_zipfile(filename):
        urls = set()
        with zipfile.ZipFile(filename) as archive:
            for name in archive.namelist():
                if not name.lower().endswith('.csv'):
                    continue
                content = archive.read(name).decode('utf-8-sig')
                rows = list(csv.reader(content.splitlines()))
                if rows and 'url' in [cell.strip().lower() for cell in rows[0]]:
                    urls.update(parse_export(content, f'{filename}:{name}'))
        if not urls:
            raise ValueError(f'{filename}: no affected URLs; export an issue detail page, not the overview')
        return urls
    return parse_export(Path(filename).read_text(encoding='utf-8-sig'), filename)


def parse_export(content, filename):
    rows = list(csv.reader(content.splitlines()))
    if not rows:
        return set()
    header = [cell.strip().lower() for cell in rows[0]]
    if 'url' in header:
        column = header.index('url')
        values = [row[column].strip() for row in rows[1:] if len(row) > column]
    else:
        values = [row[0].strip() for row in rows if row]
    invalid = [value for value in values if value and not value.startswith(('https://', 'http://'))]
    if invalid:
        raise ValueError(f'{filename}: expected URLs or a CSV with a URL column: {invalid[0]}')
    return {value for value in values if value}


def robots_rules(origin, timeout):
    """Read Google's applicable group; longest user-agent match wins."""
    status, _, _, body, _ = fetch(origin + '/robots.txt', timeout)
    if 400 <= status < 500 and status != 429:
        return []
    if status != 200:
        raise ValueError(f'robots.txt returned HTTP {status}')
    groups, agents, rules = [], [], []
    started = False
    for line in body.decode('utf-8-sig', errors='replace').splitlines():
        key, separator, value = line.split('#', 1)[0].partition(':')
        if not separator:
            continue
        key, value = key.strip().lower(), value.strip()
        if key == 'user-agent':
            if started:
                groups.append((agents, rules))
                agents, rules, started = [], [], False
            agents.append(value.lower())
        elif key in ('allow', 'disallow') and agents:
            started = True
            if value:
                rules.append((key, value))
    groups.append((agents, rules))
    matches = [(max((len(agent) if agent != '*' else 0)
                    for agent in agents if agent == '*' or agent == 'googlebot'), rules)
               for agents, rules in groups if any(agent in ('*', 'googlebot') for agent in agents)]
    best = max((score for score, _ in matches), default=-1)
    return [rule for score, rules in matches if score == best for rule in rules]


def robots_allowed(url, rules):
    parts = urllib.parse.urlsplit(url)
    target = urllib.parse.quote(parts.path or '/', safe='/%:@!$&\'()*+,;=-._~')
    if parts.query:
        target += '?' + parts.query
    matches = []
    for directive, pattern in rules:
        anchored = pattern.endswith('$')
        literal = pattern[:-1] if anchored else pattern
        expression = '^' + '.*'.join(re.escape(piece) for piece in literal.split('*'))
        if anchored:
            expression += '$'
        if re.search(expression, target):
            matches.append((len(literal.replace('*', '')), directive == 'allow'))
    return max(matches, default=(0, True))[1]


def audit(url, in_sitemap, timeout, robots=None):
    result = {'url': url, 'in_sitemap': in_sitemap, 'issues': []}
    try:
        status, final, headers, body, chain = fetch(url, timeout)
        result.update(status=status, final_url=final, redirects=chain)
        issues = result['issues']
        for candidate in dict.fromkeys([url, final]):
            origin = '{0.scheme}://{0.netloc}'.format(urllib.parse.urlsplit(candidate))
            policy = (robots or {}).get(origin)
            if robots is not None and origin not in robots:
                try:
                    policy = robots_rules(origin, timeout)
                except Exception as error:
                    policy = str(error)
            if isinstance(policy, str):
                issues.append(f'cannot check robots.txt for {origin}: {policy}')
            elif policy is not None and not robots_allowed(candidate, policy):
                issues.append(f'Googlebot blocked by robots.txt: {candidate}')
        if status != 200:
            issues.append(f'HTTP {status}')
        if chain:
            issues.append('sitemap URL redirects' if in_sitemap else 'redirect (check destination; often expected)')
        directives = [headers.get('X-Robots-Tag', '')]
        if 'html' in headers.get('Content-Type', '').lower():
            page = Page()
            page.feed(body.decode(headers.get_content_charset() or 'utf-8', errors='replace'))
            directives.extend(page.robots)
            result['canonicals'] = page.canonicals
            if len(page.canonicals) != 1:
                issues.append(f'expected one canonical, found {len(page.canonicals)}')
            elif urllib.parse.urljoin(final, page.canonicals[0]) != final:
                issues.append('canonical differs from final URL')
        elif in_sitemap:
            issues.append('sitemap URL is not HTML')
        result['indexing_directives'] = [value for value in directives if value]
        if any(token.strip().lower() in ('noindex', 'none')
               for value in directives for token in value.replace(':', ',').split(',')):
            issues.append('indexing blocked by noindex directive')
    except Exception as error:
        result['issues'].append(f'fetch failed: {error}')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', default='https://www.marianneschuppe.com')
    parser.add_argument('--sitemap', help='Override sitemap URL')
    parser.add_argument('--urls', action='append', default=[], metavar='FILE',
                        help='Additional Search Console ZIP, CSV or URL list; repeatable')
    parser.add_argument('--json', metavar='FILE', help='Save detailed machine-readable report')
    parser.add_argument('--timeout', type=float, default=20)
    parser.add_argument('--workers', type=int, default=6)
    args = parser.parse_args()
    if args.workers < 1 or args.timeout <= 0:
        parser.error('--workers and --timeout must be positive')
    try:
        urls = sitemap_urls(args.sitemap or args.site.rstrip('/') + '/sitemap.xml', args.timeout)
        if not urls:
            raise ValueError('Sitemap contains no URLs')
        extra = set().union(*(exported_urls(filename) for filename in args.urls))
    except Exception as error:
        print(f'Audit could not start: {error}', file=sys.stderr)
        return 2
    robots = {}
    origins = {'{0.scheme}://{0.netloc}'.format(urllib.parse.urlsplit(url)) for url in urls | extra}
    for origin in sorted(origins):
        try:
            robots[origin] = robots_rules(origin, args.timeout)
        except Exception as error:
            robots[origin] = str(error)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(lambda url: audit(url, url in urls, args.timeout, robots), sorted(urls | extra)))
    for result in results:
        label = 'CHECK' if result['issues'] else 'OK'
        print(f"{label:5} {result['url']}")
        for issue in result['issues']:
            print(f'      {issue}')
        if result.get('redirects'):
            print(f"      destination: {result['final_url']}")
    flagged = sum(bool(result['issues']) for result in results)
    print(f'\nChecked {len(results)} URLs ({len(urls)} in sitemap); {flagged} need review.')
    print('This checks HTTP/HTML signals, Googlebot robots.txt rules, not Google index status.')
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
    return 1 if flagged else 0


if __name__ == '__main__':
    sys.exit(main())
