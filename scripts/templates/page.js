/* K-pop 생존 분석 튜토리얼 페이지의 동작. build_tutorial.py가 <script>에 그대로 넣는다.
   외부 라이브러리를 쓰지 않는다. 스크립트가 꺼져 있어도 본문·그림·코드는 모두 읽을 수 있다.
   탐색기의 숫자는 빌드할 때 파이썬(lifelines)으로 계산해 JSON으로 넣어 둔 값이고, 여기서는 그리기만 한다. */
(() => {
  'use strict';

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const SVG_NS = 'http://www.w3.org/2000/svg';
  const percent = (value, digits = 0) => (100 * value).toFixed(digits) + '%';

  // 자료에서 온 문자열은 항상 텍스트 노드로 넣는다. innerHTML은 쓰지 않는다.
  function el(tag, attributes = {}, ...children) {
    const node = document.createElement(tag);
    for (const [name, value] of Object.entries(attributes)) {
      if (name === 'text') node.textContent = value;
      else if (value != null && value !== false) node.setAttribute(name, value);
    }
    node.append(...children.filter(child => child != null && child !== false && child !== ''));
    return node;
  }

  function svgEl(tag, attributes = {}, text) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
    if (text != null) node.textContent = text;
    return node;
  }

  // 열기, 바깥 클릭, Escape와 키보드 초점 복귀는 브라우저의 팝오버 동작을 따른다.
  function contents() {
    const menu = $('#contents');
    const trigger = $('.toc-link');
    if (!menu || !trigger) return;
    if (!menu.showPopover) {
      trigger.addEventListener('click', () => menu.scrollIntoView());
      return;
    }
    const close = () => {
      if (menu.matches(':popover-open')) menu.hidePopover();
    };
    menu.addEventListener('click', event => {
      if (event.target.closest('a')) close();
    });
    document.addEventListener('focusin', event => {
      if (!trigger.contains(event.target) && !menu.contains(event.target)) close();
    });
    // 이전 목차 주소를 북마크한 경우에도 해당 메뉴를 연다.
    const fromHash = () => {
      if (location.hash === '#contents') menu.showPopover();
      else close();
    };
    addEventListener('hashchange', fromHash);
    fromHash();
  }

  // 심화 설명 안의 제목도 주소로 곧바로 찾아갈 수 있다.
  function revealTarget() {
    const reveal = () => {
      const anchor = document.getElementById(location.hash.slice(1));
      const parent = anchor?.closest('details.deep-dive');
      if (parent && !parent.open) {
        parent.open = true;
        anchor.scrollIntoView();
      }
    };
    addEventListener('hashchange', reveal);
    reveal();
  }

  // ── 튜토리얼 검색 ──
  // 닫힌 절도 색인하되, 탐색기의 원자료와 조작 버튼은 검색 대상에서 뺀다.
  function articleIndex() {
    const entries = [];
    let chapter = '들어가며';
    const blocks = $$('.lead-copy h1, .lead-copy p, .dot-label, .dot-count, .dot-stat, .dot-cover figcaption, .takeaway, ' +
      '.story :is(h2, h3, .prose p, .prose li, .prose tr, .dataframe tr, .highlight pre, .jp-RenderedText pre, ' +
      '.code-title, .deep-dive > summary, .checkpoint > summary, .chart figcaption > span, .gap-equation > div, .widget-note)');
    for (const node of blocks) {
      const text = node.textContent;
      if (!text.trim() || node.matches('li p')) continue;
      const heading = node.matches('h1,h2,h3,summary');
      const code = node.matches('.highlight pre,.code-title');
      if (node.matches('h2')) chapter = text.trim().replace(/^(\d+)\.\s*/, '$1절 · ');
      let caption = chapter;
      if (node.matches('h2')) caption = '절 제목';
      else if (code) {
        const title = node.closest('details.code')?.querySelector('.code-title');
        caption = (title && node !== title ? chapter.split(' · ')[0] + ' · ' + title.textContent : chapter) + ' · 코드';
      } else if (node.matches('tr')) caption += ' · 표';
      else if (node.closest('figure')) caption += ' · 그림';
      // 공백 없이 입력해도 원래 문장과 코드의 글자 위치를 찾을 수 있게 한다.
      const positions = Array.from(text.matchAll(/\S/g), match => match.index);
      entries.push({node, text, caption, heading, code, positions, key:text.replace(/\s/g, '').toLowerCase()});
    }
    return entries;
  }

  // 구문 강조용 span에 나뉜 검색어도 원문을 수정하지 않고 강조한다.
  function matchRange(node, start, end) {
    const range = document.createRange();
    const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    let offset = 0;
    while (walker.nextNode()) {
      const part = walker.currentNode;
      const next = offset + part.length;
      if (offset <= start && start < next) range.setStart(part, start - offset);
      if (end <= next) {
        range.setEnd(part, end - offset);
        return range;
      }
      offset = next;
    }
  }

  function articleSearch(finder) {
    const panel = $('#article-search');
    const trigger = $('.search-trigger');
    if (!panel?.showModal || !trigger) return;
    const input = $('#article-query');
    const results = $('#article-results');
    const examples = $('.search-examples', panel);
    const status = $('#search-status');
    const shortcut = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘ K' : 'Ctrl K';
    let entries;
    let matches = [];
    let active = -1;
    let timer;

    function search(query) {
      const key = query.normalize('NFC').toLowerCase().replace(/\s/g, '');
      if (!key) return [];
      const hits = [];
      for (const entry of entries) {
        const at = entry.key.indexOf(key);
        if (at === -1) continue;
        const start = entry.positions[at];
        const end = entry.positions[at + key.length - 1] + 1;
        const score = entry.heading ? 0 : entry.key === key ? 1 : entry.code ? 3 : 2;
        hits.push({...entry, start, end, score});
      }
      // 기존 그룹 검색기의 한글·초성·영문 매칭과 동명이인 구분을 그대로 쓴다.
      if (finder) {
        for (const group of finder.search(query)) {
          const exact = [group.ko, group.en].some(name => name.toLowerCase().replace(/\s/g, '') === key);
          if (!exact && (key.length < 2 || (hits.length && !/[가-힣ㄱ-ㅎ]/.test(key)))) continue;
          const text = group.ko === group.en ? group.ko : group.ko + ' · ' + group.en;
          hits.push({group, text, caption:'그룹 검색기 · ' + group.debut + '년 데뷔', score:exact ? 0 : 4});
        }
      }
      return hits.sort((a,b) => a.score - b.score);
    }

    function option(hit, index) {
      const line = el('span', {class:'snippet'});
      if (hit.group) line.textContent = hit.text;
      else {
        const {text, start, end} = hit;
        let before = text.slice(0, start);
        let after = text.slice(end);
        if (hit.node.matches('tr')) {
          before = before.trimStart().replace(/\n+/g, ' · ');
          after = after.trimEnd().replace(/\n+/g, ' · ');
        } else if (hit.node.matches('pre')) {
          if (hit.code) line.classList.add('source-line');
          before = before.split('\n').pop().trimStart();
          after = after.split('\n')[0];
        }
        line.append(before.length > 17 ? '…' + before.slice(-17).replace(/^\S{1,6}\s/, '') : before,
          el('mark', {text:text.slice(start, end)}), after.slice(0, 80));
      }
      return el('li', {role:'option', id:'article-hit-' + index, 'aria-selected':'false'},
        el('small', {text:hit.caption}), line);
    }

    function select(index) {
      results.children[active]?.setAttribute('aria-selected', 'false');
      active = index;
      const item = results.children[active];
      if (!item) {
        input.removeAttribute('aria-activedescendant');
        return;
      }
      item.setAttribute('aria-selected', 'true');
      input.setAttribute('aria-activedescendant', item.id);
      item.scrollIntoView({block:'nearest'});
    }

    function update() {
      const query = input.value.trim();
      matches = search(query);
      results.replaceChildren(...matches.map(option));
      results.hidden = !matches.length;
      examples.hidden = !!query;
      status.textContent = !query ? shortcut : matches.length ? '검색 결과 ' + matches.length + '개' : '검색 결과가 없습니다.';
      input.setAttribute('aria-expanded', String(!!matches.length));
      results.scrollTop = 0;
      select(matches.length ? 0 : -1);
    }

    function visit(hit) {
      if (!hit) return;
      panel.close();
      clearTimeout(timer);
      CSS.highlights?.delete('found');
      if (hit.group) {
        finder.choose(hit.group);
        $('#finder-input').focus({preventScroll:true});
        $('#group-finder').scrollIntoView();
        return;
      }
      let {node, start, end} = hit;
      for (let parent = node.closest('details'); parent; parent = parent.parentElement.closest('details')) {
        parent.open = true;
      }
      // 짧은 계산은 데스크톱에서 같은 제목을 출력 옆에 따로 표시한다.
      if (node.matches('.code-title')) {
        const label = $('.result-label', node.closest('.jp-CodeCell'));
        if (label?.offsetWidth) node = label;
      }
      const range = matchRange(node, start, end);
      const target = node.closest('summary') || node;
      if (!target.hasAttribute('tabindex') && !target.matches('summary')) {
        target.tabIndex = -1;
        target.addEventListener('blur', () => {
          if (target.tabIndex === -1) target.removeAttribute('tabindex');
        }, {once:true});
      }
      target.focus({preventScroll:true});
      const spot = range.startContainer.parentElement;
      spot.scrollIntoView({block:hit.heading ? 'start' : 'center', inline:'nearest'});
      if (CSS.highlights) {
        CSS.highlights.set('found', new Highlight(range));
        timer = setTimeout(() => CSS.highlights.delete('found'), 4500);
      }
    }

    function open() {
      entries ??= articleIndex();
      panel.showModal();
      input.select();
      update();
    }
    trigger.hidden = false;
    trigger.title = '튜토리얼 검색 (' + shortcut + ')';
    trigger.addEventListener('click', open);
    $('.search-close', panel).addEventListener('click', () => panel.close());
    panel.addEventListener('click', event => {
      if (event.target === panel) panel.close();
    });
    examples.addEventListener('click', event => {
      if (!event.target.matches('button')) return;
      input.value = event.target.textContent;
      input.focus();
      update();
    });
    input.addEventListener('input', update);
    input.addEventListener('keydown', event => {
      if (event.isComposing || !matches.length) return;
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        select((active + (event.key === 'ArrowDown' ? 1 : -1) + matches.length) % matches.length);
      } else if (event.key === 'Enter') {
        event.preventDefault();
        visit(matches[active]);
      }
    });
    results.addEventListener('click', event => {
      const item = event.target.closest('li');
      if (item) visit(matches[[...results.children].indexOf(item)]);
    });
    document.addEventListener('keydown', event => {
      if (event.isComposing || !(event.metaKey || event.ctrlKey) || event.altKey || event.shiftKey ||
          event.code !== 'KeyK' || $('dialog[open]')) return;
      event.preventDefault();
      open();
    });
  }

  // 출력과 버튼 문구를 제외한 해당 셀의 소스만 복사한다.
  function codeCopy() {
    const exercises = $('#exercises')?.closest('.prose');
    const examples = exercises ? $$('.highlight:has(+ .checkpoint) pre', exercises) : [];
    for (const block of [...$$('details.code pre'), ...examples]) {
      const cell = block.closest('details.code');
      const title = cell ? $('.code-title', cell).textContent : (examples.indexOf(block) + 1) + '번 실습';
      const copy = el('button', {type:'button', text:'코드 복사', 'aria-label':title + ' 코드 복사'});
      const message = el('span', {role:'status'});
      const heading = el('div', {class:'practice-tools'}, message, copy);
      if (cell) {
        const count = block.textContent.trimEnd().split('\n').length;
        heading.prepend(el('span', {class:'code-info', text:'Python · ' + count + '줄'}));
      }
      block.before(heading);
      let timer;
      copy.addEventListener('click', async () => {
        clearTimeout(timer);
        try {
          await navigator.clipboard.writeText(block.textContent);
          message.textContent = '복사했습니다.';
        } catch {
          const range = document.createRange();
          range.selectNodeContents(block);
          const selection = getSelection();
          selection.removeAllRanges();
          selection.addRange(range);
          message.textContent = '선택된 코드를 복사하세요.';
        }
        timer = setTimeout(() => { message.textContent = ''; }, 4000);
      });
    }
  }

  // ── 읽는 위치와 현재 절. 목차의 문구를 그대로 써서 절 제목을 한 곳에서 관리한다. ──
  function reading() {
    const bar = $('.progress');
    const brand = $('.brand-title');
    const place = $('.toc-link .place');
    const course = brand.textContent;
    const chapters = $$('.toc-inline a').map(link => ({
      link,
      anchor: document.getElementById(link.hash.slice(1)),
      title: link.textContent.trim(),
      nav: $(`.topbar a[href="${link.hash}"]`)
    }));
    let active = -1;
    let queued = false;
    function update() {
      queued = false;
      const scrollable = document.documentElement.scrollHeight - innerHeight;
      const ratio = scrollable > 0 ? Math.max(0, Math.min(1, scrollY / scrollable)) : 0;
      const line = Math.min(145, Math.max(100, innerHeight * .17));
      let index = chapters.length - 1;
      while (index >= 0 && chapters[index].anchor.getBoundingClientRect().top > line) index--;
      if (bar) bar.style.transform = `scaleX(${ratio})`;
      if (index === active) return;
      chapters[active]?.nav?.removeAttribute('aria-current');
      chapters[active]?.link.removeAttribute('aria-current');
      active = index;
      const chapter = chapters[index];
      chapter?.nav?.setAttribute('aria-current', 'location');
      chapter?.link.setAttribute('aria-current', 'location');
      brand.textContent = chapter ? `${index + 1}. ${chapter.title}` : course;
      brand.parentElement.setAttribute('aria-label', `${brand.textContent} 맨 위로`);
      place.textContent = chapter ? `${index + 1}/${chapters.length}` : '';
    }
    const request = () => { if (!queued) { queued = true; requestAnimationFrame(update); } };
    addEventListener('scroll', request, {passive: true});
    addEventListener('resize', request);
    document.addEventListener('toggle', request, true);
    update();
  }

  // ── 출력 표: 글자가 든 칸은 왼쪽으로 맞춘다 (숫자 칸은 오른쪽 정렬) ──
  function alignTableCells() {
    const numeric = /^[\s\d.,%+\-–−~()/:×<>=eE]*$/;
    const empty = new Set(['', 'NaN', '<NA>', 'None', '–']);
    for (const table of $$('table.dataframe')) {
      const columns = new Map();        // 오른쪽에서 센 열 번호 -> 그 열의 칸들
      for (const row of $$('tbody tr', table)) {
        const cells = [...row.children];
        cells.forEach((cell, index) => {
          if (cell.tagName !== 'TD') return;
          const key = cells.length - index;
          if (!columns.has(key)) columns.set(key, []);
          columns.get(key).push(cell);
        });
      }
      // 값의 절반 넘게 글인 열은 열 이름까지 통째로 왼쪽에 맞춘다. 한 열 안에서 정렬이 섞이지 않게 한다.
      const head = $('thead tr', table);
      const names = head ? [...head.children] : [];
      for (const [key, cells] of columns) {
        const filled = cells.filter((cell) => !empty.has(cell.textContent.trim()));
        const texts = filled.filter((cell) => !numeric.test(cell.textContent.trim()));
        if (!filled.length || texts.length * 2 <= filled.length) continue;
        for (const cell of cells) cell.classList.add('text');
        const name = names[names.length - key];
        if (name) name.classList.add('text');
      }
    }
  }

  // 넘치는 코드, 표, 그림은 키보드로도 스크롤할 수 있게 한다.
  function markScrollableOutputs() {
    for (const pre of $$('details.code[open] pre')) {
      if (pre.scrollHeight > pre.clientHeight + 1 || pre.scrollWidth > pre.clientWidth + 1) {
        pre.tabIndex = 0;
        pre.setAttribute('role', 'region');
        pre.setAttribute('aria-label', $('.code-title', pre.closest('details')).textContent + ' 코드 (스크롤 가능)');
      } else {
        pre.removeAttribute('tabindex');
        pre.removeAttribute('role');
        pre.removeAttribute('aria-label');
      }
    }
    for (const box of $$('.jp-RenderedHTML, .prose table, .km-table .table-scroll, .chart-scroll')) {
      if (box.closest('details:not([open])')) continue;
      const chart = box.classList.contains('chart-scroll');
      let note = box.nextElementSibling;
      if (!note?.classList.contains('scroll-note')) note = null;
      if (box.scrollWidth > box.clientWidth + 1) {
        if (!note) {
          note = document.createElement('span');
          note.className = 'scroll-note';
          note.setAttribute('aria-hidden', 'true');
          note.textContent = chart ? '그림을 좌우로 넘기면 나머지 칸을 볼 수 있습니다.'
            : '표를 좌우로 넘기면 나머지 열을 볼 수 있습니다.';
          box.after(note);
        }
        box.tabIndex = 0;
        box.setAttribute('role', 'region');
        box.setAttribute('aria-label', (chart ? '그림' : '표') + ' (좌우로 넘겨 볼 수 있습니다)');
      } else {
        note?.remove();
        box.removeAttribute('tabindex');
        box.removeAttribute('role');
        box.removeAttribute('aria-label');
      }
    }
  }

  function scrollableOutputs() {
    markScrollableOutputs();
    let queued = false;
    const refresh = () => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => { queued = false; markScrollableOutputs(); });
    };
    addEventListener('resize', refresh, { passive: true });
    document.addEventListener('toggle', refresh, true);
  }

  // ── 본문 표: 아주 짧은 칸은 줄을 바꾸지 않는다 ("5–6"이나 "정제·관리"가 두 줄로 갈라지지 않게) ──
  function shortCells() {
    for (const cell of $$('.prose td, .prose th')) {
      if (cell.textContent.trim().length <= 7) cell.classList.add('short');
    }
  }

  // ── 그림 크게 보기 ──
  function zoom() {
    const viewer = $('dialog.zoom');
    if (!viewer || typeof viewer.showModal !== 'function') return;
    const region = $('.full-chart', viewer);
    const title = el('strong', {class: 'zoom-label'});
    const fit = el('button', {type: 'button', class: 'zoom-fit', 'aria-controls': 'zoom-chart'});
    const hint = el('p', {class: 'zoom-hint', id: 'zoom-hint'});
    $('form', viewer).prepend(title, fit);
    region.before(hint);
    region.id = 'zoom-chart';
    const full = new Image();
    let opener = null;
    let source = null;
    let fitted = false;

    function layout() {
      if (!viewer.open || !source) return;
      // 좁은 화면에서는 원본 해상도로 열고, 한 번에 전체를 볼 수도 있게 한다.
      const natural = source.naturalWidth || source.width;
      const large = Math.round(Math.max(natural, Math.min(natural * 1.6, innerWidth * 0.9)));
      viewer.style.setProperty('--zoom-width', large + 'px');
      const height = large * source.naturalHeight / natural;
      const horizontal = large > region.clientWidth + 1;
      const vertical = height > parseFloat(getComputedStyle(region).maxHeight) + 1;
      fit.hidden = !horizontal && !vertical;
      fit.textContent = fitted ? '확대하기' : '화면에 맞추기';
      viewer.classList.toggle('fitted', fitted);
      hint.hidden = fitted || fit.hidden;
      if (hint.hidden) region.removeAttribute('aria-describedby');
      else region.setAttribute('aria-describedby', hint.id);
      const direction = horizontal ? (vertical ? '상하좌우' : '좌우') : '위아래';
      hint.textContent = `그림을 ${direction}로 밀거나 방향키로 이동하세요.`;
    }

    fit.addEventListener('click', () => {
      fitted = !fitted;
      layout();
      region.scrollTo(0, 0);
    });
    addEventListener('resize', layout);
    viewer.addEventListener('close', () => {
      opener?.focus({preventScroll: true});
      opener = source = null;
    });
    for (const figure of $$('figure.chart')) {
      const button = $('button', figure);
      const image = $('img', figure);
      if (!button || !image) continue;
      const number = $('figcaption b', figure).textContent.trim();
      button.setAttribute('aria-label', `${number} 크게 보기`);
      const open = () => {
        opener = button;
        source = image;
        fitted = false;
        title.textContent = number;
        viewer.setAttribute('aria-label', `${number} 크게 보기`);
        full.src = image.src;
        full.alt = image.alt;
        region.replaceChildren(full);
        viewer.showModal();
        layout();
        region.scrollTo(0, 0);
        if (!fit.hidden) region.focus({preventScroll: true});
      };
      button.hidden = false;
      button.addEventListener('click', open);
      image.addEventListener('click', open);
      image.style.cursor = 'zoom-in';
    }
    viewer.addEventListener('click', event => { if (event.target === viewer) viewer.close(); });
  }

  // ── 생존곡선 탐색기 ──
  function kmExplorer() {
    const root = $('#km-explorer');
    const source = $('#km-data');
    if (!root || !source) return;
    const data = JSON.parse(source.textContent);
    const form = $('form', root);
    const plot = $('.km-plot', root);
    const chart = $('svg', plot);
    const tip = $('.km-tip', plot);
    const stats = $('.km-stats', root);
    const legend = $('.km-legend', root);
    const insight = $('.km-insight', root);
    const rows = $('.km-table tbody', root);
    const X = data.max_year;
    const REFERENCE = 'all|all|with';
    const reference = data.curves[REFERENCE];
    const COLORS = {selected: 'var(--teal)', reference: '#76767e'};
    const time = index => (index === 0 ? 0.5 : index);          // 0번은 데뷔한 해에 끝난 그룹(T = 0.5)
    const yearName = index => (index === 0 ? '데뷔한 해' : `데뷔 후 ${index}년`);
    let view = null;
    let hover = null;
    let drawnWidth = 0;

    function selection() {
      const [gender, label, units] = Object.keys(data.filters).map(name => form.elements['km-' + name].value);
      const names = [];
      if (gender !== 'all') names.push(data.filters.gender.options[gender]);
      if (label !== 'all') names.push(data.filters.label.options[label]);
      if (units === 'without') names.push('유닛·파생 그룹 제외');
      const key = [gender, label, units].join('|');
      const color = COLORS.selected;
      return {key, curve: data.curves[key], name: names.join(' · ') || '전체', color};
    }

    // 계단 모양 곡선의 꼭짓점. values[k]는 time(k)에서 종료를 반영한 직후의 값이다.
    function steps(values, last) {
      const points = [[0, 1]];
      let previous = 1;
      for (let k = 0; k <= X && time(k) <= last; k++) {
        points.push([time(k), previous], [time(k), values[k]]);
        previous = values[k];
      }
      points.push([Math.min(last, X), previous]);
      return points;
    }

    function draw() {
      const {key, curve, name, color} = selection();
      const width = Math.max(280, Math.round(plot.clientWidth));
      const height = Math.round(Math.min(320, Math.max(232, width * 0.48)));
      const margin = {top: 14, right: 19, bottom: 32, left: 46};
      const x = t => margin.left + (width - margin.left - margin.right) * t / X;
      const y = s => margin.top + (height - margin.top - margin.bottom) * (1 - s);
      const line = points => 'M' + points.map(([t, s]) => `${x(t).toFixed(1)},${y(s).toFixed(1)}`).join('L');
      drawnWidth = Math.round(plot.clientWidth);
      view = {x, y, width, height, margin, key, curve, name, color};
      chart.setAttribute('viewBox', `0 0 ${width} ${height}`);
      chart.replaceChildren();

      for (const level of [0, 0.25, 0.5, 0.75, 1]) {
        chart.append(
          svgEl('line', {x1: margin.left, x2: width - margin.right, y1: y(level), y2: y(level),
                         class: level === 0 ? 'axis' : level === 0.5 ? 'half' : 'grid'}),
          svgEl('text', {x: margin.left - 8, y: y(level) + 4, 'text-anchor': 'end'}, percent(level)));
      }
      // 작은 화면에서는 눈금을 줄이되 비교 기준인 7년은 항상 남긴다.
      const every = width < 560 ? 5 : 1;
      for (let t = 0; t <= X; t++) {
        if (t % every && t !== 7) continue;
        chart.append(svgEl('text', {x: x(t), y: y(0) + 22, 'text-anchor': 'middle',
                                    class: t === 7 ? 'seven-label' : 'tick'}, `${t}년`));
      }
      chart.append(svgEl('line', {x1: x(7), x2: x(7), y1: margin.top, y2: y(0), class: 'seven'}));

      if (curve) {
        // 모든 표본에서 같은 연차에 같은 색이 오도록 가로축 전체를 기준으로 한다.
        const defs = svgEl('defs');
        const ink = svgEl('linearGradient', {id: 'km-ink', gradientUnits: 'userSpaceOnUse', x1: x(0), x2: x(X)});
        ink.append(svgEl('stop', {offset: 0, 'stop-color': 'var(--track-start)'}),
                   svgEl('stop', {offset: .5, 'stop-color': color}),
                   svgEl('stop', {offset: 1, 'stop-color': 'var(--track-end)'}));
        defs.append(ink);
        chart.append(defs);
        // 넓이가 있는 채색은 신뢰구간에만 사용한다.
        const band = [...steps(curve.high, curve.last), ...steps(curve.low, curve.last).reverse()];
        chart.append(svgEl('path', {d: line(band) + 'Z', fill: 'url(#km-ink)', 'fill-opacity': .16}));
        if (key !== REFERENCE) {
          chart.append(svgEl('path', {d: line(steps(reference.survival, reference.last)), fill: 'none',
                                      stroke: COLORS.reference, 'stroke-width': 1.8, 'stroke-dasharray': '5 4'}));
        }
        chart.append(svgEl('path', {d: line(steps(curve.survival, curve.last)), fill: 'none', stroke: 'url(#km-ink)',
                                    'stroke-width': 3, 'stroke-linejoin': 'round', 'stroke-linecap': 'round'}));
        if (curve.last >= 7) {
          const marker = svgEl('g', {class: 'seven-dot', transform: `translate(${x(7)} ${y(curve.survival[7])})`, fill: 'var(--seven)'});
          marker.append(svgEl('circle', {r: 11, opacity: .12}),
                        svgEl('circle', {r: 6, stroke: '#fff', 'stroke-width': 2}));
          chart.append(marker);
        }
      } else {
        chart.append(svgEl('text', {x: width / 2, y: height / 2, 'text-anchor': 'middle'}, '이 조건에 맞는 팀이 없습니다.'));
      }
      const layer = svgEl('g', {class: 'hover', visibility: 'hidden'});
      layer.append(
        svgEl('line', {class: 'crosshair', y1: margin.top, y2: y(0)}),
        svgEl('circle', {r: 4, fill: COLORS.reference, stroke: '#fff', 'stroke-width': 2}),
        svgEl('circle', {r: 5, fill: color, stroke: '#fff', 'stroke-width': 2}));
      chart.append(layer);
      describe();
      setHover(hover);
    }

    // 곡선 아래의 범례, 요약 칸, 해설 문장, 표를 지금 고른 집단으로 다시 쓴다.
    function describe() {
      const {key, curve, name, color} = view;
      legend.replaceChildren();
      stats.replaceChildren();
      rows.replaceChildren();
      if (!curve) {
        insight.textContent = '이 조건에 맞는 팀이 없습니다. 조건을 바꿔 보세요.';
        chart.setAttribute('aria-label', '조건에 맞는 팀이 없습니다.');
        return;
      }
      legend.append(el('span', {class: 'key'}, el('i'), `${name} ${curve.teams}팀`));
      if (key !== REFERENCE) {
        legend.append(el('span', {class: 'key comparison'}, el('i', {style: `border-color:${COLORS.reference}`}), `전체 ${reference.teams}팀`));
      }
      legend.append(el('span', {class: 'key band'}, el('i'), '95% 신뢰구간'));

      const seven = {teams: curve.at_risk[7], ended: curve.ended[7]};
      const tiles = [
        ['추정 중앙값', curve.median == null ? '미도달' : curve.median < 1 ? '1년 미만' : `${curve.median}년`],
        ['5년 뒤 생존율', curve.last >= 5 ? percent(curve.survival[5], 1) : '–'],
        ['7년 뒤 종료율', seven.teams ? percent(seven.ended / seven.teams, 1) : '–'],
      ];
      for (const [term, value] of tiles) {
        stats.append(el('div', {}, el('dt', {text: term}), el('dd', {text: value})));
      }

      if (!seven.teams) {
        insight.textContent = '이 조건에서는 7년 차까지 관찰된 팀이 없습니다.';
      } else {
        const near = curve.nearby;
        let text = `데뷔 7년 뒤까지 남은 ${seven.teams}팀 중 ${seven.ended}팀이 그해 첫 활동을 마쳤습니다.`;
        if (near.at_risk) {
          text += ` 주변 4개 연도(${data.nearby.join('·')}년)를 합친 종료율은 ${percent(near.events / near.at_risk, 1)}입니다.`;
        }
        if (seven.teams < 30) text += ' 남은 팀이 30팀 미만이라 한두 팀 차이로도 비율이 크게 달라집니다.';
        insight.textContent = text;
      }

      for (let k = 0; k <= X && curve.at_risk[k]; k++) {
        rows.append(el('tr', {class: k === 7 ? 'seven' : null},
          el('td', {text: k === 0 ? '데뷔한 해' : `${k}년`}),
          el('td', {text: curve.at_risk[k]}),
          el('td', {text: curve.ended[k]}),
          el('td', {text: percent(curve.ended[k] / curve.at_risk[k], 1)}),
          el('td', {text: percent(curve.survival[k], 1)}),
          el('td', {text: `${percent(curve.low[k], 1)}–${percent(curve.high[k], 1)}`})));
      }
      chart.setAttribute('aria-label',
        `${name} ${curve.teams}팀의 카플란–마이어 생존곡선. ${insight.textContent} 좌우 화살표 키로 연차를 옮길 수 있습니다.`);
    }

    function setHover(year) {
      hover = year;
      const layer = $('.hover', chart);
      const marker = $('.seven-dot', chart);
      if (marker) marker.setAttribute('visibility', year == null ? 'visible' : 'hidden');
      if (year == null || !layer || !view || !view.curve) {
        if (layer) layer.setAttribute('visibility', 'hidden');
        tip.hidden = true;
        return;
      }
      const {x, y, width, height, key, curve, name, color} = view;
      const observed = time(year) <= curve.last;
      const position = x(time(year));
      const [crosshair, referenceDot, dot] = layer.children;
      layer.setAttribute('visibility', 'visible');
      crosshair.setAttribute('x1', position);
      crosshair.setAttribute('x2', position);
      dot.setAttribute('cx', position);
      dot.setAttribute('cy', y(curve.survival[year]));
      dot.setAttribute('visibility', observed ? 'inherit' : 'hidden');
      referenceDot.setAttribute('cx', position);
      referenceDot.setAttribute('cy', y(reference.survival[year]));
      referenceDot.setAttribute('visibility', key === REFERENCE ? 'hidden' : 'inherit');

      tip.replaceChildren(el('strong', {text: yearName(year)}));
      if (observed) {
        tip.append(el('span', {class: 'row'}, el('i', {style: `background:${color}`}),
          `${name} ${percent(curve.survival[year])} (${percent(curve.low[year])}–${percent(curve.high[year])})`));
      } else {
        tip.append(el('span', {class: 'row', text: `${name}은 이 연차까지 관찰된 팀이 없습니다`}));
      }
      if (key !== REFERENCE) {
        tip.append(el('span', {class: 'row'}, el('i', {style: `background:${COLORS.reference}`}), `전체 ${percent(reference.survival[year])}`));
      }
      if (observed && curve.at_risk[year]) {
        tip.append(el('span', {class: 'detail', text:
          `남아 있던 ${curve.at_risk[year]}팀 중 ${curve.ended[year]}팀 종료 · 비율 ${percent(curve.ended[year] / curve.at_risk[year], 1)}`}));
      }
      tip.hidden = false;
      // 양쪽 모두 좁으면 말풍선을 그래프 안쪽으로 당기고 선택한 점을 가리지 않는 쪽에 둔다.
      const plotWidth = plot.getBoundingClientRect().width;
      const tipWidth = tip.getBoundingClientRect().width;
      const px = position * plotWidth / width;
      const right = px + 12;
      const left = px - 12 - tipWidth;
      const fitsRight = right + tipWidth <= plotWidth;
      tip.style.left = `${fitsRight ? right : Math.max(0, left)}px`;
      tip.classList.toggle('below', !fitsRight && left < 0 && y(curve.survival[year]) < height / 2);
    }

    function yearAt(event) {
      const box = chart.getBoundingClientRect();
      const {margin, width} = view;
      const pointer = (event.clientX - box.left) * width / box.width;
      const years = (pointer - margin.left) / (width - margin.left - margin.right) * X;
      // 첫 두 점은 0.5년과 1년이므로 그 중간인 0.75년에서 가까운 점이 바뀐다.
      return years < (time(0) + time(1)) / 2 ? 0 : Math.min(X, Math.round(years));
    }

    chart.addEventListener('pointermove', event => setHover(yearAt(event)));
    chart.addEventListener('pointerdown', event => setHover(yearAt(event)));
    chart.addEventListener('pointerleave', () => { if (document.activeElement !== chart) setHover(null); });
    chart.addEventListener('focus', () => { if (hover == null) setHover(7); });
    chart.addEventListener('blur', () => setHover(null));
    chart.addEventListener('keydown', event => {
      const move = {ArrowLeft: -1, ArrowRight: 1}[event.key];
      if (move) {
        setHover(Math.max(0, Math.min(X, (hover == null ? 7 : hover) + move)));
        event.preventDefault();
      } else if (event.key === 'Escape') {
        setHover(null);
      }
    });
    form.addEventListener('change', draw);
    new ResizeObserver(() => { if (Math.round(plot.clientWidth) !== drawnWidth) draw(); }).observe(plot);
    draw();
  }

  // ── 그룹 검색기 ──
  function groupFinder() {
    const root = $('#group-finder');
    const source = $('#finder-data');
    if (!root || !source) return;
    const data = JSON.parse(source.textContent);
    const input = $('#finder-input', root);
    const list = $('#finder-list', root);
    const empty = $('.finder-empty', root);
    const card = $('.finder-card', root);
    const sourceNote = $('#finder-source', root);
    const examples = $$('.finder-examples button[data-name]', root);
    // ‘마마무+’와 ‘마마무’를 구별한 뒤, 기호를 생략한 검색도 허용한다.
    const normalize = text => text.normalize('NFKC').trim().toLowerCase();
    const fold = text => text.replace(/[^0-9a-zㄱ-ㆎ가-힣]/g, '');
    // 한글을 자모로 풀면 초성은 U+1100~1112에 모인다. 받침은 다른 범위다.
    const initials = text => text.normalize('NFD').replace(/[^\u1100-\u1112]/g, '');
    const keys = data.groups.map(group => {
      const names = [normalize(group.ko), normalize(group.en)];
      return {names, folded: names.map(fold), initial: initials(names[0])};
    });
    let matches = [];
    let active = -1;
    let enterPending = false;

    function search(query) {
      const name = normalize(query);
      const consonants = /^[\u1100-\u1112]+$/.test(name.replace(/\s/g, ''));
      const q = consonants ? initials(name) : fold(name);
      if (!q) return [];
      const ranked = [];
      keys.forEach(({names, folded, initial}, index) => {
        const terms = consonants ? [initial] : folded;
        if (names.includes(name)) ranked.push([0, index]);
        else if (terms.includes(q)) ranked.push([1, index]);
        else if (terms.some(key => key.startsWith(q))) ranked.push([2, index]);
        else if (terms.some(key => key.includes(q))) ranked.push([3, index]);
      });
      return ranked.sort((a, b) => a[0] - b[0] || a[1] - b[1]).slice(0, 8).map(([, index]) => data.groups[index]);
    }

    function renderList() {
      list.replaceChildren(...matches.map((group, index) =>
        el('li', {role: 'option', id: `finder-option-${index}`, 'aria-selected': String(index === active)},
          el('span', {text: group.ko}), el('small', {text: `${group.en} · ${group.debut}년 데뷔`}))));
      list.hidden = !matches.length;
      input.setAttribute('aria-expanded', String(matches.length > 0));
      const item = list.children[active];
      if (!item) {
        input.removeAttribute('aria-activedescendant');
        return;
      }
      input.setAttribute('aria-activedescendant', item.id);
      // 초점은 입력 칸에 두고, 화살표 키로 고른 항목이 보이도록 목록 안에서만 스크롤한다.
      const bottom = item.offsetTop + item.offsetHeight;
      if (item.offsetTop < list.scrollTop) list.scrollTop = item.offsetTop;
      else if (bottom > list.scrollTop + list.clientHeight) list.scrollTop = bottom - list.clientHeight;
    }

    function close() {
      matches = [];
      active = -1;
      renderList();
    }

    function show(group) {
      const now = data.observed_until;
      const end = group.debut + group.years;
      const seventh = group.debut + 7;
      const span = Math.max(12, group.years + 2);
      const state = !group.ended ? 'ongoing' : group.years === 7 ? 'seven' : 'ended';
      const endAt = 100 * Math.max(group.years, 0.3) / span;
      const endLabel = group.ended ? `${end}년 첫 구간 종료` : `${now}년 관찰 종료`;
      const timeline = el('div', {
        class: `timeline ${state}`, role: 'img',
        style: `--end:${endAt.toFixed(2)}%;--seven-pos:${(700 / span).toFixed(2)}%;--year:${100 / span}%`,
        'aria-label': `목록의 데뷔 연도 ${group.debut}년, ${endLabel}, 7년 지점은 ${seventh}년`,
      },
        el('span', {class: 'track'}), el('span', {class: 'span'}), el('span', {class: 'mark'}),
        el('span', {class: 'label start', text: `${group.debut}년 기준`}),
        el('span', {class: 'label at-seven', text: `${seventh}년 · 7년 뒤`}),
        el('span', {class: 'label end', text: endLabel}));

      let verdict;
      if (group.ended) {
        if (group.years === 7) {
          verdict = `데뷔 7년 뒤인 ${end}년에 첫 활동 구간이 끝났습니다. 이 시점에 첫 구간이 끝난 ${data.seven.events}팀 중 하나입니다.`;
        } else if (group.years === 0) {
          verdict = `데뷔한 ${group.debut}년에 첫 활동 구간이 끝났습니다.`;
        } else if (group.years < 7) {
          verdict = `데뷔 ${group.years}년 뒤인 ${end}년에 첫 활동 구간이 끝나 7년 지점에 이르지 못했습니다.`;
        } else {
          verdict = `첫 활동은 7년을 넘겨 데뷔 ${group.years}년 뒤인 ${end}년에 끝났습니다.`;
        }
        if (group.back) verdict += ' 이후 활동을 재개한 기록이 있습니다.';
      } else if (group.years === 0) {
        verdict = `자료를 수집한 ${now}년에 데뷔했습니다. 7년 뒤인 ${seventh}년까지 활동할지는 아직 알 수 없습니다.`;
      } else if (group.years < 7) {
        verdict = `데뷔 ${group.years}년 뒤인 ${now}년까지 활동을 확인했습니다. 7년 지점에 닿기 전에 관찰이 끝난 중도절단 사례입니다.`;
      } else if (group.years === 7) {
        verdict = `데뷔 7년 뒤인 ${now}년에 자료를 수집할 때까지 활동했습니다. 그해 연말까지 이어졌는지는 알 수 없어 중도절단으로 처리했습니다.`;
      } else {
        verdict = `목록에 실린 해로부터 ${group.years}년 뒤인 ${now}년까지 첫 활동이 이어졌습니다. 종료 시점을 알 수 없어 중도절단으로 처리했습니다.`;
      }

      let context = '';
      if (group.ended) {
        context = `전체 ${data.teams}팀에서 첫 활동이 이보다 오래 이어질 확률은 약 ${percent(data.survival[group.years])}로 추정됩니다.`;
      } else if (group.years > 0) {
        context = `전체 ${data.teams}팀에서 첫 활동이 ${group.years}년 차까지 이어질 확률은 약 ${percent(data.survival[group.years - 1])}로 추정됩니다.`;
      }
      const tags = [group.kind, `목록 기준 ${group.debut}년`, group.unit && '유닛·파생 그룹', group.label && `데뷔 소속사(추정) ${group.label}`];
      sourceNote.textContent = group.en === 'Stray Kids' && group.debut !== 2018
        ? `JYP 공식 데뷔 연도는 2018년입니다. 이 분석은 다른 팀과 같은 방식으로 위키백과 목록의 ${group.debut}년부터 셉니다. `
        : '데뷔 연도는 위키백과 목록을 기준으로 하므로 공식 데뷔 연도와 다를 수 있습니다. ';
      sourceNote.append(el('a', {href: '#s3', text: '선정 기준'}));
      for (const button of examples) {
        button.setAttribute('aria-current', String(button.dataset.name === group.ko));
      }
      card.replaceChildren(
        el('h4', {}, group.ko, group.en !== group.ko && el('span', {text: group.en})),
        el('p', {class: 'finder-tags', text: tags.filter(Boolean).join(' · ')}),
        timeline,
        el('p', {text: verdict}));
      if (context) card.append(el('p', {class: 'finder-context', text: context}));
    }

    function choose(group) {
      input.value = group.ko;
      empty.hidden = true;
      card.hidden = false;
      close();
      show(group);
    }

    input.addEventListener('input', () => {
      matches = search(input.value);
      active = matches.length ? 0 : -1;
      renderList();
      empty.hidden = !input.value.trim() || matches.length > 0;
      card.hidden = !empty.hidden;
    });
    input.addEventListener('keydown', event => {
      if (event.isComposing) {
        // 한글을 조합 중일 때 화살표와 Enter는 입력기가 먼저 처리한다.
        if (event.key === 'Enter') enterPending = true;
        return;
      }
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        if (!matches.length) {
          matches = search(input.value);
          active = event.key === 'ArrowDown' ? -1 : 0;
        }
        if (!matches.length) return;
        active = (active + (event.key === 'ArrowDown' ? 1 : matches.length - 1)) % matches.length;
        renderList();
        event.preventDefault();
      } else if (event.key === 'Enter') {
        event.preventDefault();
        if (matches[active]) choose(matches[active]);
      } else if (event.key === 'Escape' && !list.hidden) {
        event.preventDefault();
        close();
      }
    });
    input.addEventListener('compositionend', () => {
      if (!enterPending) return;
      enterPending = false;
      setTimeout(() => {
        if (document.activeElement !== input) return;
        const found = search(input.value);
        if (found.length) choose(found[0]);
      }, 0);
    });
    input.addEventListener('blur', () => { enterPending = false; close(); });
    list.addEventListener('mousedown', event => event.preventDefault());   // 목록을 눌러도 입력 칸의 초점을 유지한다
    list.addEventListener('click', event => {
      const item = event.target.closest('li');
      if (item) choose(matches[[...list.children].indexOf(item)]);
    });
    for (const chip of examples) {
      const group = data.groups.find(item => item.ko === chip.dataset.name);
      if (group) chip.addEventListener('click', () => choose(group));
      else chip.hidden = true;
    }
    $('#finder-random', root).addEventListener('click', () => choose(data.groups[Math.floor(Math.random() * data.groups.length)]));
    show(data.groups.find(group => group.ko === root.dataset.initial) || data.groups[0]);
    return {search, choose};
  }

  for (const start of [contents, revealTarget, codeCopy, reading, alignTableCells, shortCells, scrollableOutputs, zoom, kmExplorer, () => articleSearch(groupFinder())]) {
    try {
      start();
    } catch (error) {
      document.documentElement.classList.remove('js');          // 탐색기 대신 정적인 안내문을 보여 준다
      console.error(error);
    }
  }
})();
