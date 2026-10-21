import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(process.argv[2] ?? 'dist');
const siteUrl = process.argv[3] ?? 'https://www.marianneschuppe.com';

function walk(directory) {
  return fs.readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const absolute = path.join(directory, entry.name);
    return entry.isDirectory() ? walk(absolute) : [absolute];
  });
}

// Cloudflare Pages serves `x/index.html` at `x/` and `x/page.html` at `x/page`.
const urls = walk(root)
  .filter((file) => path.extname(file) === '.html' && path.relative(root, file) !== '404.html')
  .map((file) => path.relative(root, file).split(path.sep).join('/'))
  .map((page) => `${siteUrl}/${page.replace(/(^|\/)index\.html$/, '$1').replace(/\.html$/, '')}`)
  .sort();

const sitemap = [
  '<?xml version="1.0" encoding="UTF-8"?>',
  '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
  ...urls.map((url) => `  <url><loc>${url}</loc></url>`),
  '</urlset>',
  '',
].join('\n');

fs.writeFileSync(path.join(root, 'sitemap.xml'), sitemap);
fs.writeFileSync(path.join(root, 'robots.txt'), `User-agent: *\nAllow: /\n\nSitemap: ${siteUrl}/sitemap.xml\n`);
console.log(`Wrote sitemap.xml with ${urls.length} URLs.`);
