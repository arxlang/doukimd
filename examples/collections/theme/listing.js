(() => {
  const posts = Array.from(document.querySelectorAll("[data-post]"));
  const filter = document.getElementById("filter");
  const previous = document.getElementById("previous");
  const next = document.getElementById("next");
  const status = document.getElementById("status");
  const size = 2;
  let page = 0;

  function render() {
    const query = filter.value.trim().toLowerCase();
    let count = 0;
    for (const post of posts) {
      const matches = post.textContent.toLowerCase().includes(query);
      post.hidden = !matches || Math.floor(count / size) !== page;
      if (matches) count++;
    }
    const pages = Math.ceil(count / size);
    previous.disabled = page === 0;
    next.disabled = page + 1 >= pages;
    status.textContent = pages
      ? `Page ${page + 1} of ${pages}`
      : "No matches";
  }

  filter.addEventListener("input", () => { page = 0; render(); });
  previous.addEventListener("click", () => { page--; render(); });
  next.addEventListener("click", () => { page++; render(); });
  render();
  document.getElementById("controls").hidden = false;
})();
