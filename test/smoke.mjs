// Zero-dependency smoke tests (Node >= 18): exercises the profile cleaner
// against a Tables-shaped fixture and sanity-checks the sample CSV data.
// Run: node test/smoke.mjs   (CI runs this plus `node --check script.js`)
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
let failures = 0;
const check = (cond, msg) => {
  if (cond) console.log(`✔ ${msg}`);
  else { console.error(`✘ ${msg}`); failures++; }
};

// Load the browser script in a sandbox; cleanProfileData is pure (no DOM use).
const sandbox = {};
vm.runInNewContext(fs.readFileSync(path.join(ROOT, 'script.js'), 'utf-8'), sandbox);
check(typeof sandbox.cleanProfileData === 'function', 'script.js defines cleanProfileData');

const fixture = [{
  Source_URL: 'https://egramswaraj.gov.in/profile?gp=1',
  Tables: [
    { Headers: ['Sarpanch Details'], Rows: [['Name', 'ramesh kumar'], ['Mobile Number', '9999999999'], ['Email Address', 'sarpanch@example.in']] },
    { Headers: ['Secretary Details'], Rows: [['Name', 'sunita devi'], ['Mobile Number', '8888888888']] },
    { Headers: ['Office Details'], Rows: [['Address Line 1', 'ward 2'], ['Address Line 2', 'main road'], ['Address Line 3', 'Not Available'], ['Phone Number', '03552-111'], ['Panchayat Website (.gov.in)', 'gp.example.gov.in']] },
    { Headers: ['Other Details'], Rows: [['Nearest Bus Stop', 'kalimpong stand'], ['Distance From Nearest Bus Stop (Approx.Km)', '5'], ['Home Stay Available', 'Yes'], ['GP Attractions', 'View Point'], ['GP Attractions', 'View Point']] },
  ],
}];
const csv = sandbox.cleanProfileData(fixture);
const lines = csv.split('\n');
check(lines[0].startsWith('Source,Sarpanch Name,Sarpanch Mobile'), 'header row emitted first');
check(lines.length === 2, 'one data row per fixture entry');
check(csv.includes('Ramesh Kumar') && csv.includes('9999999999'), 'sarpanch name title-cased, mobile kept');
check(csv.includes('Sunita Devi'), 'secretary name title-cased');
check(csv.includes('Ward 2, Main road'), 'address lines combined, "Not Available" dropped');
check((csv.match(/View point/g) || []).length === 1, 'duplicate GP attractions de-duplicated (case-normalised)');

// Robustness: entries missing Source_URL / Headers must not throw.
const sparse = sandbox.cleanProfileData([{ url: 'https://x.example/p', Tables: [{ Rows: [] }] }]);
check(sparse.split('\n').length === 2 && sparse.includes('https://x.example/p'), 'missing Source_URL falls back to url; missing Headers tolerated');

// Plan cleaner: generic label/value flattening (union of labels, first-seen order).
check(typeof sandbox.cleanPlanData === 'function', 'script.js defines cleanPlanData');
const planFixture = [
  { Source_URL: 'https://egramswaraj.gov.in/plan?p=1', Tables: [{ Headers: ['Plan Details'], Rows: [['GP Name', 'Example GP'], ['Plan Year', '2024-2025'], ['Total Cost', '1,00,000'], ['Plan Year', '2099-2100']] }] },
  { url: 'https://egramswaraj.gov.in/plan?p=2', Tables: [{ Headers: ['Plan Details'], Rows: [['Plan Year', '2024-2025'], ['Sector', 'Water & Sanitation']] }] },
  { Source_URL: 'https://egramswaraj.gov.in/plan?p=3' },
];
const planCsv = sandbox.cleanPlanData(planFixture);
const planLines = planCsv.split('\n');
check(planLines[0] === '"Source","GP Name","Plan Year","Total Cost","Sector"', 'plan header is the label union in first-seen order');
check(planLines.length === 4, 'one plan row per fixture entry (incl. table-less entry)');
check(planLines[1].includes('"1,00,000"') && planLines[1].endsWith('""'), 'plan values CSV-escaped; missing label -> empty cell');
check(!planCsv.includes('2099-2100'), 'repeated label keeps its first value');
check(planLines[2].startsWith('"https://egramswaraj.gov.in/plan?p=2"') && planLines[2].includes('"Water & Sanitation"'), 'plan source falls back to url; later labels appended');
check(planLines[3] === '"https://egramswaraj.gov.in/plan?p=3","","","",""', 'table-less entry yields source-only row');

// Sample data sanity: plan.csv has a "link" header and only http(s) data rows.
const plan = fs.readFileSync(path.join(ROOT, 'data', 'plan.csv'), 'utf-8').replace(/^\uFEFF/, '').split(/\r?\n/).filter(l => l.trim());
check(plan[0].trim() === 'link', 'data/plan.csv starts with the "link" header');
check(plan.length > 1 && plan.slice(1).every(l => /^https?:\/\//.test(l.split(',')[0].trim())), `data/plan.csv data rows are URLs (${plan.length - 1} links)`);

if (failures) { console.error(`\n${failures} smoke check(s) failed.`); process.exit(1); }
console.log('\n✔ All smoke checks passed.');
