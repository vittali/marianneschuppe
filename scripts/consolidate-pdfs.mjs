import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(process.argv[2] ?? 'dist');
const aliases = [
  ['bridge/pdf/arbeitsweise.pdf', 'pdf/arbeitsweise.pdf'],
  ['int_essay/pdf/arbeitsweise.pdf', 'pdf/arbeitsweise.pdf'],
  ['works/pdf/arbeitsweise.pdf', 'pdf/arbeitsweise.pdf'],
  ['int_essay/pdf/Doppelte Stelle.pdf', 'pdf/Doppelte Stelle.pdf'],
  ['recording/pdf/text slow songs.pdf', 'pdf/text slow songs.pdf'],
];
// Remove only byte-identical staged copies. Pages redirects must not compete
// with existing static assets; preserve the source copies in the repository.
for (const [alias, canonical] of aliases) {
  if (!fs.readFileSync(path.join(root, alias)).equals(fs.readFileSync(path.join(root, canonical)))) {
    throw new Error(`Refusing to consolidate differing PDFs: ${alias}`);
  }
}
for (const [alias] of aliases) fs.unlinkSync(path.join(root, alias));
fs.appendFileSync(path.join(root, '_redirects'), '\n# Canonical PDF locations.\n' + aliases.map(
  ([alias, canonical]) => `${encodeURI('/' + alias)} ${encodeURI('/' + canonical)} 301\n`
).join(''));
console.log(`Consolidated ${aliases.length} duplicate PDF URLs.`);
