"use strict";
const $ = selector => document.querySelector(selector);
const all = selector => Array.from(document.querySelectorAll(selector));
const saved = new Set();
const storageKey = 'fontcommons.saved.ids';
try {
  const data = JSON.parse(localStorage.getItem(storageKey) || '[]');
  if (Array.isArray(data)) data.forEach(id => saved.add(id));
} catch { /* Storage is optional. */ }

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
  const ranges = JSON.parse(element.dataset.ranges);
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
const fields = all('[data-field]');
const normalize = value => value.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g,'');
function refresh() {
  const terms = normalize($('#query').value.trim()).split(/\s+/);
  const selected = location.hash === '#saved';
  const chars = $('#chars').value;
  const script = $('[data-field=script]');
  const language = $('[data-field=language]').value;
  const variant = script.value || (language && 'lang-'+language);
  const link = $('#compare-link a');
  $('#compare-link').hidden = !script.value;
  if (script.value) {
    link.textContent = 'Compare '+script.value+' samples →';
    link.href = 'scripts/'+script.selectedOptions[0].dataset.path+'/index.html';
  }
  let count = 0;
  cards.forEach(card => {
    const d = card.dataset;
    const haystack = normalize([card.textContent,d.keywords,d.key,d.script,d.language,d.publisher].join(' '));
    const match = (!selected || saved.has(d.key)) &&
      terms.every(t => haystack.includes(t)) &&
      fields.every(s => !s.value || d[s.dataset.field].split('|').includes(s.value)) &&
      (!$('#variable').checked || Number(d.variable)) && (!chars || !missing(chars,card).length);
    const img = card.querySelector('.sample img');
    const versions = JSON.parse(img.dataset.variants);
    const sample = versions[variant];
    card.hidden = !match || Boolean(variant && !sample?.image);
    if (card.hidden) return;
    img.dataset.original ||= img.alt;
    const src = variant ? 'v1/'+sample.image : 'assets/'+d.key+'.png';
    if (img.getAttribute('src') !== src) img.setAttribute('src',src);
    img.alt = variant ? sample.text : img.dataset.original;
    if (match) count++;
  });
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
  $('#count').textContent = count + (selected?' saved':'') + (count===1?' font family':' font families');
  $('#empty').hidden = count !== 0;
  $('#reset').hidden = !selected && !chars && !$('#query').value && !$('#variable').checked &&
      fields.every(s => s.selectedIndex === 0);
}
if ($('#query')) {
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
  window.addEventListener('hashchange',refresh);
  $('#reset').onclick = () => {
    fields.forEach(s => s.selectedIndex = 0);
    $('#query').value = $('#chars').value = '';
    $('#variable').checked = false;
    history.replaceState(null,'',location.pathname);
    refresh();
  };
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
  compare();
}
document.documentElement.classList.add('js');
