const charts = new Map();
for (const chart of document.querySelectorAll('[data-plot-chart]')) {
  charts.set(chart.dataset.plotChart, chart.cloneNode(true));
}
for (const template of document.querySelectorAll('[data-plot-template]')) {
  charts.set(template.dataset.plotTemplate, template.content);
}

for (const figure of document.querySelectorAll('.similarity-figure')) {
  const select = figure.querySelector('[data-plot-metric]');
  const chart = figure.querySelector('[data-plot-chart]');
  const title = figure.querySelector('h3');
  const summary = figure.querySelector('summary');
  select.addEventListener('change', () => {
    const source = charts.get(select.value);
    const label = select.selectedOptions[0].textContent;
    chart.replaceChildren(...Array.from(source.childNodes, node => node.cloneNode(true)));
    chart.dataset.plotChart = select.value;
    title.textContent = label;
    summary.setAttribute('aria-label', 'Plot options for ' + label);
  });
}
