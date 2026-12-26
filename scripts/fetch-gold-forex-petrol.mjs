// Fetches Fenegosida (gold/silver), NRB (forex) and NOC (petroleum) and writes static JSON
// next to index.html (output/*.json). Runs in GitHub Actions; Node 20+, no dependencies.
// Each source is independent: if one fails, its old file is kept and the others still update.
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import path from 'node:path';

const DIR = process.env.DATA_DIR || 'output';
const FEN = (process.env.FENEGOSIDA_BASE || 'https://api.fenegosida.org/api/website/v1/Dashboard').replace(/\/$/, '');
const NRB = process.env.NRB_BASE || 'https://www.nrb.org.np/api/forex/v1/rates';
const NOC = (process.env.NOC_BASE || 'https://noc.org.np').replace(/\/$/, '');
const UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36';
const TOLA_G = 11.6638;
const now = new Date().toISOString();
const day = (d) => d.toISOString().slice(0, 10);

async function get(url, accept = 'application/json,text/html,*/*') {
  const r = await fetch(url, { headers: { 'User-Agent': UA, Accept: accept }, signal: AbortSignal.timeout(30000) });
  if (!r.ok) throw new Error(`${url} -> HTTP ${r.status}`);
  return r.text();
}
async function getJSON(url) { const t = await get(url); return t.trim() ? JSON.parse(t) : []; }
async function readOld(name) { try { return JSON.parse(await readFile(path.join(DIR, name), 'utf8')); } catch { return null; } }
async function save(name, obj) {
  await mkdir(DIR, { recursive: true });
  const old = await readOld(name), strip = (o) => JSON.stringify({ ...o, updated: 0 });
  if (old && old.live && strip(old) === strip(obj)) return console.log(`${name}: unchanged`);   // no commit noise
  await writeFile(path.join(DIR, name), JSON.stringify(obj, null, 1) + '\n');
}

/* ---------- gold / silver (Fenegosida) ---------- */
function groupGold(rows, out) {
  if (!Array.isArray(rows)) return;
  for (const r of rows) {
    const ad = String(r.todayDate || '').slice(0, 10), t = String(r.rateType || '');
    if (!ad || t.includes('तेजाबी')) continue;
    const k = t.includes('चाँदी') ? 's' : (t.includes('सुन') ? 'g' : null); if (!k) continue;
    let v = parseFloat(r.baseRatePerGram || r.todayBaseRatePerGram); if (!(v > 0)) continue;
    const tola = t.includes('तोला'); if (!tola) v = v * TOLA_G / 10;
    const o = (out[ad] ||= {}); if (tola || o[k + 'x'] === undefined) { o[k] = v; if (tola) o[k + 'x'] = 1; }
  }
}
async function gold() {
  const by = {}, n = new Date();
  for (let i = 0; i < 3; i++) {
    const d = new Date(Date.UTC(n.getUTCFullYear(), n.getUTCMonth() - i, 15));
    try { groupGold(await getJSON(`${FEN}/monthwisehistory?date=${day(d)}`), by); } catch (e) { console.warn('gold month', e.message); }
  }
  groupGold(await getJSON(`${FEN}/today`), by);
  const fresh = Object.keys(by).filter((a) => by[a].g > 0 && by[a].s > 0);
  if (!fresh.length) throw new Error('no gold rows');
  const old = await readOld('gold.json'), map = {};
  for (const r of old?.rows || []) map[r.d] = r;                       // keep older history forever
  for (const a of fresh) map[a] = { d: a, g: Math.round(by[a].g), s: Math.round(by[a].s) };
  const rows = Object.keys(map).sort().reverse().slice(0, 2000).map((a) => map[a]);
  await save('gold.json', { live: true, updated: now, rows });
  console.log(`gold: ${rows.length} rows (latest ${rows[0].d})`);
}

