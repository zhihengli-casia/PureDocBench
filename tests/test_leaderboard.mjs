// Execute the actual page script against lightweight DOM controls.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const page = fs.readFileSync(path.join(root, 'leaderboard.html'), 'utf8');
const sourceOptions = [...page.match(/<select id="source"[^>]*>([\s\S]*?)<\/select>/)[1].matchAll(/<option value="([^"]*)">([^<]+)<\/option>/g)];
assert.deepEqual(sourceOptions.map(option => [option[1], option[2]]), [
  ['main', 'Main leaderboard (60)'], ['paper', 'Reference (58)'],
  ['community', 'Community (3)'], ['', 'All (61)']
]);
const elements = new Map(['search', 'family', 'source', 'reset', 'rows', 'status'].map(id => [id, {
  value: id === 'source' ? sourceOptions[0][1] : '', innerHTML: '', textContent: '', listeners: {},
  addEventListener(event, callback) { this.listeners[event] = callback; }
}]));
const context = vm.createContext({ URLSearchParams, document: {
  querySelector(selector) { return elements.get(selector.slice(1)); },
  querySelectorAll() { return []; }
} });
const inline = page.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
vm.runInContext(fs.readFileSync(path.join(root, 'data/leaderboard.js'), 'utf8'), context);
vm.runInContext(inline, context);
const run = expression => vm.runInContext(expression, context);

