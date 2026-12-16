// Convert PNGs under public/ to WebP next to the original (same name, .webp).
// Usage: node scripts/convert-png-to-webp.mjs <public-relative-path> [--width=N] [--quality=N]
import sharp from 'sharp';
import fs from 'node:fs';
import path from 'node:path';

const args = process.argv.slice(2);
const file = args.find((a) => !a.startsWith('--'));
const opt = (name, fallback) => Number(args.find((a) => a.startsWith(`--${name}=`))?.split('=')[1] ?? fallback);
if (!file) { console.error('Usage: convert-png-to-webp.mjs <path under public/> [--width=N] [--quality=N]'); process.exit(1); }

const src = path.join('public', file);
const dest = src.replace(/\.png$/i, '.webp');
const width = opt('width', 0);
let img = sharp(src);
if (width) img = img.resize({ width, withoutEnlargement: true });
await img.webp({ quality: opt('quality', 82), effort: 6 }).toFile(dest);
console.log(`${file}: ${fs.statSync(src).size} -> ${fs.statSync(dest).size} bytes`);
