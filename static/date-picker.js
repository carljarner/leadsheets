/* The date picker (_date_picker.html), from the James Band intern app's gig
 * form, in English and with a way back to no date. Dates are "YYYY-MM-DD",
 * or '' for none.
 */
(function () {
  function makeDatePicker(picker) {
    const part = name => picker.querySelector(`.date-picker__${name}`);
    const trigger = part('trigger');
    const display = part('display');
    const panel = part('panel');
    const monthLabel = part('month');
    const grid = part('grid');
    const clearBtn = part('clear');
    const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
      'August', 'September', 'October', 'November', 'December'];

    function parseISO(value) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(value || '')) return null;
      const [y, m, d] = value.split('-').map(Number);
      return new Date(y, m - 1, d);
    }
    function toISO(date) {
      const y = date.getFullYear();
      const m = String(date.getMonth() + 1).padStart(2, '0');
      const d = String(date.getDate()).padStart(2, '0');
      return `${y}-${m}-${d}`;
    }
    function formatDisplay(date) {
      return `${date.getDate()} ${MONTHS[date.getMonth()]} ${date.getFullYear()}`;
    }

    let selected = null;
    let viewDate = new Date();
    let onChange = () => {};

    function close() {
      panel.hidden = true;
      picker.classList.remove('open');
    }
    function showSelected() {
      display.textContent = selected ? formatDisplay(selected) : 'No date';
      display.classList.toggle('muted', !selected);
      clearBtn.hidden = !selected;
    }

    function render() {
      monthLabel.textContent = `${MONTHS[viewDate.getMonth()]} ${viewDate.getFullYear()}`;
      grid.innerHTML = '';
      const firstOfMonth = new Date(viewDate.getFullYear(), viewDate.getMonth(), 1);
      const startOffset = (firstOfMonth.getDay() + 6) % 7; // Monday-first
      const daysInMonth = new Date(viewDate.getFullYear(), viewDate.getMonth() + 1, 0).getDate();
      const today = toISO(new Date());
      for (let i = 0; i < startOffset; i++) grid.appendChild(document.createElement('span'));
      for (let day = 1; day <= daysInMonth; day++) {
        const cellDate = new Date(viewDate.getFullYear(), viewDate.getMonth(), day);
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.textContent = day;
        btn.className = 'date-picker__day';
        if (selected && toISO(cellDate) === toISO(selected)) btn.classList.add('is-selected');
        if (toISO(cellDate) === today) btn.classList.add('is-today');
        btn.addEventListener('click', () => {
          selected = cellDate;
          showSelected();
          close();
          render();
          onChange(toISO(cellDate));
        });
        grid.appendChild(btn);
      }
    }

    trigger.addEventListener('click', () => {
      const opening = panel.hidden;
      panel.hidden = !opening;
      picker.classList.toggle('open', opening);
    });
    part('prev').addEventListener('click', () => {
      viewDate.setMonth(viewDate.getMonth() - 1);
      render();
    });
    part('next').addEventListener('click', () => {
      viewDate.setMonth(viewDate.getMonth() + 1);
      render();
    });
    clearBtn.addEventListener('click', () => {
      selected = null;
      showSelected();
      close();
      render();
      onChange('');
    });
    document.addEventListener('click', e => {
      if (!picker.contains(e.target)) close();
    });
    // Esc closes just the panel, not a dialog it's in.
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && !panel.hidden) { e.stopImmediatePropagation(); close(); trigger.focus(); }
    });

    return {
      // Shows `value` ("YYYY-MM-DD" or '') without calling onChange.
      set(value) {
        selected = parseISO(value);
        viewDate = selected ? new Date(selected.getFullYear(), selected.getMonth(), 1) : new Date();
        viewDate.setDate(1);
        close();
        showSelected();
        render();
      },
      get() { return selected ? toISO(selected) : ''; },
      onChange(fn) { onChange = fn; },
    };
  }

  window.makeDatePicker = makeDatePicker;
})();
