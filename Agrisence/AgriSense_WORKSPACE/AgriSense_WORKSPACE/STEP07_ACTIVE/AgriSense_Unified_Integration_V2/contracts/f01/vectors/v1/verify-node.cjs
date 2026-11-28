// Pass an independently obtained, pinned cyberphone canonicalize.js as argv[2].
// JSON.parse is not an F01 parser; only compare representable vector content.
'use strict';
const fs = require('fs');
const crypto = require('crypto');
const canonicalize = require(process.argv[2]);
const vectors = JSON.parse(fs.readFileSync(__dirname + '/vectors.json', 'utf8')).vectors;
let checked = 0, withoutContent = 0;
for (const vector of vectors) {
  if (vector.canonical_content_utf8 === null) { withoutContent++; continue; }
  const content = JSON.parse(vector.wire_json).content;
  const bytes = Buffer.from(canonicalize(content), 'utf8');
  const expected = Buffer.from(vector.canonical_content_utf8, 'utf8');
  if (!bytes.equals(expected)) throw new Error(vector.id + ': bytes differ');
  const hash = crypto.createHash('sha256').update(bytes).digest('hex');
  if (hash !== vector.sha256) throw new Error(vector.id + ': digest differs');
  checked++;
}
console.log(`Node ${process.version}: ${checked} canonical byte and SHA-256 comparisons passed; ${withoutContent} malformed raw cases not tested by JSON.parse`);
