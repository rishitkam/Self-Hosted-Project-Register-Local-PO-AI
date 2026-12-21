// Small conveniences. Every page also works without this file.

// Column names for the narrow table layout.
for (const table of document.querySelectorAll('.table table:not(.inputs)')) {
  const names = [...table.querySelectorAll('thead th')].map((th) => th.textContent.trim());
  for (const row of table.tBodies[0].rows) {
    [...row.cells].forEach((cell, i) => { if (cell.tagName === 'TD' && cell.colSpan === 1 && names[i]) cell.dataset.label = names[i]; });
  }
}

// Tell screen readers about fields the browser marks as invalid, but not before the person used them.
const syncInvalid = (el) => {
  if (el.matches?.('input, select, textarea')) el.setAttribute('aria-invalid', el.matches(':user-invalid'));
};
document.addEventListener('blur', (e) => syncInvalid(e.target), true);
document.addEventListener('change', (e) => syncInvalid(e.target), true);
document.addEventListener('invalid', (e) => syncInvalid(e.target), true);
document.querySelector('[aria-invalid="true"]')?.focus();

document.addEventListener('submit', (e) => {
  const form = e.target;
  if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) { e.preventDefault(); return; }
  const button = e.submitter;
  if (form.dataset.busy && button) {
    button.setAttribute('aria-busy', 'true');
    const note = document.createElement('p');
    note.className = 'hint wide';
    note.setAttribute('role', 'status');
    form.append(note);
    note.textContent = form.dataset.busy;
  }
  // Disable after the form data is collected, so a double click cannot send it twice.
  if (button) setTimeout(() => { button.disabled = true; });
});
window.addEventListener('pageshow', (e) => {
  if (e.persisted) for (const b of document.querySelectorAll('button:disabled')) { b.disabled = false; b.removeAttribute('aria-busy'); }
});

// Purchase order screen: show where a value stands in the PDF.
const form = document.getElementById('confirm');
if (form) {
  const mark = document.createElement('div');
  mark.className = 'mark';
  form.addEventListener('focusin', (e) => {
    const { page, x, y, w, h } = e.target.closest('[data-page]')?.dataset ?? {};
    mark.remove();
    if (!page) return;
    const sheet = document.getElementById(`page-${page}`), pane = sheet.closest('.pdf');
    Object.assign(mark.style, { left: `${x - 0.5}%`, top: `${y - 0.3}%`, width: `${+w + 1}%`, height: `${+h + 0.6}%` });
    sheet.append(mark);
    pane.scrollTop = sheet.offsetTop + mark.offsetTop - pane.clientHeight / 3;
  });
  const target = document.getElementById('target'), fresh = document.getElementById('new-project');
  const update = () => { fresh.hidden = target.value !== ''; };
  target.addEventListener('change', update);
  update();
}
