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

function syncSaved() {
  $('#total').textContent = saved.size;
  all('[data-save]').forEach(button => {
    const selected = saved.has(button.dataset.save);
    button.setAttribute('aria-pressed',String(selected));
    button.title = selected ? 'Remove from saved' : 'Save on this device';
  });
}
syncSaved();
all('[data-save]').forEach(button => button.addEventListener('click',() => {
  const id = button.dataset.save;
  if (saved.has(id)) saved.delete(id); else saved.add(id);
  try { localStorage.setItem(storageKey,JSON.stringify([...saved])); } catch { /* session only */ }
  syncSaved();
  if ($('#query')) refresh();
}));

const cards = all('.card');
const fields = all('[data-field]:not([data-field=use])');
const use = $('[data-field=use]');
const states = all('[data-state]');
const rules = use && JSON.parse($('#assessment').dataset.licenses);
let assessment = 'All';
const normalize = value => value.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g,'');
const pageSize = 60;
let visibleLimit = pageSize;
function refresh(extend = false) {
  if (extend !== true) visibleLimit = pageSize;
  const terms = normalize($('#query').value.trim()).split(/\s+/);
  const selected = location.hash === '#saved';
  const chars = $('#chars').value;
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
    link.href = 'scripts/'+script.selectedOptions[0].dataset.path+'/index.html';
  }
  const sort = $('#sort').value;
  const comparators = {
    featured:(a,b) => a.dataset.rank-b.dataset.rank,
    name:(a,b) => a.dataset.name.localeCompare(b.dataset.name),
    size:(a,b) => a.dataset.size-b.dataset.size,
    coverage:(a,b) => b.dataset.chars-a.dataset.chars
  };
  if ($('.grid').dataset.sort !== sort) {
    cards.sort(comparators[sort]).forEach(card => $('.grid').append(card));
    $('.grid').dataset.sort = sort;
  }
  let count = 0;
  cards.forEach(card => {
    const d = card.dataset;
    const haystack = card.searchText ||= normalize([card.querySelector('.info').textContent,d.keywords,d.key,d.script,d.language,d.publisher].join(' '));
    const match = (!selected || saved.has(d.key)) &&
      terms.every(t => haystack.includes(t)) &&
      fields.every(s => !s.value || d[s.dataset.field].split('|').includes(s.value)) &&
      (!$('#variable').checked || Number(d.variable)) && (!chars || (d.category !== 'Icons' && !missing(chars,card).length));
    const img = card.querySelector('.sample img');
    const versions = variant && match ? (img.variants ||= JSON.parse(img.dataset.variants)) : {};
    const sample = versions[variant];
    if (!match || (variant && !sample) || (script.value && !versions[script.value])) {
      card.hidden = true;
      return;
    }
    totals.All++;
    const detail = card.querySelector('.use-detail');
    detail.hidden = !use.value;
    if (use.value) {
      const [state, reason] = rules[d.terms].uses[use.value];
      totals[state]++;
      if (assessment !== 'All' && assessment !== state) {
        card.hidden = true;
        return;
      }
      detail.firstElementChild.textContent = state;
      detail.firstElementChild.className = 'state '+state;
      detail.lastElementChild.textContent = reason;
    }
    card.hidden = ++count > visibleLimit;
    if (card.hidden) return;
    img.dataset.original ||= img.alt;
    const src = variant ? 'v1/specimens/'+d.key+'/'+sample[0] : 'assets/'+d.key+'.png';
    if (img.getAttribute('src') !== src) img.setAttribute('src',src);
    img.alt = variant ? sample[1] : img.dataset.original;
  });
  states.forEach(button => {
    const state = button.dataset.state;
    button.querySelector('span').textContent = totals[state];
    button.setAttribute('aria-pressed',String(assessment === state));
    button.hidden = state === 'Prohibited' && !totals[state] && assessment !== state;
  });
  const more = $('#more-results');
  more.hidden = count <= visibleLimit;
  if (!more.hidden) more.textContent = 'Show more fonts (' + (count-visibleLimit) + ' remaining)';
  $('#count').textContent = count + (selected?' saved':'') + (count===1?' font family':' font families');
  $('#empty').hidden = count !== 0;
  $('#reset').hidden = !selected && !use.value && !chars && !$('#query').value && !$('#variable').checked &&
      fields.every(s => s.selectedIndex === 0);
}
if ($('#query')) {
  $('#more-results').onclick = () => {
    visibleLimit += pageSize;
    refresh(true);
  };
  const params = new URLSearchParams(location.search);
  const preset = params.get('license');
  if (params.get('collection') === 'restricted') $('[data-field=collection]').value = 'restricted';
  const licenses = $('[data-field=license]');
  if ([...licenses.options].some(o => o.value === preset)) licenses.value = preset;
  $('.more').onclick = () => {
    const extra = $('#extra');
    extra.hidden = !extra.hidden;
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
  window.addEventListener('pageshow', () => setTimeout(() => refresh(true), 0));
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
