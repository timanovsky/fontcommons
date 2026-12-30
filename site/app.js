"use strict";
// A verified build may also be opened from disk or served on localhost.
const analyticsToken = document.currentScript?.dataset.analyticsToken;
if (analyticsToken && location.origin === 'https://fontcommons.org') {
  const beacon = document.createElement('script');
  beacon.type = 'module';
  beacon.src = 'https://static.cloudflareinsights.com/beacon.min.js';
  beacon.dataset.cfBeacon = JSON.stringify({token: analyticsToken});
  document.body.append(beacon);
}

const $ = selector => document.querySelector(selector);
const all = selector => Array.from(document.querySelectorAll(selector));
const saved = new Set();
const storageKey = 'fontcommons.saved.ids';
function readSaved() {
  try {
    const data = JSON.parse(localStorage.getItem(storageKey) || '[]');
    if (Array.isArray(data)) {
      saved.clear();
      data.forEach(id => saved.add(id));
    }
  } catch { /* Storage is optional. */ }
}
readSaved();
window.addEventListener('pageshow', event => {
  if (event.persisted) {
    readSaved();
    syncSaved();
  }
});

function checkAge() {
  const expired = Date.now() >= Number(document.body.dataset.expires) * 1000;
  $('#stale').hidden = !expired || document.body.dataset.preview === '1';
  all('.live').forEach(link => link.hidden = expired);
}
checkAge();
window.addEventListener('pageshow',checkAge);
document.addEventListener('visibilitychange',checkAge);
document.addEventListener('click',event => {
  if (event.target.closest('.live')) {
    checkAge();
    if (event.target.closest('.live').hidden) event.preventDefault();
  }
});
setInterval(checkAge,60000);

function missing(text, element) {
  const ranges = element.ranges ||= JSON.parse(element.dataset.ranges);
  return Array.from(new Set(text)).map(c => c.codePointAt(0))
    .filter(n => !ranges.some(([first,last]) => first <= n && n <= last));
}