/* ---------- forex (NRB) ---------- */
async function forex() {
  const to = new Date(), from = new Date(to.getTime() - 92 * 864e5);
  const j = await getJSON(`${NRB}?page=1&per_page=100&from=${day(from)}&to=${day(to)}`);
  const fresh = [];
  for (const d of j?.data?.payload || []) {
    if (!d?.date || !d.rates?.length) continue;
    const rates = d.rates.map((r) => [r.currency?.iso3, r.currency?.name || r.currency?.iso3, +r.currency?.unit || 1, parseFloat(r.buy), parseFloat(r.sell)])
      .filter((r) => r[0] && !isNaN(r[3]) && !isNaN(r[4]));
    if (rates.length) fresh.push({ date: String(d.date).slice(0, 10), rates });
  }
  if (!fresh.length) throw new Error('no forex rows');
  const old = await readOld('forex.json'), map = {};
  for (const d of old?.days || []) map[d.date] = d;
  for (const d of fresh) map[d.date] = d;
  const days = Object.keys(map).sort().reverse().slice(0, 400).map((a) => map[a]);
  await save('forex.json', { live: true, updated: now, days });
  console.log(`forex: ${days.length} days (latest ${days[0].date})`);
}

/* ---------- petroleum (NOC) ---------- */
const text = (h) => h.replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>/gi, ' ').replace(/<[^>]+>/g, ' ').replace(/&nbsp;|&#160;/g, ' ').replace(/&amp;/g, '&').replace(/\s+/g, ' ');
function parsePrices(html) {
  const txt = text(html), out = {};
  const re = /\(((?:[^()]|\([^()]*\))*)\)\s*Petrol\(MS\):\s*NRs\s*([\d.]+)\/L[^D]*Diesel\(HSD\):\s*NRs\s*([\d.]+)\/L[^K]*Kerosene\(SKO\):\s*NRs\s*([\d.]+)\/L[\s\S]*?LP Gas:\s*NRs\s*([\d.]+)\/cyl/g;
  let m;
  while ((m = re.exec(txt))) {
    const key = /Kathmandu/i.test(m[1]) ? 'ktm' : (/Biratnagar|Charali/i.test(m[1]) ? 'east' : (/Surkhet|Dang/i.test(m[1]) ? 'mw' : null));
    if (key && !out[key]) out[key] = { petrol: +m[2], diesel: +m[3], kerosene: +m[4], lpg: +m[5] };
  }
  return out;
}
function parseHistory(html) {
  const out = [];
  for (const tr of html.match(/<tr[\s\S]*?<\/tr>/gi) || []) {
    const td = [...tr.matchAll(/<t[dh][^>]*>([\s\S]*?)<\/t[dh]>/gi)].map((m) => text(m[1]).trim());
    if (td.length < 6) continue;
    const m = td[0].match(/\((\d{4})\.(\d{2})\.(\d{2})\)/); if (!m) continue;
    const v = [2, 3, 4, 5].map((i) => parseFloat(td[i].replace(/,/g, '')));
    if (v.some((x) => !(x > 0))) continue;
    out.push({ ad: `${m[1]}-${m[2]}-${m[3]}`, p: v[0], d: v[1], k: v[2], l: v[3] });
  }
  return out.sort((a, b) => (a.ad < b.ad ? 1 : -1)).slice(0, 60);
}
async function petrol() {
  const old = await readOld('petrol.json') || {};
  const prices = parsePrices(await get(`${NOC}/`, 'text/html'));
  if (!['ktm', 'east', 'mw'].every((k) => prices[k])) throw new Error('NOC prices not found in page');
  let history = old.history || [];
  try { const h = parseHistory(await get(`${NOC}/retailprice`, 'text/html')); if (h.length) history = h; } catch (e) { console.warn('petrol history', e.message); }
  await save('petrol.json', { live: true, updated: now, prices, history });
  console.log(`petrol: ktm petrol ${prices.ktm.petrol}, history ${history.length}`);
}

const ALL = [['gold', gold], ['forex', forex], ['petrol', petrol]];
const wanted = process.argv.slice(2);
const jobs = wanted.length ? ALL.filter(([n]) => wanted.includes(n)) : ALL;
if (!jobs.length) throw new Error(`Unknown targets: ${wanted.join(', ')}`);
let failed = 0;
for (const [name, fn] of jobs) {
  try { await fn(); } catch (e) { failed++; console.error(`::warning::${name} not updated: ${e.message}`); }
}
if (failed === jobs.length) process.exit(1); // nothing worked -> mark the run as failed
