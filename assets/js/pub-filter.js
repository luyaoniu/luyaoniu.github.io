// Topic filter for the publications page. Without JavaScript the full list shows.
(() => {
  const bar = document.querySelector('.pub-filters');
  const content = document.querySelector('.page__content');
  if (!bar || !content) return;

  const buttons = [...bar.querySelectorAll('button[data-topic]')];
  const papers = [...content.querySelectorAll('li[data-topics]')];
  const lists = [...content.querySelectorAll(':scope > ul')];
  const years = [...content.querySelectorAll(':scope > h2')];

  const isShown = (element) => !element.hidden;

  // Lists under a year heading, up to the next year heading.
  const listsInYear = (year) => {
    const found = [];
    for (let next = year.nextElementSibling; next && next.tagName !== 'H2'; next = next.nextElementSibling) {
      if (next.tagName === 'UL') found.push(next);
    }
    return found;
  };

  const show = (topic) => {
    buttons.forEach((button) => button.setAttribute('aria-pressed', String(button.dataset.topic === topic)));
    papers.forEach((paper) => {
      paper.hidden = topic !== 'all' && !paper.dataset.topics.split(' ').includes(topic);
    });
    lists.forEach((list) => {
      list.hidden = ![...list.children].some(isShown);
      const heading = list.previousElementSibling;
      if (heading && heading.tagName === 'H3') heading.hidden = list.hidden;
    });
    years.forEach((year) => {
      year.hidden = !listsInYear(year).some(isShown);
    });
  };

  buttons.forEach((button) => button.addEventListener('click', () => show(button.dataset.topic)));
  bar.hidden = false;
})();