// Prefer the canonical hosted URL, but keep explicit filenames on disk.
const hosted = /^https?:$/.test(location.protocol);
const directory = path => path + (hosted ? '' : 'index.html');
if (hosted) {
  for (const a of all('a[href*="index.html"]')) {
    const href = a.getAttribute('href');
    if (/^(?!\/\/)(?![a-z]+:)[\w.@/-]*\bindex\.html(?:[?#]|$)/i.test(href)) {
      a.setAttribute('href', href.replace(/^(.*\/)?index\.html/, (_, path) => path || './'));
    }
  }
}

function updateSave(button) {
  const selected = saved.has(button.dataset.save);
  button.setAttribute('aria-pressed',String(selected));
  button.title = selected ? 'Remove from saved' : 'Save on this device';
}
function syncSaved() {
  $('#total').textContent = saved.size;
  all('[data-save]').forEach(updateSave);
}
syncSaved();
document.addEventListener('click',event => {
  const button = event.target.closest('[data-save]');
  if (!button) return;
  const id = button.dataset.save;
  if (saved.has(id)) saved.delete(id); else saved.add(id);
  try { localStorage.setItem(storageKey,JSON.stringify([...saved])); } catch { /* session only */ }
  $('#total').textContent = saved.size;
  updateSave(button);
  if (location.hash === '#saved' && grid && rows) refresh(true);
});

const grid = $('#results');
const rows = window.fontRows;
const fields = all('[data-field]:not([data-field=use])');
const use = $('[data-field=use]');
const states = all('[data-state]');
const rules = use && JSON.parse($('#assessment').dataset.licenses);
let assessment = 'All';
const normalize = value => value.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g,'');
const pageSize = Number(grid?.dataset.limit);
let pageObserver;
let sort = 'featured';
let coverage, loading = false;
const hint = $('#coverage-status')?.textContent;

function loadCoverage() {
  if (coverage || loading) return;
  loading = true;
  $('#coverage-error').hidden = true;
  $('#coverage-status').textContent = 'Loading character coverage…';
  const tag = document.createElement('script');
  tag.src = grid.dataset.coverage;
  function failed() {
    tag.remove();
    loading = false;
    $('#coverage-status').textContent = 'Character coverage unavailable.';
    $('#coverage-error').hidden = false;
    if ($('#chars').value) refresh();
  }
  tag.onerror = failed;
  tag.onload = () => {
    const table = window.fontCoverage;
    if (!table || !rows.every(r => Array.isArray(table[r.key]) && table[r.key].length % 2 === 0)) {
      failed();
      return;
    }
    for (const intervals of Object.values(table)) {
      let next = 0;
      for (let i=0; i<intervals.length; i+=2) {
        intervals[i] += next;
        intervals[i+1] += intervals[i];
        next = intervals[i+1]+1;
      }
    }
    coverage = table;
    loading = false;
    $('#coverage-status').textContent = hint;
    if ($('#chars').value) refresh();
  };
  document.head.append(tag);
}

function covers(intervals, point) {
  let low = 0, high = intervals.length/2;
  while (low < high) {
    const mid = (low+high) >> 1;
    if (point < intervals[2*mid]) high = mid;
    else if (point > intervals[2*mid+1]) low = mid+1;
    else return true;
  }
  return false;
}

function makeCard(row) {
  const card = $('#font-card').content.firstElementChild.cloneNode(true);
  card.dataset.key = row.key;
  const link = card.firstElementChild;
  link.href = directory(row.key+'/');
  card.querySelector('.use-detail').href = link.href+'#license';
  card.querySelector('.sample').classList.add('tint'+row.rank%9);
  card.querySelector('bdi').textContent = row.name;
  const dot = document.createElement('span');
  dot.textContent = '·';
  card.querySelector('p').append(row.category,dot,row.style);
  card.querySelector('.tag').textContent = row.label;
  if (row.availability !== 'verified' && document.body.dataset.preview !== '1') {
    const note = document.createElement('div');
    note.className = 'last-check';
    if (row.availability === 'warning') {
      note.classList.add('prolonged');
      const warning = document.createElement('strong');
      warning.textContent = '⚠ No successful check for over 7 weeks';
      note.append(warning);
    }
    const stamp = new Date(row.checked*1000).toUTCString();
    note.append(' Last verified '+stamp.slice(5,16)+' · '+stamp.slice(17,22)+' UTC.');
    link.append(note);
  }
  const button = card.querySelector('.save');
  button.dataset.save = row.key;
  button.setAttribute('aria-label','Save '+row.name);
  updateSave(button);
  return card;
}

function render(batch, variant, append = false) {
  const previous = append ? new Map() : new Map(Array.from(grid.children,card => [card.dataset.key,card]));
  const next = batch.map(row => {
    const card = previous.get(row.key) || makeCard(row);
    const img = card.querySelector('img');
    const sample = variant && row.variants[variant];
    const src = sample ? 'v1/'+sample[0] : row.specimen ? 'assets/'+row.key+'.png' : 'assets/icon.svg';
    if (img.getAttribute('src') !== src) img.setAttribute('src',src);
    img.alt = sample ? sample[1] : row.specimen ? 'Specimen reading '+row.specimen : 'Specimen unavailable';
    const detail = card.querySelector('.use-detail');
    detail.hidden = !use.value;
    if (use.value) {
      const [state, reason] = rules[row.terms].uses[use.value];
      detail.firstElementChild.textContent = state;
      detail.firstElementChild.className = 'state '+state;
      detail.lastElementChild.textContent = reason;
    }
    return card;
  });
  if (append) {
    grid.append(...next);
  } else if (next.length !== grid.children.length || next.some((card,i) => grid.children[i] !== card)) {
    grid.replaceChildren(...next);
  }
}

function showResults(matches, variant, limit) {
  if (!('IntersectionObserver' in window)) limit = matches.length;
  render(matches.slice(0,limit),variant);
  if (matches.length <= limit) return;

  // Follow the last card so the next batch is ready before it scrolls into view.
  pageObserver = new IntersectionObserver((entries, observer) => {
    if (observer !== pageObserver || !entries.some(entry => entry.isIntersecting)) return;
    observer.disconnect();
    const start = grid.childElementCount;
    render(matches.slice(start,start+pageSize),variant,true);
    if (grid.childElementCount < matches.length) observer.observe(grid.lastElementChild);
  }, {rootMargin:'0px 0px 1000px'});
  pageObserver.observe(grid.lastElementChild);
}

let lastInputs;
function inputs() {
  return JSON.stringify([...fields.map(f=>f.value),use.value,$('#sort').value,$('#query').value,
    $('#chars').value,$('#variable').checked,location.hash]);
}

function refresh(keepResults = false) {
  lastInputs = inputs();
  pageObserver?.disconnect();
  pageObserver = null;
  const limit = keepResults === true ? Math.max(pageSize, grid.childElementCount) : pageSize;
  const terms = normalize($('#query').value.trim()).split(/\s+/);
  const selected = location.hash === '#saved';
  const chars = $('#chars').value;
  if (chars && !coverage && $('#coverage-error').hidden) loadCoverage();
  grid.hidden = !!chars && !coverage;
  if (grid.hidden) {
    $('#count').textContent = loading ? 'Checking characters…' : 'Character check unavailable';
    $('#assessment').hidden = $('#empty').hidden = $('#compare-link').hidden = true;
    $('#reset').hidden = false;
    return;
  }
  const points = chars ? Array.from(new Set(chars),c => c.codePointAt(0)) : [];
  const script = $('[data-field=script]');
  const language = $('[data-field=language]').value;
  const variant = language ? 'lang-'+language : script.value;
  const totals = {All:0, Allowed:0, Conditional:0, Unresolved:0, Prohibited:0};
  $('#assessment').hidden = !use.value;
  $('#use-name').textContent = use.selectedOptions[0].textContent;
  const link = $('#compare-link a');
  $('#compare-link').hidden = !script.value;
  if (script.value) {
    link.textContent = 'Compare '+script.value+' samples →';
    link.href = directory('scripts/'+script.selectedOptions[0].dataset.path+'/');
  }
  const order = $('#sort').value;
  if (sort !== order) {
    sort = order;
    const comparators = {
      featured:(a,b) => a.rank-b.rank,
      name:(a,b) => a.name.localeCompare(b.name),
      size:(a,b) => a.size-b.size,
      coverage:(a,b) => b.chars-a.chars
    };
    rows.sort(comparators[sort]);
  }
  const active = fields.filter(f=>f.value).map(f=>[f.dataset.field,f.value]);
  const variable = $('#variable').checked;
  const matches = [];
  for (const row of rows) {
    if ((selected && !saved.has(row.key)) || (variable && !row.variable) ||
        !terms.every(t => row.search.includes(t)) ||
        !active.every(([key,value]) => Array.isArray(row[key]) ? row[key].includes(value) : row[key] === value) ||
        (variant && !row.variants[variant]) || (script.value && !row.variants[script.value]) ||
        (points.length && (!row.textFace || !points.every(n => covers(coverage[row.key],n))))) continue;
    totals.All++;
    if (use.value) {
      const [state] = rules[row.terms].uses[use.value];
      totals[state]++;
      if (assessment !== 'All' && assessment !== state) continue;
    }
    matches.push(row);
  }
  const count = matches.length;
  showResults(matches,variant,limit);
  states.forEach(button => {
    const state = button.dataset.state;
    button.querySelector('span').textContent = totals[state];
    button.setAttribute('aria-pressed',String(assessment === state));
    button.hidden = state === 'Prohibited' && !totals[state] && assessment !== state;
  });
  $('#count').textContent = count + (selected?' saved':'') + (count===1?' font family':' font families');
  $('#empty').hidden = count !== 0;
  $('#reset').hidden = !selected && !use.value && !chars && !$('#query').value && !$('#variable').checked &&
      fields.every(s => s.selectedIndex === 0);
}
if (grid && !rows) {
  $('#browse-error').hidden = false;
  $('#filters').hidden = true;
  $('.sort').hidden = true;
}
if (grid && rows) {
  for (const row of rows) {
    row.label = row.license + (row.collection === 'restricted' ? ' · Restricted' : '');
    row.search = normalize([row.name,row.category,row.style,row.label,row.keywords,row.key,
      ...row.script,...row.language,row.publisher].join(' '));
  }
  if ($('#pagination')) $('#pagination').hidden = true;
  $('#retry').onclick = () => {
    loadCoverage();
    refresh();
  };
  const params = new URLSearchParams(location.search);
  const preset = params.get('license');
  if (params.get('collection') === 'restricted') $('[data-field=collection]').value = 'restricted';
  const licenses = $('[data-field=license]');
  if ([...licenses.options].some(o => o.value === preset)) licenses.value = preset;
  $('.more').onclick = () => {
    const extra = $('#extra');
    extra.hidden = !extra.hidden;
    if (!extra.hidden) loadCoverage();
    $('.more').setAttribute('aria-expanded',String(!extra.hidden));
  };
  for (const field of [...fields,$('#sort'),$('#query'),$('#chars'),$('#variable')]) field.addEventListener('input',refresh);
  use.addEventListener('input', () => { assessment = 'All'; refresh(); });
  states.forEach(button => button.onclick = () => {
    assessment = button.dataset.state;
    refresh();
  });
  function clearFilters() {
    assessment = 'All';
    [...fields,use].forEach(s => s.selectedIndex = 0);
    $('#query').value = $('#chars').value = '';
    $('#variable').checked = false;
  }
  $('#reset').onclick = () => {
    clearFilters();
    history.replaceState(null,'',location.pathname);
    refresh();
  };
  // Saved is a fresh collection even when this is a same-document navigation.
  $('.saved').onclick = event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    clearFilters();
    if (location.hash !== '#saved') history.pushState(null,'',location.pathname+'#saved');
    refresh();
  };
  window.addEventListener('hashchange',refresh);
  // Browsers may restore form controls after pageshow, without input events.
  window.addEventListener('pageshow', event => setTimeout(() => {
    if (event.persisted || inputs() !== lastInputs) refresh(true);
  }, 0));
  refresh();
}
if ($('#probe')) $('#probe').oninput = event => {
  const p = event.target;
  const gaps = missing(p.value,p);
  $('#answer').textContent = !p.value ? 'Text stays on your device.' : gaps.length ?
    'Missing: '+gaps.map(n => 'U+'+n.toString(16).toUpperCase().padStart(4,'0')).join(' · ') :
    'All entered characters are mapped.';
};
if ($('.comparison')) {
  const cards = all('.comparison .card');
  const filters = all('[data-refine]');
  function compare() {
    let count = 0;
    for (const card of cards) {
      card.hidden = (card.dataset.match === '0' && !$('#include-partial').checked) ||
        (card.dataset.open === '0' && !$('#include-restricted')?.checked) ||
        filters.some(f => f.value && card.dataset[f.dataset.refine] !== f.value);
      if (!card.hidden) count++;
    }
    $('#matches').textContent = count + (count===1 ? ' family' : ' families');
    $('#no-matches').hidden = count !== 0;
  }
  $('.tools').addEventListener('input',compare);
  window.addEventListener('pageshow', () => setTimeout(compare, 0));
  compare();
}
document.documentElement.classList.add('js');
