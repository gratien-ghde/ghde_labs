const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const template = fs.readFileSync(path.join(__dirname, '../../src/ghde_labs/web/templates/learning.html'), 'utf8');
const script = fs.readFileSync(path.join(__dirname, '../../src/ghde_labs/web/static/js/learning.js'), 'utf8');
const progressView = template.split('data-learning-view="progress"')[1].split('data-learning-view="evaluation"')[0];
assert.doesNotMatch(progressView, /learning-pedagogical-panel|technical_juice_observations|juice_shop_challenges/,
  'technical Juice Shop observations and per-participant challenge table must not appear in Progression');
assert.match(template, /id="learning-group-collection"/, 'trainer collection controls remain available in Evaluation');
const start = script.indexOf('  function renderPedagogy(){');
const end = script.indexOf('  async function loadPedagogy(){', start);
assert(start >= 0 && end > start);
const renderer = script.slice(start, end);
assert.match(renderer, /learning-group-collection/);
assert.match(renderer, /learning-pedagogical-actions/);
assert.match(renderer, /collectButton\(provider\)/);
assert.doesNotMatch(renderer, /learning-pedagogical-panel|learning-pedagogical-summary|learning-pedagogical-rows/);
assert.match(script, /learning-evaluator-progress-panel.*learning-composite-panel.*learning-progress-panel/s,
  'empty-state calculation no longer depends on the removed technical observations panel');
console.log('PASS: technical Juice Shop observations are removed from Progression while trainer collection actions remain in Evaluation');