assert.equal(run('models.length'), 61);
assert.match(elements.get('status').textContent, /^60 models · main leaderboard/);
assert.equal(run('selectRows("", "", "main", 19, "desc").slice(0, 3).map(row => row[0]).join(",")'), 'BlueWolf-Tsuki,BlueWolf-Hoshi,GLM-5.3-Flash');
assert.equal(run('selectRows("", "", "main", 19, "desc").some(row => row[0] === "NaviDC-OCR")'), false);
assert.equal(run('selectRows("", "", "paper", 19, "desc").length'), 58);
assert.equal(run('selectRows("", "", "paper", 19, "desc")[0][0]'), 'GLM-5.3-Flash');
assert.equal(run('selectRows("", "", "paper", 4, "desc")[0][0]'), 'TeleOCR');
assert.equal(run('selectRows("", "", "paper", 14, "desc")[0][0]'), 'Gemini 3.6 Flash');
assert.equal(run('selectRows("", "Pipeline", "paper", 19, "desc").length'), 13);
assert.equal(run('selectRows("", "End-to-End", "paper", 19, "desc").length'), 19);
assert.equal(run('selectRows("", "General VLM", "paper", 19, "desc").length'), 26);
assert.equal(run('selectRows("wevisdoc", "", "paper", 19, "desc").length'), 2);
assert.equal(run('selectRows("", "", "community", 19, "desc").map(row => row[0]).join(",")'), 'BlueWolf-Tsuki,BlueWolf-Hoshi,NaviDC-OCR');
assert.equal(run('selectRows("", "API", "main", 19, "desc").map(row => row[0]).join(",")'), 'BlueWolf-Tsuki');
assert.equal(run('selectRows("", "Open Weights", "main", 19, "desc").map(row => row[0]).join(",")'), 'BlueWolf-Hoshi');
assert.equal(run('selectRows("", "API", "paper", 19, "desc").length'), 0);
assert.equal(run('selectRows("7.58b", "", "main", 19, "desc")[0][0]'), 'BlueWolf-Tsuki');
assert.equal(run('selectRows("1.47b", "", "main", 19, "desc")[0][0]'), 'BlueWolf-Hoshi');
assert.match(page, /<option value="API">API<\/option>/);
assert.match(page, /GT 2026-07-28/);
assert.match(page, /https:\/\/huggingface\.co\/datasets\/zhihengli-casia\/puredocbench\/discussions\/1#6b1d6989ff03e224a078ef79/);
assert.doesNotMatch(page, /GT 2026-10-07/);
assert.ok(page.includes('<option value="Open Weights">Open Weights</option>'));
const initialRows = elements.get('rows').innerHTML;
assert.equal((initialRows.match(/>Author-reported<\/a>/g) || []).length, 2);
assert.match(initialRows, /href="https:\/\/huggingface\.co\/datasets\/zhihengli-casia\/puredocbench\/discussions\/1[^\"]*"[^>]*>Author-reported<\/a>/);
assert.match(initialRows, /class="pill api">API<\/span>/);
assert.match(initialRows, /81\.19/);
assert.match(initialRows, /79\.93/);
for (const order of ['asc', 'desc']) {
  assert.equal(run(`selectRows("", "", "", 8, "${order}").at(-1)[0]`), 'NaviDC-OCR');
}
elements.get('source').value = 'community';
elements.get('source').listeners.change();
assert.match(elements.get('rows').innerHTML, /Community · author-reported/);
assert.match(elements.get('status').textContent, /^3 models · community results/);
elements.get('reset').listeners.click();
assert.equal(elements.get('source').value, 'main');
assert.match(elements.get('status').textContent, /^60 models · main leaderboard/);
assert.equal(run('formatScore(null, 8)'), '—');
assert.equal(run('formatScore(0.123456, 8)'), '0.123');
context.location = { search: '?search=paddleocr-vl-1.6' };
run('applyInitialFilters(); render()');
assert.match(elements.get('status').textContent, /^1 models · main leaderboard/);
assert.match(elements.get('rows').innerHTML, /PaddleOCR-VL-1\.6/);
assert.match(elements.get('rows').innerHTML, /72\.65/);
assert.match(elements.get('rows').innerHTML, /67\.21/);
assert.match(elements.get('rows').innerHTML, /Official resource for PaddleOCR-VL-1\.6/);
assert.match(elements.get('rows').innerHTML, /Updated evaluation/);
assert.match(elements.get('rows').innerHTML, /PaddlePaddle\/PaddleOCR-VL-1\.6/);
assert.equal(run('selectRows("paddleocr-vl-1.6", "Pipeline", "paper", 19, "desc").length'), 1);
context.location = { search: '?source=paper&search=bluewolf' };
run('applyInitialFilters(); render()');
assert.match(elements.get('status').textContent, /^0 models · reference results/);
context.location = { search: '?source=main&search=bluewolf' };
run('applyInitialFilters(); render()');
assert.match(elements.get('status').textContent, /^2 models · main leaderboard/);
assert.equal((elements.get('rows').innerHTML.match(/>Author-reported<\/a>/g) || []).length, 2);
context.location = { search: '?source=&search=' };
run('applyInitialFilters(); render()');
assert.match(elements.get('status').textContent, /^61 models · all results/);
elements.get('family').value = 'API';
elements.get('family').listeners.change();
assert.match(elements.get('status').textContent, /^1 models · all results/);
assert.ok(elements.get('rows').innerHTML.includes('href="https://bluewolflabs.ai/docs"'));
elements.get('family').value = 'Open Weights';
elements.get('family').listeners.change();
assert.match(elements.get('status').textContent, /^1 models · all results/);
const hoshi = elements.get('rows').innerHTML;
assert.ok(hoshi.includes('href="https://huggingface.co/BlueWolfLabs/hoshi"'));
assert.ok(hoshi.includes('href="https://github.com/BlueWolfLabs/hoshi"'));
assert.ok(hoshi.includes('class="pill open-weights">Open Weights</span>'));
elements.get('reset').listeners.click();
assert.equal(elements.get('search').value, '');
assert.equal(elements.get('family').value, '');
assert.equal(elements.get('source').value, 'main');
assert.match(elements.get('status').textContent, /^60 models · main leaderboard · sorted by Avg₃ descending/);
console.log('Leaderboard passed: 60-model default, reference/community/all filters, author attribution and GT note, API and Open Weights filters, Hoshi links, rescore deep link, search, track/Avg3 leaders, missing-last sorting, formatting, and reset.');
