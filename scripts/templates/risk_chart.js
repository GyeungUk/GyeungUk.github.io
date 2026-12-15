/* 라디오 버튼만으로도 탐색할 수 있다. 집단을 바꿀 때는 같은 연차를 유지한다. */
(() => {
  const chart = document.querySelector('.risk-chart');
  if (!chart) return;
  const years = chart.querySelectorAll('.year-bars input');

  chart.addEventListener('change', event => {
    if (!event.target.closest('.year-bars')) return;
    for (const year of years) {
      if (year.value === event.target.value) year.checked = true;
    }
  });

  chart.addEventListener('keydown', event => {
    if (event.key !== 'Home' && event.key !== 'End') return;
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const group = event.target.closest('.year-bars');
    if (!group) return;
    event.preventDefault();
    const inputs = group.querySelectorAll('input');
    const target = inputs[event.key === 'Home' ? 0 : inputs.length - 1];
    target.focus({preventScroll: true});
    target.click();
  });
})();
